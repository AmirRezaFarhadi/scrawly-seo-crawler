"""Launch the crawler's Chromium, downloading it first if it's missing.

Playwright's Python package and its browser build are versioned together. An
update (or a rebuilt environment) can bring a newer package whose matching
browser hasn't been downloaded yet, and then every launch fails with
"Executable doesn't exist": no PDF reports, no screenshots, no JavaScript
rendering. Instead of failing, fetch the matching browser once and retry.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import structlog
from playwright.async_api import Browser, Playwright
from playwright.async_api import Error as PlaywrightError

log = structlog.get_logger(__name__)

_install_lock = threading.Lock()
_MISSING_MARKERS = ("Executable doesn't exist", "playwright install")


def is_missing_browser(exc: BaseException) -> bool:
    """True when a launch failed because the browser build isn't downloaded."""
    msg = str(exc)
    return any(marker in msg for marker in _MISSING_MARKERS)


def configure_browser_paths(data_dir: Path) -> str:
    """Choose where Playwright keeps Chromium (WS11 Windows packaging).

    Frozen builds with a bundled browser use it; other frozen builds download
    on first run into the app data folder; source installs keep Playwright's
    default. Returns 'bundled' | 'download' | the existing env value.
    """
    current = (os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or "").strip()
    if current:
        return current
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        candidates = [Path(bundled) / "ms-playwright", Path(bundled) / "_internal" / "ms-playwright"]
        for folder in candidates:
            if folder.is_dir():
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(folder)
                return "bundled"
    if getattr(sys, "frozen", False):
        target = data_dir / "ms-playwright"
        target.mkdir(parents=True, exist_ok=True)
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(target)
        return "download"
    return "default"


def _playwright_cli(args: list[str], timeout_s: float) -> subprocess.CompletedProcess[str]:
    """Run `playwright <args>` from source or from a frozen one-folder build."""
    if getattr(sys, "frozen", False):
        from playwright.__main__ import main as playwright_main

        original = list(sys.argv)
        sys.argv = ["playwright", *args]
        try:
            result = playwright_main()
            return subprocess.CompletedProcess(args, int(result or 0), "", "")
        finally:
            sys.argv = original
    return subprocess.run(
        [sys.executable, "-m", "playwright", *args],
        capture_output=True, text=True, timeout=timeout_s, check=False,
    )


def install_chromium_sync(timeout_s: float = 900.0) -> bool:
    """Download the Chromium build matching the installed Playwright. Idempotent and
    quick when it's already present. Serialized so concurrent callers don't race."""
    with _install_lock:
        try:
            result = _playwright_cli(["install", "chromium"], timeout_s)
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("browser.install_failed", error=str(exc))
            return False
        if result.returncode != 0:
            log.warning("browser.install_failed", output=(result.stdout + result.stderr)[-500:])
            return False
        return True


async def install_chromium(timeout_s: float = 900.0) -> bool:
    return await asyncio.to_thread(install_chromium_sync, timeout_s)


async def launch_chromium(pw: Playwright, **kwargs: Any) -> Browser:
    """``pw.chromium.launch(**kwargs)``, but a missing browser build is downloaded
    and the launch retried once instead of failing."""
    try:
        return await pw.chromium.launch(**kwargs)
    except PlaywrightError as exc:
        if not is_missing_browser(exc):
            raise
        log.info("browser.missing_installing")
        if not await install_chromium():
            raise
    return await pw.chromium.launch(**kwargs)
