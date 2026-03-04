from __future__ import annotations

from src.checkers.base import BaseChecker
from src.models.findings import AuditResult, CheckerType

CONTENT_EXTRACT_JS = """() => {
    const sections = {};
    const selectors = {
        header: 'header',
        nav: 'nav',
        main: 'main, [role="main"], .main-content, #main',
        footer: 'footer',
        search_form: 'form[action*="search"], .search-form, .search-box, [data-testid*="search"]',
    };

    for (const [name, sel] of Object.entries(selectors)) {
        const el = document.querySelector(sel);
        if (el) {
            sections[name] = {
                text: el.innerText?.trim().substring(0, 5000) || '',
                html_length: el.innerHTML?.length || 0,
                child_count: el.children?.length || 0,
            };
        } else {
            sections[name] = null;
        }
    }

    // Extract all visible text blocks
    const body_text = document.body.innerText?.trim().substring(0, 10000) || '';

    // Count key interactive elements
    const counts = {
        images: document.querySelectorAll('img').length,
        buttons: document.querySelectorAll('button').length,
        inputs: document.querySelectorAll('input').length,
        selects: document.querySelectorAll('select').length,
        forms: document.querySelectorAll('form').length,
        links: document.querySelectorAll('a[href]').length,
        iframes: document.querySelectorAll('iframe').length,
    };

    return { sections, body_text, element_counts: counts };
}"""


class ContentChecker(BaseChecker):
    """Extracts and analyzes content structure of the target URL."""

    checker_type = CheckerType.CONTENT

    async def run(self) -> AuditResult:
        content = await self._extract_content(self.settings.url)
        issues = self._analyze(content)

        return self._build_result(
            raw_data={
                "content": content,
                "issues": issues,
            },
            summary=f"Found {len(issues)} content issues",
        )

    async def _extract_content(self, url: str) -> dict:
        page = await self.browser.new_page(url)
        data = await page.evaluate(CONTENT_EXTRACT_JS)
        await page.context.close()
        return data

    def _analyze(self, data: dict) -> list[dict]:
        issues: list[dict] = []

        # Check required sections
        required_sections = ["header", "nav", "main", "footer"]
        sections = data.get("sections") or {}
        for section_name in required_sections:
            section = sections.get(section_name)
            if not section:
                issues.append(
                    {
                        "section": section_name,
                        "issue": f"Missing required <{section_name}> section",
                        "severity": "major",
                    }
                )

        # Check body has content
        body_text = data.get("body_text", "")
        if len(body_text.strip()) == 0:
            issues.append(
                {
                    "section": "body",
                    "issue": "Page body has no visible text content",
                    "severity": "critical",
                }
            )

        # Element counts summary (flag if zero of common elements)
        counts = data.get("element_counts", {})
        if counts.get("images", 0) == 0:
            issues.append(
                {
                    "section": "images",
                    "issue": "No images found on the page",
                    "severity": "minor",
                }
            )
        if counts.get("links", 0) == 0:
            issues.append(
                {
                    "section": "links",
                    "issue": "No links found on the page",
                    "severity": "major",
                }
            )

        return issues
