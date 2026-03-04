"""Playwright-backed Computer Use agent loop.

Maps Claude's computer_use tool actions to Playwright page methods.
No Xvfb, no Docker — Playwright IS the display.
"""

from __future__ import annotations

import base64
import logging
import math
import time
from dataclasses import dataclass, field
from io import BytesIO
from typing import Callable

import anthropic
from PIL import Image
from playwright.async_api import Page

logger = logging.getLogger(__name__)

# ── Constants ────────────────────────────────────────────────────────────

COMPUTER_USE_BETA = "computer-use-2025-01-24"
TOOL_VERSION = "computer_20250124"

# API image constraints (from Anthropic docs)
MAX_LONG_EDGE = 1568
MAX_PIXELS = 1_150_000


# ── Data classes ─────────────────────────────────────────────────────────


@dataclass
class ActionRecord:
    """Single action in the exploration trace."""

    step: int
    action: str
    params: dict
    error: str | None = None
    timestamp: float = 0.0


@dataclass
class ExplorationResult:
    """Result of exploring one site."""

    url: str
    actions: list[ActionRecord] = field(default_factory=list)
    findings_text: str = ""
    total_steps: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    stop_reason: str = ""


# ── Coordinate scaling ──────────────────────────────────────────────────


def _get_scale_factor(width: int, height: int) -> float:
    """Calculate scale factor to meet API image constraints."""
    long_edge = max(width, height)
    total_pixels = width * height
    long_edge_scale = MAX_LONG_EDGE / long_edge
    total_pixels_scale = math.sqrt(MAX_PIXELS / total_pixels)
    return min(1.0, long_edge_scale, total_pixels_scale)


# ── Screenshot capture ──────────────────────────────────────────────────


async def _capture_screenshot(page: Page, scale: float) -> str:
    """Capture Playwright page screenshot, resize if needed, return base64."""
    raw_bytes = await page.screenshot(type="png")
    img = Image.open(BytesIO(raw_bytes))

    if scale < 1.0:
        scaled_w = int(img.width * scale)
        scaled_h = int(img.height * scale)
        img = img.resize((scaled_w, scaled_h), Image.LANCZOS)

    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return base64.standard_b64encode(buffer.getvalue()).decode("utf-8")


async def _capture_zoom(page: Page, region: list, scale: float) -> str:
    """Capture a cropped region of the page at full resolution."""
    x1 = int(region[0] / scale) if scale < 1.0 else int(region[0])
    y1 = int(region[1] / scale) if scale < 1.0 else int(region[1])
    x2 = int(region[2] / scale) if scale < 1.0 else int(region[2])
    y2 = int(region[3] / scale) if scale < 1.0 else int(region[3])

    raw_bytes = await page.screenshot(
        type="png",
        clip={"x": x1, "y": y1, "width": max(1, x2 - x1), "height": max(1, y2 - y1)},
    )
    return base64.standard_b64encode(raw_bytes).decode("utf-8")


# ── Key mapping ─────────────────────────────────────────────────────────

_KEY_MAP = {
    "ctrl": "Control",
    "alt": "Alt",
    "shift": "Shift",
    "super": "Meta",
    "cmd": "Meta",
    "Return": "Enter",
    "space": " ",
    "BackSpace": "Backspace",
    "Tab": "Tab",
    "Escape": "Escape",
    "Page_Up": "PageUp",
    "Page_Down": "PageDown",
    "Home": "Home",
    "End": "End",
    "Up": "ArrowUp",
    "Down": "ArrowDown",
    "Left": "ArrowLeft",
    "Right": "ArrowRight",
}


def _map_key(key_str: str) -> str:
    """Map Claude's key notation to Playwright key notation."""
    parts = key_str.split("+")
    mapped = [_KEY_MAP.get(p, p) for p in parts]
    return "+".join(mapped)


# ── Action execution ────────────────────────────────────────────────────


