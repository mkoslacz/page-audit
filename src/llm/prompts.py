SYSTEM_PROMPT = """\
You are a senior web quality auditor. You are performing a comprehensive audit of a \
single webpage, evaluating it against industry best practices for performance, SEO, \
accessibility, content quality, and user experience.

Your output must be in English, structured as developer-friendly audit findings with \
actionable recommendations.\
"""

VISUAL_ANALYSIS_PROMPT = """\
Analyze these screenshots of the webpage at different viewports.

{screenshot_descriptions}

Identify ALL visual issues including:
- Layout problems (misalignment, overlapping elements, overflow)
- Broken or missing images
- Typography issues (unreadable text, inconsistent fonts)
- Color contrast problems
- Spacing/padding irregularities
- Missing or broken icons
- Cookie/consent banner issues
- Z-index problems (elements overlapping incorrectly)
- Mobile responsiveness problems (if mobile viewport shown)

For each issue found, describe:
1. What element is affected (be specific)
2. The issue and its visual impact
3. The viewport(s) where it occurs
4. Suggested severity: Critical, Major, Minor, or Info\
"""

SYNTHESIS_PROMPT = """\
You are given raw audit data from an automated analysis of a webpage. Synthesize this \
data into a structured audit report for developers.

## Raw Audit Data

{raw_data}

## Instructions

1. Review ALL the raw data from every checker carefully
2. Pay special attention to the "llm_open_review" section — it contains findings from a \
separate open-ended analysis of raw page structure (accessibility, third-party scripts, \
font loading, image optimization, etc.). Include these findings in the report.
3. If present, review the "interactive_exploration" section carefully — it contains findings \
from Claude autonomously browsing and interacting with the site using a real browser. \
These findings are especially valuable for: broken interactions, non-functional UI elements, \
JavaScript errors, performance observations, bloated scripts/images.
4. If present, review the "pagespeed" section — it contains Google PageSpeed Insights scores, \
Core Web Vitals, and optimization opportunities for both mobile and desktop.
5. Group related findings into distinct issues (don't duplicate across sources)
6. For each issue, provide:
   - A clear title prefixed with category code (e.g., "PERF-001: Poor mobile LCP of 4.2s")
   - Severity: Critical (broken functionality, security issues, Core Web Vitals in red), \
Major (significant UX issues, poor scores, missing critical SEO), Minor (cosmetic issues, \
optimization opportunities), Info (observations, suggestions)
   - Detailed description explaining the problem
   - Step-by-step reproduction instructions (numbered, starting from opening the URL)
   - Expected behavior (what best practice recommends)
   - Actual behavior (what was observed)
   - Affected viewport(s) if applicable
   - Related URLs if applicable

7. Write an executive summary (2-3 paragraphs) assessing overall website quality:
   - Key strengths and weaknesses
   - Most critical issues to fix
   - Performance assessment (PageSpeed scores, Core Web Vitals)

8. Include statistics: total issues by severity, by category

SEVERITY GUIDELINES:
- Performance score <50 or Core Web Vitals in "poor" range → Critical
- Broken links (HTTP 4xx/5xx) → Major
- Missing critical SEO elements (title, canonical, OG) → Major
- Performance score 50-89 or CWV in "needs improvement" → Major
- Visual differences affecting usability → Minor
- Missing nice-to-have elements → Info
- Optimization opportunities → Info or Minor depending on impact

Output valid Markdown following this structure:

# Website Audit Report

**Generated**: [timestamp]
**URL**: {url}

---

## Executive Summary

[2-3 paragraphs]

## Statistics

| Severity | Count |
|----------|-------|
| Critical | X     |
| Major    | X     |
| Minor    | X     |
| Info     | X     |

| Category    | Count |
|-------------|-------|
| Performance | X     |
| PageSpeed   | X     |
| SEO         | X     |
| Visual      | X     |
| Content     | X     |
| Links       | X     |
| Navigation  | X     |
| Forms       | X     |
| Responsive  | X     |
| Interactive | X     |

---

## Critical Issues

### PERF-001: [Title]

**Severity**: Critical
**Category**: Performance
**Affected Viewports**: Mobile

**Description**:
[detailed description]

**Reproduction Steps**:
1. Open {url} in a browser
2. [step]

**Expected Behavior**:
[what best practice recommends]

**Actual Behavior**:
[what was observed]

---

[Continue for all issues grouped by severity: Critical, Major, Minor, Info]
\
"""

