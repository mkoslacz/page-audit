from __future__ import annotations

from urllib.parse import urlparse

import httpx

from src.checkers.base import BaseChecker
from src.models.findings import AuditResult, CheckerType


class LinkChecker(BaseChecker):
    """Extracts all links from the target URL and checks for broken links."""

    checker_type = CheckerType.LINKS

    async def run(self) -> AuditResult:
        links = await self._extract_links(self.settings.url)

        broken_links: list[dict] = []
        internal_count = 0
        external_count = 0
        target_domain = urlparse(self.settings.url).netloc

        async with httpx.AsyncClient(
            follow_redirects=True, timeout=15.0, verify=False
        ) as client:
            for link in links:
                href = link["href"]
                if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                    continue

                parsed = urlparse(href)
                if parsed.netloc == target_domain or not parsed.netloc:
                    internal_count += 1
                else:
                    external_count += 1

                # Check if broken
                try:
                    resp = await client.head(href, follow_redirects=True)
                    link["status_code"] = resp.status_code
                    if resp.status_code >= 400:
                        link["is_broken"] = True
                        broken_links.append(link)
                except Exception as e:
                    link["status_code"] = None
                    link["error"] = str(e)
                    link["is_broken"] = True
                    broken_links.append(link)

        return self._build_result(
            raw_data={
                "total_links": len(links),
                "broken_links": broken_links,
                "broken_count": len(broken_links),
                "internal_links": internal_count,
                "external_links": external_count,
            },
            summary=f"Found {len(links)} links, {len(broken_links)} broken",
        )

    async def _extract_links(self, url: str) -> list[dict]:
        page = await self.browser.new_page(url)
        links = await page.evaluate("""() => {
            return [...document.querySelectorAll('a[href]')].map((a, i) => ({
                href: a.href,
                text: a.textContent?.trim().substring(0, 100) || '',
                location: a.closest('nav,header,footer,main,section')?.tagName?.toLowerCase() || 'body',
                index: i,
            }));
        }""")
        await page.context.close()
        return links
