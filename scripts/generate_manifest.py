"""Regenerate docs/CHECK_MANIFEST.yaml from the live check registries.

Every per-page check registered with `@register` and every site-level check
registered with `@register_site_level` is written to the manifest, sorted by
check_id. Existing manifest text is kept when a registry spec leaves a field
empty, so hand-written descriptions are not lost.

Usage:  python scripts/generate_manifest.py [--check]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "CHECK_MANIFEST.yaml"

FIELDS = (
    "check_id", "domain", "title", "description", "why_it_matters",
    "default_severity", "fix_tier", "data_source", "fix_template",
)


def collect() -> list[dict[str, Any]]:
    sys.path.insert(0, str(ROOT / "src"))
    from sentinelseo.checks import load_all_checks
    from sentinelseo.checks.registry import get_all_checks
    from sentinelseo.checks.site_level.registry import get_site_level_checks

    load_all_checks()
    specs: dict[str, Any] = {}
    for check_id, (spec, _fn) in get_all_checks().items():
        specs[check_id] = spec
    for check_id, (spec, _fn) in get_site_level_checks().items():
        specs.setdefault(check_id, spec)
    return [{"check_id": cid, **{f: getattr(spec, f, None) for f in FIELDS[1:]}}
            for cid, spec in sorted(specs.items())]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the manifest is out of date")
    args = parser.parse_args()

    existing: dict[str, dict[str, Any]] = {}
    if MANIFEST.exists():
        data = yaml.safe_load(MANIFEST.read_text(encoding="utf-8")) or {}
        for entry in data.get("checks") or []:
            if isinstance(entry, dict) and entry.get("check_id"):
                existing[entry["check_id"]] = entry

    entries: list[dict[str, Any]] = []
    for item in collect():
        old = existing.get(item["check_id"], {})
        merged: dict[str, Any] = {}
        for field in FIELDS:
            value = item.get(field)
            if (value is None or value == "") and old.get(field) not in (None, ""):
                value = old[field]
            merged[field] = value
        entries.append(merged)

    document = {"total": len(entries), "checks": entries}
    rendered = yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=100)
    if args.check:
        current = MANIFEST.read_text(encoding="utf-8") if MANIFEST.exists() else ""
        if current != rendered:
            print("docs/CHECK_MANIFEST.yaml is out of date; run scripts/generate_manifest.py")
            return 1
        print(f"manifest up to date ({len(entries)} checks)")
        return 0

    MANIFEST.write_text(rendered, encoding="utf-8")
    print(f"wrote {MANIFEST.relative_to(ROOT)} ({len(entries)} checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
