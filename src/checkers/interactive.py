"""Interactive browser checker using Claude Computer Use API.

Claude autonomously controls a Playwright browser to explore the site,
discovering issues that coded checkers miss — including broken interactions,
performance problems, bloated scripts/images, and UX regressions.
"""

from __future__ import annotations

import logging

from src.checkers.base import BaseChecker
from src.llm.computer_use import ExplorationResult, explore_site
from src.llm.prompts import INTERACTIVE_SYSTEM_PROMPT, build_interactive_task_prompt
from src.models.findings import AuditResult, CheckerType

logger = logging.getLogger(__name__)


class InteractiveChecker(BaseChecker):
    """Uses Claude Computer Use to interactively explore and test the site."""

    checker_type = CheckerType.INTERACTIVE

    async def run(self) -> AuditResult:
        model = self.settings.interactive_model or self.settings.llm_model
        vw, vh = self.settings.interactive_viewport

        result = await self._explore(
            url=self.settings.url,
            model=model,
            viewport=(vw, vh),
        )

        raw_data = {
            "exploration": self._serialize_result(result),
            "total_steps": result.total_steps,
            "total_input_tokens": result.total_input_tokens,
            "total_output_tokens": result.total_output_tokens,
        }

        summary = (
            f"Interactive exploration: {result.total_steps} steps, "
            f"stop_reason={result.stop_reason}. "
            f"Tokens: {result.total_input_tokens:,} in / "
            f"{result.total_output_tokens:,} out"
        )

        return self._build_result(raw_data=raw_data, summary=summary)

    async def _explore(
        self,
        url: str,
        model: str,
        viewport: tuple[int, int],
    ) -> ExplorationResult:
        """Run computer use exploration on the site."""
        vw, vh = viewport
        page = await self.browser.new_page(url, viewport=(vw, vh))

        # Dismiss cookie banners before handing control to Claude
        await self._dismiss_cookies(page)
        await page.wait_for_timeout(2000)  # Let page fully settle

        task_prompt = build_interactive_task_prompt(url)

        try:
            result = await explore_site(
                page=page,
                url=url,
                system_prompt=INTERACTIVE_SYSTEM_PROMPT,
                task_prompt=task_prompt,
                api_key=self.settings.anthropic_api_key,
                oauth_token=self.settings.anthropic_oauth_token,
                model=model,
                max_steps=self.settings.interactive_max_steps,
                max_tokens=self.settings.interactive_max_tokens,
                display_width=vw,
                display_height=vh,
            )
        except Exception as e:
            logger.error(f"Interactive exploration of {url} failed: {e}")
            result = ExplorationResult(
                url=url,
                findings_text=f"Exploration failed: {e}",
                stop_reason=f"error: {e}",
            )
        finally:
            try:
                await page.context.close()
            except Exception:
                pass

        return result

    async def _dismiss_cookies(self, page) -> None:
        """Dismiss common cookie consent banners."""
        selectors = [
            "[data-testid='cookie-accept']",
            ".cookie-consent-accept",
            "#cookie-accept",
            "button:has-text('Akceptuję')",
            "button:has-text('Akceptuj')",
            "button:has-text('Accept')",
            "button:has-text('Zgadzam')",
            ".cc-btn.cc-dismiss",
            "[id*='cookie'] button",
            "[class*='cookie'] button",
            "[id*='consent'] button",
        ]
        for sel in selectors:
            try:
                btn = page.locator(sel).first
                if await btn.is_visible(timeout=1000):
                    await btn.click()
                    await page.wait_for_timeout(500)
                    return
            except Exception:
                continue

    def _serialize_result(self, result: ExplorationResult) -> dict:
        """Serialize ExplorationResult for the AuditResult raw_data dict."""
        return {
            "url": result.url,
            "total_steps": result.total_steps,
            "stop_reason": result.stop_reason,
            "findings_text": result.findings_text,
            "action_trace": [
                {
                    "step": a.step,
                    "action": a.action,
                    "params": {
                        k: v
                        for k, v in a.params.items()
                        # Skip large data from serialization
                        if k not in ("data",)
                    },
                    "error": a.error,
                }
                for a in result.actions
            ],
            "token_usage": {
                "input": result.total_input_tokens,
                "output": result.total_output_tokens,
            },
        }
