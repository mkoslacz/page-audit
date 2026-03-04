from __future__ import annotations

from src.checkers.base import BaseChecker
from src.models.findings import AuditResult, CheckerType

PERF_EXTRACT_JS = """() => {
    const timing = performance.timing;
    const nav = timing.navigationStart;

    // Resource breakdown
    const resources = performance.getEntriesByType('resource');
    const breakdown = {};
    let totalSize = 0;
    for (const r of resources) {
        const type = r.initiatorType || 'other';
        breakdown[type] = (breakdown[type] || 0) + 1;
        totalSize += r.transferSize || 0;
    }

    // Core Web Vitals approximation
    let lcp = null;
    try {
        const lcpEntries = performance.getEntriesByType('largest-contentful-paint');
        if (lcpEntries.length > 0) {
            lcp = lcpEntries[lcpEntries.length - 1].startTime;
        }
    } catch {}

    let cls = null;
    try {
        const clsEntries = performance.getEntriesByType('layout-shift');
        if (clsEntries.length > 0) {
            cls = clsEntries.reduce((sum, e) => sum + (e.hadRecentInput ? 0 : e.value), 0);
        }
    } catch {}

    return {
        dom_content_loaded_ms: timing.domContentLoadedEventEnd - nav,
        load_time_ms: timing.loadEventEnd - nav,
        ttfb_ms: timing.responseStart - nav,
        dom_interactive_ms: timing.domInteractive - nav,
        total_resources: resources.length,
        total_transfer_size_bytes: totalSize,
        resource_breakdown: breakdown,
        lcp_ms: lcp,
        cls: cls,
        dom_elements: document.getElementsByTagName('*').length,
    };
}"""

THRESHOLDS = {
    "lcp_ms": {"good": 2500, "poor": 4000},
    "cls": {"good": 0.1, "poor": 0.25},
    "ttfb_ms": {"good": 800, "poor": 1800},
    "dom_content_loaded_ms": {"good": 3000, "poor": 5000},
    "load_time_ms": {"good": 5000, "poor": 10000},
}


class PerformanceChecker(BaseChecker):
    """Measures page load performance for the target URL and evaluates against CWV thresholds."""

    checker_type = CheckerType.PERFORMANCE

    async def run(self) -> AuditResult:
        perf_data = await self._measure(self.settings.url)
        evaluations = self._evaluate(perf_data)

        poor_count = sum(1 for e in evaluations if e["rating"] == "poor")
        needs_improvement_count = sum(1 for e in evaluations if e["rating"] == "needs_improvement")

        if poor_count > 0:
            summary = f"Performance: {poor_count} poor, {needs_improvement_count} needs improvement out of {len(evaluations)} metrics"
        elif needs_improvement_count > 0:
            summary = f"Performance: {needs_improvement_count} needs improvement out of {len(evaluations)} metrics"
        else:
            summary = f"Performance: all {len(evaluations)} evaluated metrics are good"

        return self._build_result(
            raw_data={
                "metrics": perf_data,
                "evaluations": evaluations,
            },
            summary=summary,
        )

    async def _measure(self, url: str) -> dict:
        page = await self.browser.new_page(url)
        await page.wait_for_timeout(2000)  # let everything settle
        data = await page.evaluate(PERF_EXTRACT_JS)
        data["url"] = url
        await page.context.close()
        return data

    def _evaluate(self, perf_data: dict) -> list[dict]:
        evaluations: list[dict] = []

        for metric, thresholds in THRESHOLDS.items():
            value = perf_data.get(metric)
            if value is None:
                continue

            good = thresholds["good"]
            poor = thresholds["poor"]

            if value <= good:
                rating = "good"
            elif value <= poor:
                rating = "needs_improvement"
            else:
                rating = "poor"

            evaluations.append(
                {
                    "metric": metric,
                    "value": value,
                    "rating": rating,
                    "threshold_good": good,
                    "threshold_poor": poor,
                }
            )

        return evaluations
