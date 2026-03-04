# page-audit

General-purpose single-URL website audit tool. Runs 11 independent checkers via headless Chromium and the Google PageSpeed Insights API, then synthesizes findings into a structured, developer-friendly audit report using Claude.

## What it checks

| Checker | Description |
|---------|-------------|
| `visual` | Full-page screenshots at 3 viewports (mobile, tablet, desktop) for visual issue detection |
| `links` | Broken link detection (HTTP 4xx/5xx), internal/external link classification |
| `seo` | SEO best-practice validation: title, meta, canonical, Open Graph, JSON-LD, headings |
| `content` | Page structure analysis: sections, element counts, content completeness |
| `navigation` | Menu/dropdown interaction testing, nav structure analysis |
| `forms` | Form presence, field validation, autocomplete, date picker, submission testing |
| `responsive` | Horizontal overflow, mobile menu, oversized images, touch targets, text readability |
| `performance` | Browser performance metrics (DOM load, TTFB, LCP, CLS) evaluated against Core Web Vitals thresholds |
| `pagespeed` | Google PageSpeed Insights: Lighthouse scores, Core Web Vitals, optimization opportunities, diagnostics |
| `llm_review` | Raw DOM/ARIA tree sent to Claude for open-ended quality analysis — catches things no coded checker covers |
| `interactive` | Claude Computer Use autonomously explores and tests the page in a real browser (opt-in) |

## Output

A Markdown report with issues categorized by severity:

- **Critical** — broken functionality, security issues, Core Web Vitals in "poor" range
- **Major** — significant UX issues, poor PageSpeed scores, missing critical SEO elements
- **Minor** — cosmetic issues, optimization opportunities
- **Info** — observations, best-practice suggestions

Each issue includes: description, step-by-step reproduction, expected vs actual behavior, affected viewports, and related URLs.

When Claude auth is configured, the report is synthesized by an LLM that also performs visual screenshot analysis. Without auth, a raw data report is generated instead.

## Requirements

- Python 3.11+
- Chromium (installed automatically via Playwright)
- Google PageSpeed Insights API key (optional — works without, but rate-limited)
- Anthropic auth (optional — for LLM-powered report synthesis):
  - **API key** from [console.anthropic.com](https://console.anthropic.com/), or
  - **OAuth token** from Claude Code / Claude Max subscription

## Setup

```bash
git clone https://github.com/mkoslacz/page-audit.git
cd page-audit

python3 -m venv .venv
source .venv/bin/activate
pip install -e .
playwright install chromium

# (Optional) Configure auth
export ANTHROPIC_API_KEY=sk-ant-...        # or ANTHROPIC_OAUTH_TOKEN=oat-...
export GOOGLE_PSI_API_KEY=AIza...          # optional, for PageSpeed checker
```

## Usage

```bash
# Full audit (all default checkers)
page-audit audit https://example.com

# Specific checkers only
page-audit audit https://example.com -c seo -c links -c pagespeed

# With PageSpeed API key
page-audit audit https://example.com --psi-api-key AIza...

# Use a different Claude model
page-audit audit https://example.com --model claude-opus-4-6

# Interactive mode — Claude explores the page in a visible browser
page-audit audit https://example.com -c interactive --headed --interactive-steps 10

# Fresh run ignoring cache
page-audit audit https://example.com --no-cache

# Clear cached results
page-audit clear-cache

# List available checkers
page-audit list-checkers
```

## Configuration

Environment variables (or `.env` file):

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | _(none)_ | Anthropic API key for LLM synthesis |
| `ANTHROPIC_OAUTH_TOKEN` | _(none)_ | OAuth token from Claude Code / Claude Max |
| `GOOGLE_PSI_API_KEY` | _(none)_ | Google PageSpeed Insights API key |
| `PAGEAUDIT_URL` | _(none)_ | Default URL to audit |
| `PAGEAUDIT_OUTPUT_DIR` | `./output` | Output directory for reports and screenshots |
| `PAGEAUDIT_CACHE_ENABLED` | `true` | Cache checker results between runs |
| `PAGEAUDIT_LLM_MODEL` | `claude-sonnet-4-20250514` | Claude model for synthesis |

## How synthesis works

1. **Stage 1 — Visual analysis**: Screenshots at 3 viewports are sent to Claude Vision for qualitative issue detection
2. **Stage 2 — Open-ended LLM review**: Raw page snapshot (DOM tree, `<head>`, scripts, images, CSS variables) is sent to Claude for open-ended analysis — catches accessibility issues, missing favicons, font-loading problems, third-party script bloat, etc.
3. **Stage 3 — Interactive exploration** (opt-in): Claude autonomously browses the page using Computer Use, testing interactions, checking performance feel, finding bugs
4. **Stage 4 — Final consolidation**: All checker data + PageSpeed scores + visual analyses + LLM review + interactive findings → Claude generates a unified, deduplicated report

Raw data is automatically compacted before synthesis to optimize token usage.

## License

MIT
