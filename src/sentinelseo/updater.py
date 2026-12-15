"""Release-based update check for Scrawly Personal.

A packaged desktop app has no Git checkout, so updates come from GitHub
Releases of this fork. Auto-update is off by default: set
SCRAWLY_AUTO_UPDATE=1 to check for a newer release on launch. Nothing is
ever downloaded without the user confirming it. ``self_update()`` only
checks and records that a newer release exists; ``download_release_asset()``
runs from an explicit action.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

import structlog

log = structlog.get_logger(__name__)

# repo root: …/scrawly-seo-crawler (this file is …/src/sentinelseo/updater.py)
ROOT = Path(__file__).resolve().parents[2]

# Fork that publishes the releases this install updates from. Override with
# SCRAWLY_UPDATE_REPO if you publish your own builds.
DEFAULT_UPDATE_REPO = "AmirRezaFarhadi/scrawly-seo-crawler"

_STATE_FILE = "update_available.json"
_ASSET_SUFFIXES = (".exe", ".msi", ".dmg", ".zip", ".tar.gz", ".appimage")


def update_repo() -> str:
    """`owner/repo` whose GitHub Releases are checked for updates."""
    return os.getenv("SCRAWLY_UPDATE_REPO", "").strip() or DEFAULT_UPDATE_REPO


def auto_update_enabled() -> bool:
    """Off by default. SCRAWLY_AUTO_UPDATE=1 turns the launch-time check on."""
    return os.getenv("SCRAWLY_AUTO_UPDATE", "0").strip().lower() in (
        "1", "true", "on", "yes",
    )


def current_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("sentinelseo")
    except PackageNotFoundError:
        return "0.0.0"


def parse_version(tag: str) -> tuple[int, ...]:
    """Numeric parts of a version tag: ``v1.2.3`` -> ``(1, 2, 3)``."""
    nums = re.findall(r"\d+", (tag or "").lstrip("vV"))
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer(remote: str, current: str) -> bool:
    return parse_version(remote) > parse_version(current)


def _get_json(url: str, timeout: float = 15.0) -> dict[str, Any] | None:
    from sentinelseo.server.security import validate_target

    validate_target(url)  # WS10: refuse metadata/private targets in server mode
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "scrawly-personal-updater",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            data = json.load(resp)
    except Exception as exc:  # noqa: BLE001 - offline or rate limited: no update check
        log.info("updater.check_failed", error=type(exc).__name__)
        return None
    return data if isinstance(data, dict) else None


def check_for_update(current: str | None = None) -> dict[str, Any] | None:
    """Ask GitHub for the latest release of the update repo. Returns release
    info when it is newer than the installed version, otherwise None. Never
    downloads anything."""
    cur = current or current_version()
    from sentinelseo.net import offline_mode

    if offline_mode():
        return None
    data = _get_json(
        f"https://api.github.com/repos/{update_repo()}/releases/latest"
    )
    if not data:
        return None
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    if not tag or not is_newer(tag, cur):
        return None
    assets: list[dict[str, Any]] = []
    for a in data.get("assets") or []:
        if not isinstance(a, dict) or not a.get("browser_download_url"):
            continue
        assets.append({
            "name": str(a.get("name") or ""),
            "url": str(a.get("browser_download_url")),
            "size": int(a.get("size") or 0),
            "digest": str(a.get("digest") or ""),
        })
    return {
        "version": tag,
        "current": cur,
        "name": str(data.get("name") or tag),
        "notes": str(data.get("body") or "")[:8000],
        "url": str(data.get("html_url") or ""),
        "published_at": str(data.get("published_at") or ""),
        "assets": assets,
    }


def _state_path() -> Path:
    data_dir = os.getenv("SCRAWLY_DATA_DIR", "").strip()
    base = Path(data_dir) if data_dir else ROOT
    return base / _STATE_FILE


def remember_available(info: dict[str, Any]) -> None:
    """Record the pending update so the interface can ask the user about it."""
    try:
        path = _state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        log.info("updater.state_write_failed", error=str(exc))


def available_update() -> dict[str, Any] | None:
    """The last update recorded by a launch-time check, if any."""
    try:
        data = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def self_update() -> None:
    """Launch-time hook. Only checks for a newer release and records it so the
    interface can ask the user before downloading anything. Off unless
    SCRAWLY_AUTO_UPDATE=1."""
    if not auto_update_enabled():
        return
    info = check_for_update()
    if info:
        log.info(
            "updater.available",
            version=info.get("version"),
            current=info.get("current", current_version()),
            message="A newer release is available. Review and download it from Settings.",
        )
        remember_available(info)


def download_release_asset(
    info: dict[str, Any], dest_dir: Path, asset_name: str | None = None
) -> Path:
    """Download one release asset into ``dest_dir`` and verify its sha256 digest
    when GitHub provides one. Call only after the user confirms the download."""
    assets = info.get("assets") or []
    if not assets:
        raise ValueError("This release has no downloadable assets.")
    asset: dict[str, Any] | None = None
    if asset_name:
        asset = next((a for a in assets if a.get("name") == asset_name), None)
    if asset is None:
        asset = next(
            (a for a in assets
             if str(a.get("name", "")).lower().endswith(_ASSET_SUFFIXES)),
            assets[0],
        )
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = Path(str(asset.get("name") or "scrawly-update.bin")).name
    target = dest_dir / name
    req = urllib.request.Request(
        str(asset["url"]), headers={"User-Agent": "scrawly-personal-updater"}
    )
    digest = str(asset.get("digest") or "")
    hasher = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=120) as resp, open(target, "wb") as out:  # noqa: S310
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            hasher.update(chunk)
            out.write(chunk)
    if digest.startswith("sha256:"):
        expected = digest.split(":", 1)[1].strip().lower()
        if expected and hasher.hexdigest().lower() != expected:
            target.unlink(missing_ok=True)
            raise ValueError("Downloaded file failed its sha256 check.")
    log.info("updater.downloaded", file=str(target), bytes=target.stat().st_size)
    return target
