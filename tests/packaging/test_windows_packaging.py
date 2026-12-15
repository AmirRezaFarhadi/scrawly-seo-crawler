"""WS11: Windows packaging configuration, first-run browser paths and WebView2."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_pyinstaller_spec_has_both_browser_modes() -> None:
    spec = _read("packaging/windows/scrawly.spec")
    assert "SCRAWLY_BUNDLE_CHROMIUM" in spec
    assert "ms-playwright" in spec
    assert "ui/dist" in spec
    assert "hiddenimports" in spec
    assert "console=False" in spec
    assert 'name="Scrawly"' in spec


def test_inno_setup_installs_and_uninstalls_cleanly() -> None:
    iss = _read("packaging/windows/Scrawly.iss")
    assert "[Setup]" in iss and "UninstallDisplayIcon" in iss
    assert "Scrawly.exe" in iss
    assert "NeedsWebView2" in iss
    assert "F3017226-FE2A-4295-8BDF-00C3A9A7E4C5" in iss
    assert "{autoprograms}" in iss
    assert "recursesubdirs" in iss


def test_windows_workflow_builds_smokes_and_uploads() -> None:
    workflow = yaml.safe_load(_read(".github/workflows/windows.yml"))
    assert "windows-latest" in str(workflow["jobs"]["build"]["runs-on"])
    steps = workflow["jobs"]["build"]["steps"]
    commands = " ".join(str(s.get("run", "")) for s in steps)
    assert "scripts/build_windows.py" in commands
    assert "--smoke" in commands
    assert "packaging-windows" in commands
    assert any("upload-artifact" in str(s.get("uses", "")) for s in steps)
    assert any("signtool" in str(s.get("run", "")) for s in steps)
    on = workflow[True] if True in workflow else workflow.get("on")
    # windows.yml builds on every push to main; the tag trigger and the
    # Release itself belong to release.yml.
    assert "main" in on["push"]["branches"]


def test_release_workflow_publishes_installer_portable_and_apk() -> None:
    """The GitHub Release is published by release.yml, not by windows.yml.

    windows.yml only builds and uploads artifacts; release.yml waits for the
    Windows and Android jobs, renames the files, writes SHA256SUMS.txt and
    creates the Release.
    """
    workflow = yaml.safe_load(_read(".github/workflows/release.yml"))
    on = workflow[True] if True in workflow else workflow.get("on")
    assert "v*" in on["push"]["tags"]

    jobs = workflow["jobs"]
    assert {"windows", "android", "publish"} <= set(jobs)

    publish_steps = jobs["publish"]["steps"]
    assert any("download-artifact" in str(s.get("uses", "")) for s in publish_steps)
    assert any("action-gh-release" in str(s.get("uses", "")) for s in publish_steps)

    rename = " ".join(str(s.get("run", "")) for s in publish_steps)
    assert "Scrawly-Personal-Setup-" in rename
    assert "Scrawly-Personal-" in rename and "-windows-portable.zip" in rename
    assert "Scrawly-Personal-" in rename and ".apk" in rename
    assert "SHA256SUMS.txt" in rename
    assert "sha256sum" in rename

    # The publish job must depend on both build jobs.
    needs = jobs["publish"]["needs"]
    assert "windows" in needs and "android" in needs

    # The release job needs write access to create the Release.
    assert workflow["permissions"]["contents"] == "write"


def test_build_command_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts import build_windows

    cmds = build_windows._commands(ROOT, bundle_chromium=False, with_installer=False)
    assert any("PyInstaller" in " ".join(c) for c in cmds)
    assert any("--smoke" in c for c in cmds)
    assert not any("iscc" in c for c in cmds)
    cmds2 = build_windows._commands(ROOT, bundle_chromium=True, with_installer=True)
    assert any("iscc" in c for c in cmds2)
    args = build_windows.parse_args(["--bundle-chromium", "--dry-run"])
    assert args.bundle_chromium and args.dry_run


def test_webview2_detection_uses_registry_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    from sentinelseo import desktop

    monkeypatch.setattr(sys, "platform", "win32")
    seen: list[tuple[int, str]] = []

    def _found(root: int, path: str) -> str | None:
        seen.append((root, path))
        return "110.0.1" if "EdgeUpdate" in path else None

    assert desktop.webview2_installed(probe=_found) is True
    assert seen and all("EdgeUpdate" in p for _, p in seen)
    assert desktop.webview2_installed(probe=lambda *_: None) is False
    monkeypatch.setattr(sys, "platform", "linux")
    assert desktop.webview2_installed(probe=lambda *_: None) is True


def test_frozen_browser_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from sentinelseo.crawl import browser

    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    assert browser.configure_browser_paths(tmp_path) == "default"

    data = tmp_path / "data"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert browser.configure_browser_paths(data) == "download"
    assert (data / "ms-playwright").is_dir()
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)

    bundled = tmp_path / "bundle"
    (bundled / "ms-playwright").mkdir(parents=True)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundled), raising=False)
    assert browser.configure_browser_paths(data) == "bundled"
    assert str(bundled / "ms-playwright") == os.environ["PLAYWRIGHT_BROWSERS_PATH"]


def test_browser_cli_in_frozen_build_uses_inprocess_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    from sentinelseo.crawl import browser

    class _FakeMain:
        def __init__(self, calls: list[list[str]]) -> None:
            self.calls = calls

        def __call__(self) -> int:
            self.calls.append(list(sys.argv))
            return 0

    import playwright.__main__ as pw_main

    calls: list[list[str]] = []
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(pw_main, "main", _FakeMain(calls))
    before = list(sys.argv)
    result = browser._playwright_cli(["install", "chromium"], 10.0)
    assert result.returncode == 0
    assert calls == [["playwright", "install", "chromium"]]
    assert sys.argv == before
