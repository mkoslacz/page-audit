from __future__ import annotations

from src.checkers.base import BaseChecker
from src.models.findings import AuditResult, CheckerType

SEO_EXTRACT_JS = """() => {
    const getMeta = (name) =>
        document.querySelector(`meta[name="${name}"]`)?.content || null;
    const getOG = (prop) =>
        document.querySelector(`meta[property="${prop}"]`)?.content || null;
    const schemas = [...document.querySelectorAll('script[type="application/ld+json"]')]
        .map(s => { try { return JSON.parse(s.textContent); } catch { return null; } })
        .filter(Boolean);
    return {
        title: document.title || null,
        description: getMeta('description'),
        canonical: document.querySelector('link[rel="canonical"]')?.href || null,
        robots: getMeta('robots'),
        og: {
            title: getOG('og:title'),
            description: getOG('og:description'),
            image: getOG('og:image'),
            url: getOG('og:url'),
            type: getOG('og:type'),
            site_name: getOG('og:site_name'),
        },
        twitter: {
            card: getMeta('twitter:card'),
            title: getMeta('twitter:title'),
            description: getMeta('twitter:description'),
            image: getMeta('twitter:image'),
        },
        schemas: schemas,
        headings: {
            h1: [...document.querySelectorAll('h1')].map(h => h.textContent.trim()),
            h2: [...document.querySelectorAll('h2')].map(h => h.textContent.trim()),
            h3: [...document.querySelectorAll('h3')].map(h => h.textContent.trim()),
        },
        hreflang: [...document.querySelectorAll('link[hreflang]')]
            .map(l => ({ lang: l.hreflang, href: l.href })),
        lang: document.documentElement.lang || null,
    };
}"""


class SEOChecker(BaseChecker):
    """Extracts SEO elements from the target URL and validates best practices."""

    checker_type = CheckerType.SEO

    async def run(self) -> AuditResult:
        seo_data = await self._extract_seo(self.settings.url)
        issues = self._validate(seo_data)

        critical_count = sum(1 for i in issues if i["severity"] == "critical")
        major_count = sum(1 for i in issues if i["severity"] == "major")

        return self._build_result(
            raw_data={
                "seo_data": seo_data,
                "issues": issues,
            },
            summary=f"Found {len(issues)} SEO issues ({critical_count} critical, {major_count} major)",
        )

    async def _extract_seo(self, url: str) -> dict:
        page = await self.browser.new_page(url)
        seo_data = await page.evaluate(SEO_EXTRACT_JS)
        await page.context.close()
        return seo_data

    def _validate(self, data: dict) -> list[dict]:
        issues: list[dict] = []

        # Title
        title = data.get("title")
        if not title:
            issues.append({"field": "title", "issue": "Missing title tag", "severity": "critical"})
        elif len(title) < 10:
            issues.append({"field": "title", "issue": f"Title too short ({len(title)} chars, min 10)", "severity": "major"})
        elif len(title) > 70:
            issues.append({"field": "title", "issue": f"Title too long ({len(title)} chars, max 70)", "severity": "major"})

        # Description
        description = data.get("description")
        if not description:
            issues.append({"field": "description", "issue": "Missing meta description", "severity": "critical"})
        elif len(description) < 50:
            issues.append({"field": "description", "issue": f"Description too short ({len(description)} chars, min 50)", "severity": "major"})
        elif len(description) > 320:
            issues.append({"field": "description", "issue": f"Description too long ({len(description)} chars, max 320)", "severity": "major"})

        # Canonical
        if not data.get("canonical"):
            issues.append({"field": "canonical", "issue": "Missing canonical URL", "severity": "major"})

        # Open Graph
        og = data.get("og", {})
        if not og.get("title"):
            issues.append({"field": "og:title", "issue": "Missing og:title", "severity": "major"})
        if not og.get("description"):
            issues.append({"field": "og:description", "issue": "Missing og:description", "severity": "major"})
        if not og.get("image"):
            issues.append({"field": "og:image", "issue": "Missing og:image", "severity": "major"})

        # H1
        headings = data.get("headings", {})
        h1_list = headings.get("h1", [])
        if len(h1_list) == 0:
            issues.append({"field": "h1", "issue": "No h1 tag found", "severity": "critical"})
        elif len(h1_list) > 1:
            issues.append({"field": "h1", "issue": f"Multiple h1 tags found ({len(h1_list)})", "severity": "major"})

        # Lang attribute
        if not data.get("lang"):
            issues.append({"field": "lang", "issue": "Missing lang attribute on html element", "severity": "major"})

        # JSON-LD schemas
        schemas = data.get("schemas", [])
        if len(schemas) == 0:
            issues.append({"field": "json-ld", "issue": "No JSON-LD structured data found", "severity": "major"})

        return issues
