<p align="center">
  <img src="assets/icons/scrawly.png" width="112" height="112" alt="Scrawly Personal logo">
</p>

<!-- mcp-name: io.github.AmirRezaFarhadi/scrawly -->

<h1 align="center">Scrawly Personal: the free, open-source SEO crawler and site audit tool</h1>

<p align="center">
  <a href="README.fa.md"><b>فارسی</b></a> · <a href="docs/INSTALL.md">Installation</a> · <a href="#documentation">Documentation</a>
</p>

**English** · [فارسی](README.fa.md)

<p align="center">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-6366f1"></a>
  <img alt="Windows, Android and server" src="https://img.shields.io/badge/platform-Windows%20%7C%20Android%20%7C%20server-6366f1">
  <img alt="264 SEO checks" src="https://img.shields.io/badge/checks-264-a855f7">
  <a href="https://github.com/AmirRezaFarhadi/scrawly-seo-crawler/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/AmirRezaFarhadi/scrawly-seo-crawler?color=a855f7"></a>
</p>

**Scrawly Personal** is a free, open-source SEO crawler and technical site audit tool. It
runs locally, needs no account, and checks every page for 264 technical SEO, GEO
(Generative Engine Optimization) and agentic-web issues. The interface works in English
and Persian, with right-to-left layout, Persian digits, Jalali dates and a Persian text
normalizer. For WordPress sites it can also apply safe, reversible fixes.