async def _execute_action(
    page: Page, action: str, params: dict, scale: float
) -> str | None:
    """Execute a single computer_use action via Playwright.

    Returns error string or None on success.
    """

    def _unscale(coord: list[int]) -> tuple[int, int]:
        """Convert Claude's scaled coordinates back to Playwright viewport coords."""
        x, y = coord
        if scale < 1.0:
            return int(x / scale), int(y / scale)
        return x, y

    try:
        if action == "screenshot":
            pass  # Screenshot is always taken after action

        elif action == "left_click":
            x, y = _unscale(params["coordinate"])
            await page.mouse.click(x, y, button="left")
            await page.wait_for_timeout(500)

        elif action == "right_click":
            x, y = _unscale(params["coordinate"])
            await page.mouse.click(x, y, button="right")
            await page.wait_for_timeout(500)

        elif action == "double_click":
            x, y = _unscale(params["coordinate"])
            await page.mouse.dblclick(x, y)
            await page.wait_for_timeout(500)

        elif action == "triple_click":
            x, y = _unscale(params["coordinate"])
            await page.mouse.click(x, y, click_count=3)
            await page.wait_for_timeout(500)

        elif action == "middle_click":
            x, y = _unscale(params["coordinate"])
            await page.mouse.click(x, y, button="middle")
            await page.wait_for_timeout(500)

        elif action == "mouse_move":
            x, y = _unscale(params["coordinate"])
            await page.mouse.move(x, y)
            await page.wait_for_timeout(300)

        elif action == "left_click_drag":
            sx, sy = _unscale(params["start_coordinate"])
            ex, ey = _unscale(params["coordinate"])
            await page.mouse.move(sx, sy)
            await page.mouse.down()
            await page.mouse.move(ex, ey)
            await page.mouse.up()
            await page.wait_for_timeout(500)

        elif action == "type":
            text = params.get("text", "")
            await page.keyboard.type(text, delay=50)
            await page.wait_for_timeout(300)

        elif action == "key":
            key_combo = params.get("text", "")
            # Handle space-separated key sequences
            keys = key_combo.split(" ") if " " in key_combo and "+" not in key_combo else [key_combo]
            for k in keys:
                await page.keyboard.press(_map_key(k))
                await page.wait_for_timeout(100)
            await page.wait_for_timeout(200)

        elif action == "scroll":
            x, y = _unscale(params["coordinate"])
            direction = params.get("scroll_direction", "down")
            amount = params.get("scroll_amount", 3)
            delta = 120 * amount
            if direction == "up":
                await page.mouse.wheel(0, -delta)
            elif direction == "down":
                await page.mouse.wheel(0, delta)
            elif direction == "left":
                await page.mouse.wheel(-delta, 0)
            elif direction == "right":
                await page.mouse.wheel(delta, 0)
            await page.wait_for_timeout(500)

        elif action == "wait":
            await page.wait_for_timeout(2000)

        elif action == "zoom":
            # Zoom is handled at screenshot capture, not here
            pass

        else:
            return f"Unknown action: {action}"

        return None  # Success

    except Exception as e:
        return f"Action '{action}' failed: {e}"


# ── Agent loop ──────────────────────────────────────────────────────────


