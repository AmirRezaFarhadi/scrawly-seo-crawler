"""Release-based updater: check GitHub Releases, never auto-download.

The fork updates from its own GitHub Releases. Auto-update is off by default,
a check only records that a newer release exists, and the download runs only
after the user confirms and verifies the asset's sha256 digest when provided.
"""
import hashlib
import io
import json
import urllib.request
from pathlib import Path
from typing import Any, Callable

import pytest

import sentinelseo.updater as upd


def _fake_urlopen(payload: Any, raw: bytes | None = None) -> Callable[..., Any]:
    data = raw if raw is not None else json.dumps(payload).encode()

    class _Resp(io.BytesIO):
        def __enter__(self) -> "_Resp":
            return self

        def __exit__(self, *a: Any) -> None:
            return None

    def _open(req: Any, timeout: Any = None) -> "_Resp":
        return _Resp(data)

    return _open


def test_update_repo_defaults_to_the_fork(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAWLY_UPDATE_REPO", raising=False)
    assert upd.update_repo() == "AmirRezaFarhadi/scrawly-seo-crawler"


def test_update_repo_can_be_overridden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCRAWLY_UPDATE_REPO", "someone/else")
    assert upd.update_repo() == "someone/else"


def test_auto_update_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAWLY_AUTO_UPDATE", raising=False)
    assert upd.auto_update_enabled() is False
    monkeypatch.setenv("SCRAWLY_AUTO_UPDATE", "1")
    assert upd.auto_update_enabled() is True


def test_version_comparison() -> None:
    assert upd.parse_version("v1.2.3") == (1, 2, 3)
    assert upd.is_newer("v1.2.4", "1.2.3")
    assert not upd.is_newer("v1.2.3", "1.2.3")
    assert not upd.is_newer("v1.2.2", "1.2.3")


def test_check_returns_none_when_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*a: Any, **k: Any) -> None:
        raise OSError("network down")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    assert upd.check_for_update("1.0.0") is None


def test_check_ignores_same_or_older_release(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen({"tag_name": "v1.0.0"}))
    assert upd.check_for_update("1.0.0") is None
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen({"tag_name": "v0.9.0"}))
    assert upd.check_for_update("1.0.0") is None


def test_check_returns_newer_release_with_assets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen({
        "tag_name": "v1.1.0",
        "name": "Scrawly Personal 1.1.0",
        "body": "Fixes",
        "html_url": "https://github.com/AmirRezaFarhadi/scrawly-seo-crawler/releases/tag/v1.1.0",
        "published_at": "2026-12-15T00:00:00Z",
        "assets": [
            {"name": "ScrawlySetup.exe", "browser_download_url": "https://example.test/a.exe",
             "size": 123, "digest": "sha256:abc"},
            {"name": "no-url"},
        ],
    }))
    info = upd.check_for_update("1.0.0")
    assert info is not None
    assert info["version"] == "v1.1.0"
    assert info["current"] == "1.0.0"
    assert len(info["assets"]) == 1
    assert info["assets"][0]["name"] == "ScrawlySetup.exe"


def test_self_update_does_nothing_when_disabled(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("SCRAWLY_AUTO_UPDATE", raising=False)
    monkeypatch.setenv("SCRAWLY_DATA_DIR", str(tmp_path))
    called: list[int] = []

    def _check() -> dict[str, Any]:
        called.append(1)
        return {"version": "v2"}

    monkeypatch.setattr(upd, "check_for_update", _check)
    upd.self_update()
    assert called == []
    assert upd.available_update() is None


def test_self_update_records_available_release_without_downloading(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SCRAWLY_AUTO_UPDATE", "1")
    monkeypatch.setenv("SCRAWLY_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(upd, "check_for_update", lambda: {"version": "v2.0.0", "assets": []})

    def _no_download(*a: Any, **k: Any) -> None:
        raise AssertionError("self_update must never download")

    monkeypatch.setattr(urllib.request, "urlopen", _no_download)
    upd.self_update()
    pending = upd.available_update()
    assert pending is not None and pending["version"] == "v2.0.0"


def test_download_verifies_digest(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    body = b"update-binary"
    digest = hashlib.sha256(body).hexdigest()
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen({}, raw=body))
    info = {"assets": [{"name": "ScrawlySetup.exe", "url": "https://example.test/a.exe",
                        "size": len(body), "digest": f"sha256:{digest}"}]}
    path = upd.download_release_asset(info, tmp_path)
    assert path.read_bytes() == body


def test_download_rejects_bad_digest(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen({}, raw=b"tampered"))
    info = {"assets": [{"name": "ScrawlySetup.exe", "url": "https://example.test/a.exe",
                        "size": 8, "digest": "sha256:" + "0" * 64}]}
    with pytest.raises(ValueError):
        upd.download_release_asset(info, tmp_path)
    assert not (tmp_path / "ScrawlySetup.exe").exists()


def test_download_requires_assets(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        upd.download_release_asset({"assets": []}, tmp_path)
