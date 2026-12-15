"""Guard tests for WS1: no placeholder TRIGGER_ strings anywhere under src,
and the check manifest stays in sync with the live check registries."""
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
MANIFEST = ROOT / "docs" / "CHECK_MANIFEST.yaml"


def _source_files() -> list[Path]:
    return [
        p for p in SRC.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
        and p.suffix in {".py", ".html", ".json", ".txt", ".js", ".css", ".md"}
    ]


def test_no_trigger_strings_under_src() -> None:
    offenders = [
        str(p.relative_to(ROOT))
        for p in _source_files()
        if "TRIGGER_" in p.read_text(encoding="utf-8", errors="ignore")
    ]
    assert offenders == [], f"placeholder TRIGGER_ strings remain in: {offenders}"


def test_manifest_matches_registries() -> None:
    from sentinelseo.checks import load_all_checks
    from sentinelseo.checks.registry import get_all_checks
    from sentinelseo.checks.site_level.registry import get_site_level_checks

    load_all_checks()
    live = set(get_all_checks()) | set(get_site_level_checks())
    data: dict[str, Any] = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    entries = data["checks"]
    manifest_ids = [e["check_id"] for e in entries]
    assert len(manifest_ids) == len(set(manifest_ids)), "duplicate check IDs in manifest"
    assert set(manifest_ids) == live, (
        f"manifest/registry mismatch: missing={sorted(live - set(manifest_ids))} "
        f"extra={sorted(set(manifest_ids) - live)}"
    )
    assert data["total"] == len(entries)
    deferred = [e["check_id"] for e in entries if e.get("status") == "deferred"]
    assert deferred == [], f"deferred checks remain: {deferred}"


def test_manifest_total_matches_readme_claim() -> None:
    data: dict[str, Any] = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    total = data["total"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"**{total} checks**" in readme
