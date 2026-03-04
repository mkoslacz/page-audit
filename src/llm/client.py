from __future__ import annotations

import base64
from pathlib import Path

import anthropic


class LLMClient:
    """Wraps Anthropic API for text and vision analysis.

    Supports two auth methods:
    - API key: standard ANTHROPIC_API_KEY with usage-based billing
    - OAuth token: ANTHROPIC_OAUTH_TOKEN from Claude Code / Claude Max subscription
    """

    def __init__(
        self,
        api_key: str = "",
        oauth_token: str = "",
        model: str = "claude-sonnet-4-20250514",
    ):
        if oauth_token:
            self.client = anthropic.Anthropic(
                api_key="oauth",
                auth_token=oauth_token,
            )
        elif api_key:
            self.client = anthropic.Anthropic(api_key=api_key)
        else:
            raise ValueError("Either api_key or oauth_token must be provided")
        self.model = model

    def analyze_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 8192
    ) -> str:
        message = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return message.content[0].text

    def analyze_screenshots(
        self,
        screenshot_paths: list[tuple[Path, str]],
        prompt: str,
    ) -> str:
        """Analyze one or more screenshots with Claude Vision.

        Args:
            screenshot_paths: List of (path, viewport_label) tuples.
            prompt: The analysis prompt to send alongside the images.
        """
        content: list[dict] = []
        for path, label in screenshot_paths:
            if path.exists():
                content.append(
                    {"type": "text", "text": f"Screenshot ({label} viewport):"}
                )
                content.append(self._image_block(path))
        content.append({"type": "text", "text": prompt})

        message = self.client.messages.create(
            model=self.model,
            max_tokens=4096,
            messages=[{"role": "user", "content": content}],
        )
        return message.content[0].text

    def _image_block(self, path: Path) -> dict:
        data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
        suffix = path.suffix.lower()
        media_types = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
        media_type = media_types.get(suffix, "image/png")
        return {
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": data},
        }
