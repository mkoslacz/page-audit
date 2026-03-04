from __future__ import annotations

from pathlib import Path

from src.checkers.base import BaseChecker
from src.models.findings import AuditResult, CheckerType


class VisualChecker(BaseChecker):
    """Captures full-page screenshots at multiple viewports for the target URL."""

    checker_type = CheckerType.VISUAL

    async def run(self) -> AuditResult:
        screenshots_dir = self.settings.output_dir / "screenshots"
        screenshots_dir.mkdir(parents=True, exist_ok=True)

        screenshots: list[dict] = []
        for name, (w, h) in self.settings.viewports.items():
            path = await self._capture(
                self.settings.url, name, (w, h), screenshots_dir
            )
            screenshots.append(
                {
                    "viewport": name,
                    "viewport_size": f"{w}x{h}",
                    "path": str(path),
                }
            )

        return self._build_result(
            raw_data={"screenshots": screenshots},
            summary=f"Captured {len(screenshots)} viewport screenshots",
        )

    async def _capture(
        self,
        url: str,
        viewport_name: str,
        viewport: tuple[int, int],
        out_dir: Path,
    ) -> Path:
        page = await self.browser.new_page(url, viewport)
        await self._dismiss_cookies(page)
        await page.wait_for_timeout(2000)
        path = out_dir / f"{viewport_name}.png"
        await page.screenshot(full_page=True, path=str(path))
        await page.context.close()
        return path

    async def _dismiss_cookies(self, page) -> None:
        """Try to dismiss cookie banners with common selectors."""
        selectors = [
            "[data-testid='cookie-accept']",
            ".cookie-consent-accept",
            "#cookie-accept",
            "button:has-text('Akceptuję')",
            "button:has-text('Akceptuj')",
            "button:has-text('Accept')",
            "button:has-text('Zgadzam')",
            ".cc-btn.cc-dismiss",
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
