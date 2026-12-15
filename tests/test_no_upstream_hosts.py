"""The fork must not call or link to the upstream author's hosts.

Scans Python and UI sources (not built dist, not node_modules) for upstream
hostnames and repo slugs. Fails if any reappear after a merge from upstream.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRS = (ROOT / "src", ROOT / "ui")
SKIP_PARTS = {"node_modules", "dist", "__pycache__", ".venv"}
TEXT_SUFFIXES = {".py", ".js", ".mjs", ".css", ".html", ".json", ".svg", ".md", ".txt"}
UPSTREAM_MARKERS = (
    "iliassami.com",
    "iliassami.github.io",
    "scrawly-control-plane",
    "onrender.com",
    "iliassami-seo-cloudstack",
    "iliassami/",
    "iliassami\"",
    "iliassami'",
    "iliassami)",
)


def _iter_sources() -> list[Path]:
    out: list[Path] = []
    for base in SCAN_DIRS:
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            out.append(path)
    return out


def test_no_upstream_hosts_in_src_or_ui() -> None:
    offenders: list[str] = []
    for path in _iter_sources():
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
        for marker in UPSTREAM_MARKERS:
            if marker in text:
                offenders.append(f"{path.relative_to(ROOT)} contains {marker!r}")
    assert not offenders, (
        "Upstream author references found in src/ or ui/:\n" + "\n".join(offenders)
    )


def test_feedback_is_off_by_default() -> None:
    from sentinelseo import edition

    assert edition.DEFAULT_FEEDBACK_URL == ""


def test_auto_update_is_off_by_default(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from sentinelseo import updater

    monkeypatch.delenv("SCRAWLY_AUTO_UPDATE", raising=False)
    assert updater.auto_update_enabled() is False
    assert updater.update_repo() == "AmirRezaFarhadi/scrawly-seo-crawler"


def test_license_keeps_both_copyright_lines() -> None:
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Copyright (c) 2026 Ilias Sami" in text
    assert "Copyright (c) 2026 Amir Reza Farhadi" in text
