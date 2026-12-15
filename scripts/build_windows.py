#!/usr/bin/env python3
"""Build the Windows one-folder app and installer (WS11).

    python scripts/build_windows.py                    # download browser on first run
    python scripts/build_windows.py --bundle-chromium  # include Chromium in the app

Requires Windows, PyInstaller, Node (for the UI build) and optionally Inno Setup
(`iscc` on PATH) for the installer. The built app is smoke-tested with `--smoke`
before the installer is produced.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.1.0"


def repo_root() -> Path:
    return ROOT


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle-chromium", action="store_true",
                        help="Include the Playwright Chromium build in the app folder")
    parser.add_argument("--skip-installer", action="store_true",
                        help="Skip Inno Setup even when iscc is available")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the planned commands without executing them")
    return parser.parse_args(argv)


def webview2_installed() -> bool:
    """True when the Edge WebView2 Evergreen Runtime registry key has a version."""
    if sys.platform != "win32":
        return True
    try:
        import winreg
    except ImportError:
        return True
    keys = [
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
        (winreg.HKEY_CURRENT_USER,
         r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
    ]
    for root, path in keys:
        try:
            with winreg.OpenKey(root, path) as key:
                value, _ = winreg.QueryValueEx(key, "pv")
                if str(value or ""):
                    return True
        except OSError:
            continue
    return False


def _commands(root: Path, bundle_chromium: bool, with_installer: bool) -> list[list[str]]:
    commands: list[list[str]] = [
        ["npm", "--prefix", str(root / "ui"), "run", "build"],
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         str(root / "packaging" / "windows" / "scrawly.spec")],
        [str(root / "dist" / "Scrawly" / "Scrawly.exe"), "--smoke"],
    ]
    if with_installer:
        commands.append(["iscc", str(root / "packaging" / "windows" / "Scrawly.iss")])
    return commands


def _portable_zip(app: Path, version: str) -> Path:
    """Zip the one-folder app as Scrawly-Personal-<version>-windows-portable.zip."""
    import zipfile

    out = app.parent / f"Scrawly-Personal-{version}-windows-portable.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in app.rglob("*"):
            if item.is_file():
                zf.write(item, item.relative_to(app.parent))
    return out


def _run(command: list[str], env: dict[str, str]) -> None:
    print("[build-windows] " + " ".join(command), flush=True)
    subprocess.run(command, cwd=str(ROOT), env=env, check=True)


def build(args: argparse.Namespace) -> dict[str, Any]:
    if sys.platform != "win32":
        raise SystemExit("Windows packaging must run on windows-latest (or a Windows host).")
    if not webview2_installed():
        print("[build-windows] WebView2 runtime not detected; the app and installer "
              "will offer the Evergreen Runtime installer on first launch.")
    env = dict(os.environ)
    env["SCRAWLY_BUNDLE_CHROMIUM"] = "1" if args.bundle_chromium else "0"
    env["SCRAWLY_AUTO_UPDATE"] = "0"
    if args.bundle_chromium:
        _run([sys.executable, "-m", "playwright", "install", "chromium"], env)

    with_installer = not args.skip_installer and shutil.which("iscc") is not None
    for command in _commands(ROOT, args.bundle_chromium, with_installer):
        if args.dry_run:
            print("[dry-run] " + " ".join(command))
        else:
            _run(command, env)
    app = ROOT / "dist" / "Scrawly"
    out: dict[str, Any] = {
        "app_folder": str(app),
        "exe": str(app / "Scrawly.exe"),
        "browser_mode": "bundled" if args.bundle_chromium else "download-on-first-run",
    }
    if with_installer:
        out["installer"] = str(ROOT / "dist" / "installer" / f"Scrawly-Setup-{VERSION}.exe")
    if args.dry_run:
        out["dry_run"] = True
    return out


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = build(args)
    import json

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