Scrawly Personal is a personal fork of [Scrawly](https://github.com/IliasSami/scrawly-seo-crawler)
by Ilias Sami, maintained by Amir Reza Farhadi and released under the MIT License. See
[UPSTREAM.md](UPSTREAM.md) for what changed in this fork.

> **In one sentence:** a free desktop app that audits any website for the technical issues
> that affect Google rankings and AI-search visibility, with no account and no page limit.

<p align="center">
  <img src="site/images/scrawly-free-seo-crawler-built-for-google-and-ai-search-hero.png" width="900" alt="Scrawly Personal hero">
</p>

<!--
## Download

Pick the file that fits your computer. Everything is on the
[latest Release](https://github.com/AmirRezaFarhadi/scrawly-seo-crawler/releases/latest).

| File | Who should pick it | Notes |
|---|---|---|
| `Scrawly-Personal-Setup-1.1.0.exe` | Windows users who want a normal installer | Adds Start Menu and desktop shortcuts. Unsigned, so SmartScreen may warn. |
| `Scrawly-Personal-1.1.0-windows-portable.zip` | Windows users who prefer no installation | Extract and run `Scrawly.exe`. Good for a USB stick or a locked-down PC. |
| `Scrawly-Personal-1.1.0.apk` | Android users | A client only. It connects to a Scrawly server running in server mode; the engine cannot run on a phone. |

Every release also includes `SHA256SUMS.txt`. Check the hash before running a file:
`Get-FileHash .\\Scrawly-Personal-Setup-1.1.0.exe -Algorithm SHA256` on Windows, or
`sha256sum` on Linux and macOS.

> The Android app is a client. It signs in to a server that runs Scrawly in server mode,
> queues an audit and shows the health score and issues. It does not crawl on the phone.
> Read [docs/en/server-android.md](docs/en/server-android.md) before installing it.

If a build step or signing secret was missing, the Release notes say so. A debug-signed
APK has no official signature.
-->

## Installation status

Pre-built installer, portable archive and Android APK downloads are temporarily hidden
while GitHub Actions access is under review. No official build is currently published.

For the current installation and source-build instructions, see
[docs/INSTALL.md](docs/INSTALL.md).

## What Scrawly Personal checks

Scrawly Personal runs **264 checks** grouped into 23 areas, and every one of them is
implemented against real page or site data. Every finding comes with why it matters,
how to fix it, and the exact pages affected.

| Area | Examples |
|---|---|
| **Crawlability and indexability** | robots.txt rules, meta robots and `X-Robots-Tag`, noindex conflicts, orphan pages, crawl depth |
| **Response codes and redirects** | 4xx and 5xx pages, redirect chains and loops, temporary vs permanent redirects |
| **Titles, meta and headings** | missing, duplicate, too long or too short titles; pixel-width truncation; meta descriptions too thin for AI; H1 and heading order |
| **Canonicalization** | missing, conflicting, cross-domain or non-indexable canonicals |
| **Content quality** | thin and duplicate content, near-duplicates, readability |
| **Structured data** | JSON-LD, Microdata and RDFa, with schema validation and rich-result property checks |
| **Internal linking and architecture** | link graph, internal PageRank ("authority"), broken links, generic anchors |
| **External and outbound links** | broken outbound links, redirecting links, insecure links, sponsored/affiliate detection, optional spam-domain blocklist |
| **Images and media** | missing alt text, oversized or undersized images, broken images, missing image sitemap entries |
| **Performance and Core Web Vitals** | PageSpeed Insights lab and field (CrUX) data, TTFB, page weight |
| **AI search readiness (GEO)** | which AI crawlers you allow or block, `llms.txt`, AI citation readiness |
| **Agentic web** | how well AI agents can read and operate your site |
| **E-commerce** | product schema, price and availability, breadcrumbs, review markup, variants |
| **And more** | hreflang, XML sitemaps, security and TLS, mobile, JavaScript rendering, pagination, WordPress specifics |

The full catalogue, with severity and fix tier for every check, is in
[docs/CHECK_MANIFEST.yaml](docs/CHECK_MANIFEST.yaml) (264 checks, none deferred).

## Languages and themes

The interface is bilingual. The globe button in the navigation rail switches between
English and Persian in one click; Settings, Language and display keeps the same switch
next to the digits and Jalali date options. Persian switches the whole layout to
right-to-left, renders with the bundled Estedad typeface (Vazirmatn as fallback, both
shipped inside the app so it works offline), uses Persian digits and Jalali dates where
enabled, and normalizes Persian text (Arabic yeh and kaf, three digit sets, half-space,
tatweel) so duplicate pages are detected correctly. The same screens in both languages
and both themes are in `docs/screenshots/<language>/<theme>/`.

## Screenshots

Real screenshots of the running app, captured with Playwright in light and dark themes.

### English, light theme

| Dashboard | Issues | Explorer | Reports | Settings |
|---|---|---|---|---|
| ![Dashboard](docs/screenshots/en/light/dashboard.png) | ![Issues](docs/screenshots/en/light/issues.png) | ![Explorer](docs/screenshots/en/light/explorer.png) | ![Reports](docs/screenshots/en/light/reports.png) | ![Settings](docs/screenshots/en/light/settings.png) |

### English, dark theme

| Dashboard | Issues | Explorer | Reports | Settings |
|---|---|---|---|---|
| ![Dashboard](docs/screenshots/en/dark/dashboard.png) | ![Issues](docs/screenshots/en/dark/issues.png) | ![Explorer](docs/screenshots/en/dark/explorer.png) | ![Reports](docs/screenshots/en/dark/reports.png) | ![Settings](docs/screenshots/en/dark/settings.png) |

### Persian, light theme

| داشبورد | مسائل | کاوشگر | گزارش‌ها | تنظیمات |
|---|---|---|---|---|
| ![داشبورد](docs/screenshots/fa/light/dashboard.png) | ![مسائل](docs/screenshots/fa/light/issues.png) | ![کاوشگر](docs/screenshots/fa/light/explorer.png) | ![گزارش‌ها](docs/screenshots/fa/light/reports.png) | ![تنظیمات](docs/screenshots/fa/light/settings.png) |

### Persian, dark theme

| داشبورد | مسائل | کاوشگر | گزارش‌ها | تنظیمات |
|---|---|---|---|---|
| ![داشبورد](docs/screenshots/fa/dark/dashboard.png) | ![مسائل](docs/screenshots/fa/dark/issues.png) | ![کاوشگر](docs/screenshots/fa/dark/explorer.png) | ![گزارش‌ها](docs/screenshots/fa/dark/reports.png) | ![تنظیمات](docs/screenshots/fa/dark/settings.png) |

## What is included

JavaScript rendering, custom extraction, saved crawl profiles, a 3D site graph and depth
tree, crawl-to-crawl comparison, scheduled audits with regression alerts, Google Search
Console and GA4 data, branded HTML and PDF reports, an AI writer for titles and meta
descriptions (bring your own AI key), and an MCP server so AI assistants can work with
your audits ([docs/en/mcp.md](docs/en/mcp.md)).

## GEO and AEO: auditing for AI search

- **AI crawler access:** which AI bots (GPTBot, ClaudeBot, PerplexityBot,
  Google-Extended, OAI-SearchBot and others) your robots.txt and firewall allow or block.
- **`llms.txt`:** whether you publish a curated index for AI systems, and its quality.
- **Meta as AI context:** flags descriptions too thin to understand and can draft an
  entity-rich one from the page's own content.
- **Entities and structured data:** the schema and named entities that help search engines
  and AI understand what a page is about.

## Fix WordPress issues safely

Connect a WordPress site with the lightweight **Scrawly Connector** plugin and Scrawly Personal
can fix titles, meta descriptions, canonicals and redirects for you:

- a **rollback snapshot is saved before every change**, and every fix can be undone;
- changes to the live site always **ask for your confirmation first**;
- higher-risk issues are **never auto-applied**; they are flagged for a person to review.

See [docs/WORDPRESS_CONNECTOR.md](docs/WORDPRESS_CONNECTOR.md). Every other site (Shopify,
Wix, Webflow, Next.js, custom) gets the full read-only audit.

## Privacy

Scrawly Personal has no accounts and no analytics. Your crawls, findings and reports are
stored on your computer only. It connects to the websites you choose to audit, GitHub
Releases when you ask for an update (auto-update is off by default), services you
configure (PageSpeed Insights, Search Console, your AI provider), and a feedback endpoint
you configure. Report security issues as described in [SECURITY.md](SECURITY.md).

## Android, honestly

The audit engine (Python, Playwright, lxml) **cannot run on a phone**. The Android
project in [`mobile/`](mobile/) is a Capacitor client that connects to a secured
server-mode Scrawly ([docs/en/server-android.md](docs/en/server-android.md)) with a bearer
token: sign in, start a crawl, see the health score and issue list, and send a Telegram
summary. It is not published anywhere, and the CI build only signs with secrets. Server
mode must be finished and secured before distributing it.

## Documentation

English and Persian pages live in `docs/en` and `docs/fa` with the same page names.

- [docs/en/install.md](docs/en/install.md): download and install on Windows and Android
- [docs/en/first-audit.md](docs/en/first-audit.md): your first audit
- [docs/en/ai-setup.md](docs/en/ai-setup.md): AI setup and choosing models
- [docs/en/mcp.md](docs/en/mcp.md): MCP server
- [docs/en/cli-action.md](docs/en/cli-action.md): CLI and the GitHub Action
- [docs/en/static-wordpress.md](docs/en/static-wordpress.md): static folder and WordPress modes
- [docs/en/server-android.md](docs/en/server-android.md): server mode and Android
- [docs/en/build-from-source.md](docs/en/build-from-source.md): build from source
- [docs/en/troubleshooting.md](docs/en/troubleshooting.md): troubleshooting
- [docs/en/faq.md](docs/en/faq.md): FAQ
- [docs/fa/README.md](docs/fa/README.md): راهنمای فارسی
- [UPSTREAM.md](UPSTREAM.md): origin of this fork and how to pull upstream changes
- [docs/DESKTOP.md](docs/DESKTOP.md): install, update, Linux notes and troubleshooting
- [docs/WORDPRESS_CONNECTOR.md](docs/WORDPRESS_CONNECTOR.md): the WordPress fix plugin
- [docs/MCP.md](docs/MCP.md): use your audits from AI assistants (MCP)
- [docs/CLI.md](docs/CLI.md): terminal commands, baseline gating and the GitHub Action
- [docs/WINDOWS_BUILD.md](docs/WINDOWS_BUILD.md): Windows installer and browser modes
- [docs/I18N.md](docs/I18N.md): Persian, RTL, offline mode and proxy setup
- [docs/SERVER.md](docs/SERVER.md): remote server mode, tokens and SSRF protection
- [docs/ANDROID.md](docs/ANDROID.md): the Capacitor client and its limitations
- [docs/SEO_FEATURES.md](docs/SEO_FEATURES.md): GSC depth, migrations, schema, e-commerce
- [docs/CHECK_MANIFEST.yaml](docs/CHECK_MANIFEST.yaml): the full check catalogue
- [CHANGELOG.md](CHANGELOG.md): what changed in each release

## Contributing and feedback

- **On GitHub:** [open an issue](https://github.com/AmirRezaFarhadi/scrawly-seo-crawler/issues)
  or a pull request. See [CONTRIBUTING.md](CONTRIBUTING.md) and [CONTRIBUTING.fa.md](CONTRIBUTING.fa.md).
- **Feedback endpoint:** disabled by default. Set `SCRAWLY_FEEDBACK_URL` to point the
  in-app feedback button at your own endpoint.

## License and credits

Scrawly Personal is released under the [MIT License](LICENSE). Copyright (c) 2026
Amir Reza Farhadi and Ilias Sami. Original Scrawly by
[Ilias Sami](https://github.com/IliasSami). If you use Scrawly Personal in research or
writing, see [CITATION.cff](CITATION.cff).
