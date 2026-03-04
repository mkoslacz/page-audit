"""PageSpeed Insights checker using Google's PSI API.

Fetches Lighthouse scores, Core Web Vitals, opportunities, and diagnostics
for both mobile and desktop strategies.
"""
from __future__ import annotations

import logging

import httpx

from src.checkers.base import BaseChecker
from src.models.findings import AuditResult, CheckerType

logger = logging.getLogger(__name__)

PSI_API_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"

# Key Lighthouse opportunity audit IDs
KEY_OPPORTUNITIES = [
    "render-blocking-resources",
    "unminified-css",
    "unminified-javascript",
    "unused-css-rules",
    "unused-javascript",
    "modern-image-formats",
    "uses-optimized-images",
    "offscreen-images",
    "uses-text-compression",
    "uses-responsive-images",
    "efficient-animated-content",
    "total-byte-weight",
]

# Key diagnostic audit IDs
KEY_DIAGNOSTICS = [
    "dom-size",
    "critical-request-chains",
    "largest-contentful-paint-element",
    "layout-shift-elements",
    "long-tasks",
    "mainthread-work-breakdown",
    "bootup-time",
    "third-party-summary",
    "font-display",
]


class PageSpeedChecker(BaseChecker):
    """Fetches Google PageSpeed Insights scores, Core Web Vitals, opportunities, and diagnostics."""

    checker_type = CheckerType.PAGESPEED

    async def run(self) -> AuditResult:
        results = {}
        for strategy in ("mobile", "desktop"):
            data = await self._fetch_psi(self.settings.url, strategy)
            if data:
                results[strategy] = self._parse_response(data, strategy)
            else:
                results[strategy] = {"error": "API request failed", "strategy": strategy}

        issues = self._evaluate(results)

        return self._build_result(
            raw_data={
                "mobile": results.get("mobile", {}),
                "desktop": results.get("desktop", {}),
                "issues": issues,
            },
            summary=self._build_summary(results),
        )

    async def _fetch_psi(self, url: str, strategy: str) -> dict | None:
        """Call PageSpeed Insights API. Returns raw JSON or None on failure."""
        params: list[tuple[str, str]] = [
            ("url", url),
            ("strategy", strategy),
            ("category", "performance"),
            ("category", "accessibility"),
            ("category", "best-practices"),
            ("category", "seo"),
        ]
        if self.settings.google_psi_api_key:
            params.append(("key", self.settings.google_psi_api_key))

        async with httpx.AsyncClient(timeout=120.0) as client:
            try:
                resp = await client.get(PSI_API_URL, params=params)
                resp.raise_for_status()
                return resp.json()
            except httpx.TimeoutException:
                logger.warning(f"PSI API timeout for {strategy}")
                return None
            except httpx.HTTPStatusError as e:
                logger.warning(f"PSI API error for {strategy}: {e.response.status_code}")
                return None
            except Exception as e:
                logger.warning(f"PSI API unexpected error for {strategy}: {e}")
                return None

    def _parse_response(self, data: dict, strategy: str) -> dict:
        """Extract scores, CWV, opportunities, diagnostics from PSI response."""
        lighthouse = data.get("lighthouseResult", {})
        categories = lighthouse.get("categories", {})
        audits = lighthouse.get("audits", {})

        # Category scores (0-100)
        scores = {}
        for cat_id, cat_data in categories.items():
            scores[cat_id] = round((cat_data.get("score") or 0) * 100)

        # Field data (CrUX real user metrics)
        field_data = {}
        loading_exp = data.get("loadingExperience", {})
        for metric_id, metric_data in loading_exp.get("metrics", {}).items():
            field_data[metric_id] = {
                "percentile": metric_data.get("percentile"),
                "category": metric_data.get("category"),
            }

        # Lab metrics from Lighthouse
        lab_metrics = {}
        lab_audit_map = {
            "first-contentful-paint": "FCP",
            "largest-contentful-paint": "LCP",
            "total-blocking-time": "TBT",
            "cumulative-layout-shift": "CLS",
            "speed-index": "Speed Index",
            "interactive": "TTI",
        }
        for audit_id, label in lab_audit_map.items():
            audit_data = audits.get(audit_id, {})
            if audit_data:
                lab_metrics[label] = {
                    "value": audit_data.get("numericValue"),
                    "display": audit_data.get("displayValue"),
                    "score": audit_data.get("score"),
                }

        # Opportunities (audits with score < 1)
        opportunities = []
        for opp_id in KEY_OPPORTUNITIES:
            audit_data = audits.get(opp_id, {})
            score = audit_data.get("score")
            if score is not None and score < 1:
                opportunities.append({
                    "id": opp_id,
                    "title": audit_data.get("title", opp_id),
                    "savings_ms": audit_data.get("numericValue"),
                    "display": audit_data.get("displayValue"),
                    "score": score,
                })

        # Diagnostics
        diagnostics = []
        for diag_id in KEY_DIAGNOSTICS:
            audit_data = audits.get(diag_id, {})
            if audit_data:
                diagnostics.append({
                    "id": diag_id,
                    "title": audit_data.get("title", diag_id),
                    "display": audit_data.get("displayValue"),
                    "score": audit_data.get("score"),
                })

        return {
            "strategy": strategy,
            "scores": scores,
            "field_data": field_data,
            "lab_metrics": lab_metrics,
            "opportunities": opportunities,
            "diagnostics": diagnostics,
        }

    def _evaluate(self, results: dict) -> list[dict]:
        """Evaluate scores against quality thresholds."""
        issues = []
        for strategy, data in results.items():
            if "error" in data:
                issues.append({
                    "strategy": strategy,
                    "issue": data["error"],
                    "severity": "info",
                })
                continue

            scores = data.get("scores", {})
            perf = scores.get("performance", 100)
            a11y = scores.get("accessibility", 100)
            seo = scores.get("seo", 100)
            bp = scores.get("best-practices", 100)

            if perf < 50:
                issues.append({"strategy": strategy, "issue": f"Performance score {perf}/100 (poor)", "severity": "critical"})
            elif perf < 90:
                issues.append({"strategy": strategy, "issue": f"Performance score {perf}/100 (needs improvement)", "severity": "major"})

            if a11y < 50:
                issues.append({"strategy": strategy, "issue": f"Accessibility score {a11y}/100 (poor)", "severity": "major"})
            elif a11y < 90:
                issues.append({"strategy": strategy, "issue": f"Accessibility score {a11y}/100 (needs improvement)", "severity": "minor"})

            if seo < 50:
                issues.append({"strategy": strategy, "issue": f"SEO score {seo}/100 (poor)", "severity": "major"})
            elif seo < 90:
                issues.append({"strategy": strategy, "issue": f"SEO score {seo}/100 (needs improvement)", "severity": "minor"})

            if bp < 50:
                issues.append({"strategy": strategy, "issue": f"Best Practices score {bp}/100 (poor)", "severity": "major"})
            elif bp < 90:
                issues.append({"strategy": strategy, "issue": f"Best Practices score {bp}/100 (needs improvement)", "severity": "minor"})

        return issues

    def _build_summary(self, results: dict) -> str:
        parts = []
        for strategy in ("mobile", "desktop"):
            data = results.get(strategy, {})
            if "error" in data:
                parts.append(f"{strategy}: failed")
            else:
                scores = data.get("scores", {})
                perf = scores.get("performance", "?")
                a11y = scores.get("accessibility", "?")
                seo_score = scores.get("seo", "?")
                parts.append(f"{strategy}: perf={perf} a11y={a11y} seo={seo_score}")
        return f"PageSpeed: {', '.join(parts)}"
