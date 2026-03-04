from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from src.llm.client import LLMClient
from src.llm.prompts import (
    SYSTEM_PROMPT,
    build_llm_review_prompt,
    build_synthesis_prompt,
    build_visual_prompt,
)
from src.models.findings import AuditResult


class Synthesizer:
    """Four-stage LLM pipeline:
    1. Visual analysis — per screenshot
    2. Open-ended LLM review — raw page snapshot for Claude to freely analyze
    3. Interactive exploration — findings from Claude's browser-based testing (if present)
    4. Final consolidation — all data combined into one unified, deduplicated audit report
    """

    def __init__(self, llm_client: LLMClient, log: Callable[[str], None] | None = None):
        self.llm = llm_client
        self._log = log or (lambda _: None)

    def _total_stages(self, results: list[AuditResult]) -> int:
        """Count how many stages will actually run."""
        stages = 2  # visual + final always run
        if any(r.checker_type.value == "llm_review" for r in results):
            stages += 1
        if any(r.checker_type.value == "interactive" for r in results):
            stages += 1
        return stages

    def synthesize(
        self, results: list[AuditResult], screenshots: list[dict]
    ) -> str:
        """Run full synthesis pipeline and return markdown report string."""
        total = self._total_stages(results)
        stage = [0]  # mutable counter for labeling

        def next_stage() -> str:
            stage[0] += 1
            return f"Stage {stage[0]}/{total}"

        visual_analyses = self._stage_visual(screenshots, next_stage)
        llm_review_analysis = self._stage_llm_review(results, next_stage)
        interactive_analysis = self._stage_interactive(results, next_stage)
        return self._stage_final_synthesis(
            results, visual_analyses, llm_review_analysis, interactive_analysis, next_stage
        )

    # -- Stage 1: Visual -------------------------------------------------

    def _stage_visual(
        self, screenshots: list[dict], label: Callable[[], str]
    ) -> list[dict]:
        """Send screenshots to Claude Vision for qualitative analysis."""
        if not screenshots:
            return []

        stage_label = label()

        # Build (path, viewport) tuples from the screenshots list
        screenshot_paths: list[tuple[Path, str]] = []
        for s in screenshots:
            path = Path(s["path"])
            if path.exists():
                screenshot_paths.append((path, s["viewport"]))

        if not screenshot_paths:
            return []

        prompt = build_visual_prompt(screenshots)
        try:
            self._log(
                f"  [{stage_label}] Analyzing {len(screenshot_paths)} screenshot(s)..."
            )
            analysis = self.llm.analyze_screenshots(
                screenshot_paths=screenshot_paths,
                prompt=prompt,
            )
        except Exception as e:
            analysis = f"Visual analysis failed: {e}"

        return [
            {
                "viewports": [s["viewport"] for s in screenshots],
                "analysis": analysis,
            }
        ]

    # -- Stage 2: Open-ended LLM review ----------------------------------

    def _stage_llm_review(
        self, results: list[AuditResult], label: Callable[[], str]
    ) -> str | None:
        """Send raw page snapshot for open-ended Claude analysis."""
        llm_review_result = None
        for r in results:
            if r.checker_type.value == "llm_review":
                llm_review_result = r
                break

        if not llm_review_result:
            return None

        stage_label = label()

        snapshot = llm_review_result.raw_data.get("snapshot", {})

        snapshot_json = json.dumps(
            snapshot, indent=2, default=str, ensure_ascii=False
        )

        if len(snapshot_json) > 40_000:
            snapshot_json = self._truncate_snapshot(snapshot)

        prompt = build_llm_review_prompt(snapshot_json)

        try:
            self._log(
                f"  [{stage_label}] Running open-ended LLM review of page structure..."
            )
            return self.llm.analyze_text(
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt,
                max_tokens=4096,
            )
        except Exception as e:
            self._log(f"  [yellow]LLM review failed: {e}[/yellow]")
            return f"LLM review failed: {e}"

    # -- Stage 3: Interactive exploration ---------------------------------

    def _stage_interactive(
        self, results: list[AuditResult], label: Callable[[], str]
    ) -> dict | None:
        """Extract and compact interactive exploration findings."""
        interactive_result = None
        for r in results:
            if r.checker_type.value == "interactive":
                interactive_result = r
                break

        if not interactive_result:
            return None

        stage_label = label()
        self._log(
            f"  [{stage_label}] Processing interactive exploration findings..."
        )

        return self._compact_interactive(interactive_result.raw_data)

    # -- Stage 4: Final consolidation -------------------------------------

    def _stage_final_synthesis(
        self,
        results: list[AuditResult],
        visual_analyses: list[dict],
        llm_review_analysis: str | None,
        interactive_analysis: dict | None,
        label: Callable[[], str],
    ) -> str:
        """Compact all checker data, combine with LLM outputs, and synthesize."""
        compacted_results = []
        for r in results:
            if r.checker_type.value in ("visual", "llm_review", "interactive"):
                continue
            compacted = self._compact_checker_data(r.checker_type.value, r.raw_data)
            compacted_results.append(
                {
                    "type": r.checker_type.value,
                    "summary": r.summary,
                    "data": compacted,
                }
            )

        all_data: dict = {
            "visual_analyses": visual_analyses,
            "checker_results": compacted_results,
        }
        if llm_review_analysis:
            all_data["llm_open_review"] = llm_review_analysis
        if interactive_analysis:
            all_data["interactive_exploration"] = interactive_analysis

        raw_json = json.dumps(all_data, indent=2, default=str, ensure_ascii=False)
        stage_label = label()
        self._log(
            f"  Final payload: {len(raw_json):,} chars (~{len(raw_json) // 4:,} tokens)"
        )

        self._log(f"  [{stage_label}] Generating consolidated final report...")
        return self.llm.analyze_text(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=build_synthesis_prompt(raw_json),
            max_tokens=8192,
        )

    # -- Per-checker data compaction --------------------------------------

    def _compact_checker_data(self, checker_type: str, raw_data: dict) -> dict:
        """Intelligently compact raw checker data for final synthesis.

        Each checker type gets dedicated logic to keep the signal
        (broken links, issues, failures) and drop the noise
        (full link lists, raw HTML text, repetitive entries).
        """
        compactor = {
            "links": self._compact_links,
            "seo": self._compact_seo,
            "content": self._compact_content,
            "navigation": self._compact_passthrough,
            "forms": self._compact_passthrough,
            "responsive": self._compact_passthrough,
            "performance": self._compact_performance,
            "pagespeed": self._compact_pagespeed,
        }
        fn = compactor.get(checker_type, self._compact_passthrough)
        return fn(raw_data)

    def _compact_links(self, data: dict) -> dict:
        """Links checker: keep broken links, drop full lists."""
        broken = data.get("broken_links", [])
        return {
            "total_links": data.get("total_links", 0),
            "broken_links": broken,
            "broken_count": len(broken),
        }

    def _compact_seo(self, data: dict) -> dict:
        """SEO checker: keep issues found during audit."""
        issues = data.get("issues", [])
        return {
            "issues": issues,
            "issue_count": len(issues),
            "schemas_count": len(data.get("schemas", [])),
        }

    def _compact_content(self, data: dict) -> dict:
        """Content checker: keep analysis results, drop raw body text."""
        result: dict = {}
        if "element_counts" in data:
            result["element_counts"] = data["element_counts"]
        if "sections" in data:
            sections = data.get("sections", {})
            result["sections"] = {
                name: {
                    "present": sec is not None,
                    "text_length": len(sec.get("text", "")) if sec else 0,
                }
                for name, sec in (sections or {}).items()
            }
        if "issues" in data:
            result["issues"] = data["issues"]
        if "word_count" in data:
            result["word_count"] = data["word_count"]
        return result

    def _compact_performance(self, data: dict) -> dict:
        """Performance checker: keep evaluation metrics."""
        result: dict = {}
        if "metrics" in data:
            result["metrics"] = data["metrics"]
        if "evaluations" in data:
            result["evaluations"] = data["evaluations"]
        if "resource_breakdown" in data:
            result["resource_breakdown"] = data["resource_breakdown"]
        return result

    def _compact_pagespeed(self, data: dict) -> dict:
        """PageSpeed checker: keep scores, lab metrics, top 10 opportunities."""
        result: dict = {}
        for strategy in ("mobile", "desktop"):
            strategy_data = data.get(strategy, {})
            if not strategy_data:
                continue
            compact: dict = {}
            if "scores" in strategy_data:
                compact["scores"] = strategy_data["scores"]
            if "lab_metrics" in strategy_data:
                compact["lab_metrics"] = strategy_data["lab_metrics"]
            if "opportunities" in strategy_data:
                compact["opportunities"] = strategy_data["opportunities"][:10]
            result[strategy] = compact
        return result

    def _compact_interactive(self, data: dict) -> dict:
        """Interactive checker: keep findings text + action summary, drop full trace."""
        exploration = data.get("exploration", {})

        actions = exploration.get("action_trace", [])
        # Keep only actions that had errors (most interesting for report)
        errored = [
            {"step": a["step"], "action": a["action"], "error": a.get("error")}
            for a in actions
            if a.get("error")
        ]
        return {
            "url": exploration.get("url", ""),
            "total_steps": exploration.get("total_steps", 0),
            "stop_reason": exploration.get("stop_reason", ""),
            "findings_text": exploration.get("findings_text", ""),
            "errored_actions": errored,
            "error_count": len(errored),
        }

    def _compact_passthrough(self, data: dict) -> dict:
        """Small checkers (navigation, forms, responsive): pass through as-is."""
        return data

    # -- Snapshot truncation (for stage 2) --------------------------------

    def _truncate_snapshot(self, snapshot: dict) -> str:
        """Truncate snapshot fields to fit within stage 2 context limits."""
        truncated = dict(snapshot)
        if "head_html" in truncated:
            truncated["head_html"] = truncated["head_html"][:4000]
        if "aria_tree" in truncated:
            truncated["aria_tree"] = truncated["aria_tree"][:8000]
        for name, frag in (truncated.get("section_fragments") or {}).items():
            if isinstance(frag, dict) and "outerHTML" in frag:
                frag["outerHTML"] = frag["outerHTML"][:2000]
        if "scripts" in truncated and len(truncated["scripts"]) > 30:
            truncated["scripts"] = truncated["scripts"][:30]
            truncated["scripts_note"] = "Truncated to first 30"
        if "images" in truncated and len(truncated["images"]) > 20:
            truncated["images"] = truncated["images"][:20]
            truncated["images_note"] = "Truncated to first 20"
        return json.dumps(truncated, indent=2, default=str, ensure_ascii=False)
