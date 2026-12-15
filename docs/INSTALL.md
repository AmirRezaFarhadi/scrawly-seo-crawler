# Install Scrawly Personal

Scrawly Personal runs locally: the Python engine, the interface and your audit data
stay on your computer. No account or sign-up is required. Pre-built installer
downloads are temporarily unavailable while GitHub Actions access is under review.

There is currently no official Windows installer, portable archive or Android APK
published for this fork. The download section in the README is preserved in a hidden
comment so it can be restored after a verified Release is available.

## Install from source

Use Python 3.11+ and Node 20+.

```bash
git clone https://github.com/AmirRezaFarhadi/scrawly-seo-crawler.git
cd scrawly-seo-crawler
python -m venv .venv
.venv/bin/pip install -e "[dev,desktop]"
npm --prefix ui ci && npm --prefix ui run build
scrawly
```

On Windows PowerShell, activate the environment and use the Windows paths:

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev,desktop]"
npm --prefix ui ci
npm --prefix ui run build
scrawly
```

The one-line installer scripts remain in the repository for later use, but they are
not presented as a published binary download while Actions access is restricted.

## Future Release packages

This section documents the filenames that will be used after a verified Release is
published. It is not a download link today.

- Windows installer: `Scrawly-Personal-Setup-1.1.0.exe`
- Windows portable archive: `Scrawly-Personal-1.1.0-windows-portable.zip`
- Android client: `Scrawly-Personal-1.1.0.apk`
- Checksums: `SHA256SUMS.txt`

The Android app is only a client. The Python engine cannot run on a phone, so it must
connect to a Scrawly server running in server mode. Verify the SHA256 checksum before
running any future package.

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
