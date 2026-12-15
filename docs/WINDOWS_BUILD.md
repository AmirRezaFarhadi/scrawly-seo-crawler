# Windows build (WS11)

The Windows deliverable is a one-folder PyInstaller app plus an Inno Setup installer.
No Python is required on the target machine.

## Build locally

```powershell
python -m venv .venv
.venv\Scripts\pip install -e ".[desktop,packaging-windows]"
npm --prefix ui ci
python scripts/build_windows.py                    # download Chromium on first run
python scripts/build_windows.py --bundle-chromium  # include Chromium (larger, offline)
```

`iscc` must be on `PATH` to produce `dist\installer\Scrawly-Setup-<version>.exe`.
The build script compiles the UI, runs PyInstaller, smoke-tests the built app with
`Scrawly.exe --smoke`, then runs Inno Setup. Use `--skip-installer` for a folder-only
build and `--dry-run` to print the plan.

## Two browser modes

| Flag | Behaviour |
|---|---|
| default | The app sets `PLAYWRIGHT_BROWSERS_PATH` to `<app data>\ms-playwright` and downloads the matching Chromium on first run (needs network once) |
| `--bundle-chromium` | The exact Playwright Chromium build is copied into the app folder and used offline; installer is larger |

Run `python -m playwright install chromium` before a bundled build. The packaged app
also accepts `Scrawly.exe --install-browser` to fetch the browser explicitly and
`Scrawly.exe --smoke` for the headless self-check (engine API, UI, PDF).

## WebView2

pywebview on Windows needs the Edge WebView2 Evergreen Runtime. The launcher checks
the documented registry keys; if absent it prints the download link and opens
`https://go.microsoft.com/fwlink/p/?LinkId=2124703`. If
`WebView2RuntimeInstaller.exe` is placed beside the app, Inno Setup installs it
silently during setup. Set `SCRAWLY_SKIP_WEBVIEW2_CHECK=1` to suppress the runtime
check in automated environments.

## CI and releases

`.github/workflows/windows.yml` runs on `windows-latest` for every push and for `v*`
tags: installs dependencies, builds the app and installer, smoke-tests the built
executable, optionally signs with secrets, uploads artifacts, and publishes tagged
installers to GitHub Releases. The release-based updater from WS0 reads those
releases; auto-update stays off by default.

Code signing is optional and uses repository secrets `SCRAWLY_SIGN_CERT_B64`
(base64 PFX) and `SCRAWLY_SIGN_PASSWORD`. Never commit a signing certificate.

## Honest limitations

The CI job verifies that Inno Setup compiles the installer and that the built
executable starts its engine, serves the UI and renders a PDF. A full "clean
machine" install/launch/audit/uninstall cycle needs a Windows test VM and is not
performed by this repository's hosted runners. The Linux and macOS install scripts
remain the supported source-install paths.