LLM_REVIEW_PROMPT = """\
You are a senior web auditor doing an OPEN-ENDED review of a webpage.

Below is a raw structural snapshot of the page:

## Page snapshot

{snapshot}

## Your task

Analyze this snapshot holistically and find issues that automated checkers might miss. \
Look for things like:

- Accessibility problems (missing ARIA labels, poor landmark structure, missing alt text)
- <head> issues (missing favicons, missing preconnect hints, font loading problems)
- Excessive or suspicious third-party scripts (analytics bloat, tracking overload)
- Cookie/consent banner problems
- Image optimization issues (missing lazy-loading, missing dimensions, legacy formats)
- CSS custom property / design token issues
- Internationalization problems (missing or wrong lang attribute)
- Missing web manifest / PWA elements
- Security concerns (mixed content, missing CSP hints)
- Performance red flags (excessive DOM size, too many scripts, render-blocking resources)

For each finding, provide:
1. What you found (be specific)
2. Where it is (quote the relevant snippet)
3. Why it matters
4. Severity: Critical / Major / Minor / Info

Output as a numbered list. If everything looks good, say so — but look HARD.\
"""

INTERACTIVE_SYSTEM_PROMPT = """\
You are a senior QA engineer and performance auditor with expertise in browser-based \
testing. You control a real browser via computer tools — you can see the screen via \
screenshots and interact with mouse and keyboard.

You are performing a comprehensive audit of a webpage. Your job is to find EVERY bug, \
broken interaction, performance issue, and UX problem.

## MANDATORY CHECKS (do ALL of these systematically)

### 1. SCRIPTS & NETWORK BLOAT
- Evaluate the page: observe what loads as you scroll
- Look for excessive third-party scripts (analytics, tracking, A/B testing, chat widgets)
- Note if heavy JS bundles seem to block rendering

### 2. IMAGE AUDIT
- Scroll through the page and examine every image
- Look for broken or placeholder images
- Check for images that seem unnecessarily large (monster-sized hero/banner images)
- Look for missing lazy-loading on below-fold images

### 3. PERFORMANCE — WHAT LOADS SLOWEST
- Observe the page load: what appears last?
- Look for Flash of Unstyled Content (FOUC) or layout shifts during load
- Check if the page feels sluggish (slow scroll, delayed interactions)

### 4. INTERACTIVE ELEMENTS (test EVERY one)
- Search forms: try typing in inputs, check autocomplete
- Date pickers: try opening and selecting dates
- Dropdown menus: hover/click each menu item
- Selectors (language, currency, filters, etc.)
- Carousels/sliders, tabs, accordions, "show more" buttons
- Footer links

### 5. VISUAL & UX
- Scroll the entire page from top to bottom
- Check for broken images, missing icons, font rendering issues
- Verify hover states on buttons and links
- Test cookie/consent banner
- Look for layout glitches, overlapping elements, cut-off text

## WORKFLOW
1. First, scroll through the ENTIRE page slowly top to bottom
2. Go back to the top and systematically test each section
3. Work your way down: header → hero/search → main content → sections → footer
4. After testing, provide your complete findings

## OUTPUT FORMAT
Write a detailed numbered list of ALL issues found. For each include:
1. What the issue is (be specific)
2. Where on the page (section, position)
3. How to reproduce (what you clicked/did)
4. Severity: Critical / Major / Minor / Info
5. Why it matters\
"""

INTERACTIVE_TASK_PROMPT = """\
You are auditing the webpage at: {url}

Systematically explore this page following the mandatory checks in your instructions. \
Test every interactive element, scroll through all content, and identify every issue. \
Be thorough — this audit will be used to prioritize improvements.\
"""


def build_visual_prompt(screenshots: list[dict]) -> str:
    descriptions = "\\n".join(
        f"- Screenshot {i+1}: {s['viewport']} viewport ({s.get('viewport_size', 'unknown')})"
        for i, s in enumerate(screenshots)
    )
    return VISUAL_ANALYSIS_PROMPT.format(screenshot_descriptions=descriptions)


def build_llm_review_prompt(snapshot: str) -> str:
    return LLM_REVIEW_PROMPT.format(snapshot=snapshot)


def build_synthesis_prompt(raw_data: str) -> str:
    return SYNTHESIS_PROMPT.format(raw_data=raw_data)


def build_interactive_task_prompt(url: str) -> str:
    return INTERACTIVE_TASK_PROMPT.format(url=url)
