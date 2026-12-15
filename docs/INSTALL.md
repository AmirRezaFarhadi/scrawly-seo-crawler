# Install and first audit

Scrawly Personal runs locally: the Python engine, the interface and your audit data
stay on your computer. No account or sign-up is required.

## Install

One-line installers:

```bash
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/AmirRezaFarhadi/scrawly-seo-crawler/main/install.sh | bash
```

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/AmirRezaFarhadi/scrawly-seo-crawler/main/install.ps1 | iex
```

Or build from source (Python 3.11+, Node 20+):

```bash
git clone https://github.com/AmirRezaFarhadi/scrawly-seo-crawler.git
cd scrawly-seo-crawler
python -m venv .venv
.venv/bin/pip install -e ".[dev,desktop]"
npm --prefix ui ci && npm --prefix ui run build
scrawly
```

Windows uses `.venv\Scripts\pip.exe` and `.venv\Scripts\scrawly.exe`.

## First audit

1. Launch `scrawly`. The app opens its local engine and a native window.
2. Add a site: enter the address and choose a connection method. URL-only is enough
   for a read-only audit.
3. Start the audit. The console shows crawl progress; when it finishes the dashboard
   shows the health score and the top issues.
4. Open an issue to see why it matters and what to do. Reports export as HTML or PDF.

A sitemap-only audit is available through the CLI (`scrawly-cli crawl` with a profile)
and through the MCP tool `start_crawl` with `profile="sitemap"` where configured.

## Command line and CI

See [CLI.md](CLI.md) for `crawl`, `audit-dir`, `audit-wp`, `report`, `diff` and
`serve`, baseline files, SARIF/JUnit output and the GitHub Action.

## Other setups

- [MCP.md](MCP.md) — Claude Desktop, Claude Code, Cursor and streamable HTTP
- [SERVER.md](SERVER.md) — remote server mode, tokens and SSRF protection
- [I18N.md](I18N.md) — Persian/RTL, offline mode and proxy
- [WINDOWS_BUILD.md](WINDOWS_BUILD.md) and [ANDROID.md](ANDROID.md) — packages
