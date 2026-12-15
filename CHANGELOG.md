# Changelog

All notable changes to Scrawly. Versions follow [Semantic Versioning](https://semver.org/).

## 1.1.0 — Scrawly Personal (2026-12)

A full feature pass on the fork. Every item below is covered by tests where it can be.

- **WS0:** detached upstream branding, feedback and auto-update off by default,
  release-based updater pointing at this fork.
- **WS1:** 250 real per-page and site-level checks replaced the deferred stubs;
  a manifest guard keeps the registry and documentation in sync.
- **WS2:** the 3,785-line `api.py` was split into `web/core.py`, middleware and nine
  routers; the OpenAPI surface stayed identical.
- **WS3:** multi-provider AI router (Anthropic, OpenAI-compatible, Gemini, DeepSeek,
  OpenRouter, GLM, Ollama, LM Studio, custom) with routing, fallback, retries,
  budgets, redaction and structured output.
- **WS4:** input sources for a static folder (offline), WordPress REST, URL lists and
  sitemap-only mode, static-site build detection and extra platform fingerprints.
- **WS5:** headless MCP with 28 tools, resources, prompts, stdio and token-protected
  streamable HTTP; a script can start and read a crawl without the UI.
- **WS6:** `scrawly-cli` with `crawl`, `audit-dir`, `audit-wp`, `report`, `diff`,
  `serve`; JSON/Markdown/SARIF/JUnit output, baselines and a composite GitHub Action.
- **WS7:** Search Console depth, redirect-map validation, schema generator/validator,
  internal-link suggestions, Telegram/Slack/webhook/email alerts and llms.txt.
- **WS8:** ten e-commerce checks X01–X10 (schema, stock, variants, facets, feeds).
- **WS9:** Persian/RTL interface with a bundled Vazirmatn font, normalization and
  Persian-aware duplicates/readability/URL checks, four new checks C12–C15, offline
  mode, proxy support and distinct blocked-vs-bad-key errors. Total: 264 checks.
- **WS10:** `DATABASE_URL` (SQLite default, PostgreSQL ready), bounded job queue,
  API tokens with Argon2 login and rate limits, and an SSRF guard that rejects
  metadata/private targets and re-checks redirects.
- **WS11:** Windows one-folder build and Inno installer with two browser modes, plus
  a Capacitor Android client that talks to a secured server (never runs the engine).
- **WS12 / WS-UI:** warm flat design tokens, no gradients/glow/emoji/hard-coded hex,
  Figtree + Estedad (Vazirmatn fallback) fonts, WCAG contrast guard, security scan and
  dependency audit.
- **Bilingual interface:** globe button in the navigation rail switches English and
  Persian in one click; the whole interface (dashboard, issues, explorer, reports,
  settings, Android client) is translated, RTL puts the navigation rail on the right,
  and Persian renders with the bundled Estedad typeface. `scripts/check_ui_design.py`
  guards the font and the RTL rules.
- **Release packaging:** Windows installer, Windows portable archive and Android APK;
  bilingual documentation and interface screenshots; `SHA256SUMS.txt` with every Release.

## 1.0.0 (2026-10)

The first public release of **Scrawly Free**: a free, open-source technical SEO and GEO
crawler and site audit tool for macOS, Windows and Linux.

### Highlights

- **No account, no sign-up, no limits.** Install and start auditing.
- **250 checks** across 23 areas: crawlability, indexability, redirects, titles and meta,
  canonicals, content quality, structured data, internal links, Core Web Vitals, AI search
  readiness (GEO), the agentic web, accessibility, security, international and more.
- **Reports** as HTML or PDF, saved wherever you choose.
- **Safe WordPress fixes** with a rollback snapshot before every change.
- **One-line installers** for macOS, Linux and Windows that add Scrawly to your apps.
- **Automatic updates** that only install versions whose tests passed.
- **Send feedback** from inside the app, with an email or GitHub fallback.

### Reliability and security work in this release

- PDF reports: the crawler browser is now downloaded automatically when missing, which
  fixes failed PDF saves after an update.
- The local engine only accepts requests from the Scrawly window.
- Crawled page content can never run as code in the app.
- robots.txt is respected for every page, not just the first one.
- Server errors (5xx) and rate limits (429) are recorded instead of silently dropped, and a
  failing robots.txt or sitemap no longer stops an audit.
- Sites whose address redirects to another host (for example to `www`) and international
  (IDN) domains are crawled fully.
- Crawls fetch pages in parallel again, as configured.
- Images and other files linked from pages are no longer audited as pages.
- The WordPress fix agent uses an explicit list of which issues it may fix, asks before
  any live change, and reverts on the same site the fix was made on.
- TLS certificate expiry and robots.txt content-type checks now run.
- Dates and times display in your local time zone.
