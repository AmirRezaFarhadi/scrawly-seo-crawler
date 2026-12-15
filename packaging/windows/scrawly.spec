# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-folder spec for Scrawly Personal (WS11).

Build flags (environment):
  SCRAWLY_BUNDLE_CHROMIUM=1   bundle the Playwright Chromium build (larger,
                              works fully offline on first launch)
  SCRAWLY_BUNDLE_CHROMIUM=0   default: download Chromium on first run into the
                              per-user app data folder

PyInstaller injects SPECPATH, Analysis, PYZ, EXE and COLLECT at build time.
"""
import os
from pathlib import Path

ROOT = Path(SPECPATH)
BUNDLE_CHROMIUM = os.environ.get("SCRAWLY_BUNDLE_CHROMIUM", "0").strip().lower() not in (
    "", "0", "false", "no", "off",
)

datas = [
    (str(ROOT / "ui" / "dist"), "ui/dist"),
    (str(ROOT / "src" / "sentinelseo" / "report" / "templates"), "sentinelseo/report/templates"),
    (str(ROOT / "src" / "sentinelseo" / "crawl" / "vendor"), "sentinelseo/crawl/vendor"),
    (str(ROOT / "config"), "config"),
]
if BUNDLE_CHROMIUM:
    browsers_root = Path(
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
        or os.environ.get("LOCALAPPDATA", str(Path.home() / ".cache")) + "/ms-playwright"
    )
    if not browsers_root.is_dir():
        raise SystemExit(
            f"SCRAWLY_BUNDLE_CHROMIUM=1 but no browser folder at {browsers_root}. "
            "Run `python -m playwright install chromium` first."
        )
    for browser_dir in sorted(browsers_root.glob("chromium-*")):
        if browser_dir.is_dir():
            datas.append((str(browser_dir), "ms-playwright/" + browser_dir.name))
    for browser_dir in sorted(browsers_root.glob("chromium_headless_shell-*")):
        if browser_dir.is_dir():
            datas.append((str(browser_dir), "ms-playwright/" + browser_dir.name))

hiddenimports = [
    "uvicorn", "uvicorn.logging", "uvicorn.loops.auto", "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on",
    "webview", "webview.platforms.winforms",
    "playwright", "playwright.async_api", "playwright.__main__",
    "sqlalchemy.dialects.sqlite", "selectolax.lexbor", "lxml",
    "sentinelseo.web.api", "sentinelseo.desktop", "sentinelseo.cli",
    "sentinelseo.mcp.server", "sentinelseo.ai.router",
]

block_cipher = None
a = Analysis(
    [str(ROOT / "src" / "sentinelseo" / "desktop.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PyQt5", "PySide2", "matplotlib"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Scrawly",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "assets" / "icons" / "scrawly.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Scrawly",
)