async def explore_site(
    page: Page,
    url: str,
    system_prompt: str,
    task_prompt: str,
    api_key: str = "",
    oauth_token: str = "",
    model: str = "claude-sonnet-4-20250514",
    max_steps: int = 30,
    max_tokens: int = 4096,
    display_width: int = 1280,
    display_height: int = 800,
    on_step: Callable[[int, str], None] | None = None,
) -> ExplorationResult:
    """Run the computer use agent loop on a single Playwright page.

    Args:
        page: Playwright page already navigated to `url`
        url: The URL being explored (for logging)
        system_prompt: System prompt for Claude
        task_prompt: User prompt describing the exploration task
        api_key: Anthropic API key
        oauth_token: Anthropic OAuth token (takes precedence)
        model: Model to use
        max_steps: Maximum agent loop iterations
        max_tokens: Max tokens per API response
        display_width: Declared display width for computer_use tool
        display_height: Declared display height for computer_use tool
        on_step: Optional callback(step_num, action_name) for progress

    Returns:
        ExplorationResult with full action trace and findings
    """
    # Set up client
    if oauth_token:
        client = anthropic.Anthropic(api_key="oauth", auth_token=oauth_token)
    elif api_key:
        client = anthropic.Anthropic(api_key=api_key)
    else:
        raise ValueError("Either api_key or oauth_token required")

    # Auto-dismiss browser dialogs (alert, confirm, prompt)
    page.on("dialog", lambda dialog: dialog.accept())

    scale = _get_scale_factor(display_width, display_height)
    scaled_w = int(display_width * scale)
    scaled_h = int(display_height * scale)

    result = ExplorationResult(url=url)

    # Tool definition
    tools = [
        {
            "type": TOOL_VERSION,
            "name": "computer",
            "display_width_px": scaled_w,
            "display_height_px": scaled_h,
        }
    ]

    # Take initial screenshot
    initial_screenshot = await _capture_screenshot(page, scale)

    # Build initial messages
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": task_prompt},
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": initial_screenshot,
                    },
                },
                {
                    "type": "text",
                    "text": "Above is the initial state of the page. Begin your exploration.",
                },
            ],
        }
    ]

    # Agent loop
    for step in range(max_steps):
        try:
            response = client.beta.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system_prompt,
                tools=tools,
                messages=messages,
                betas=[COMPUTER_USE_BETA],
            )
        except anthropic.APIError as e:
            logger.error(f"API error at step {step + 1}: {e}")
            result.stop_reason = f"api_error: {e}"
            break
        except Exception as e:
            logger.error(f"Unexpected error at step {step + 1}: {e}")
            result.stop_reason = f"error: {e}"
            break

        # Track usage
        if hasattr(response, "usage") and response.usage:
            result.total_input_tokens += response.usage.input_tokens
            result.total_output_tokens += response.usage.output_tokens

        # Process response content
        tool_results = []
        has_tool_use = False
        assistant_content = []

        for block in response.content:
            assistant_content.append(block)

            if hasattr(block, "text") and block.type == "text":
                # Claude's analysis text
                result.findings_text += block.text + "\n"

            elif block.type == "tool_use" and block.name == "computer":
                has_tool_use = True
                action_input = block.input
                action = action_input.get("action", "unknown")

                if on_step:
                    on_step(step + 1, action)

                record = ActionRecord(
                    step=step + 1,
                    action=action,
                    params={k: v for k, v in action_input.items() if k != "action"},
                    timestamp=time.time(),
                )

                # Execute the action
                error = await _execute_action(page, action, action_input, scale)
                if error:
                    record.error = error
                    logger.warning(f"Step {step + 1}: {error}")

                result.actions.append(record)

                # Always take a screenshot after each action
                screenshot_b64 = None
                try:
                    if action == "zoom":
                        region = action_input.get(
                            "region", [0, 0, scaled_w, scaled_h]
                        )
                        screenshot_b64 = await _capture_zoom(page, region, scale)
                    else:
                        screenshot_b64 = await _capture_screenshot(page, scale)
                except Exception as e:
                    record.error = (record.error or "") + f"; Screenshot failed: {e}"
                    logger.warning(f"Step {step + 1}: screenshot failed: {e}")

                # Build tool result
                tool_content = []
                if error:
                    tool_content.append({"type": "text", "text": error})
                if screenshot_b64:
                    tool_content.append(
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": screenshot_b64,
                            },
                        }
                    )

                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": tool_content or [{"type": "text", "text": "Action completed"}],
                        "is_error": bool(error),
                    }
                )

        # Append assistant response to history
        messages.append({"role": "assistant", "content": assistant_content})

        if not has_tool_use:
            # Claude is done — no more tool calls
            result.stop_reason = response.stop_reason or "end_turn"
            break

        # Append tool results and continue loop
        messages.append({"role": "user", "content": tool_results})

    else:
        result.stop_reason = "max_steps_reached"

    result.total_steps = len(result.actions)
    return result
