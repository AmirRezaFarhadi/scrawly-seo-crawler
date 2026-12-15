"""CI-facing result model: baselines, regression detection and exit codes."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FAILABLE = ("Critical", "High")
_RANK = {"Critical": 5, "High": 4, "Medium": 3, "Low": 2, "Info": 1}


def signature(finding: dict[str, Any]) -> str:
    """Stable identity of a finding across crawls: check + affected page.

    Site-wide findings have no page and therefore identify by check id only.
    """
    check = str(finding.get("check_id") or "")
    urls = finding.get("affected_urls")
    if urls is None and "url" in finding:
        # Baseline files store a single `url` key instead of an `affected_urls` list.
        urls = [finding["url"]] if finding.get("url") else []
    page = str(list(urls)[0]) if urls else ""
    return f"{check}|{page}"


def normalize_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Ensure a result payload has the fields renderers and exit logic need."""
    findings = list(data.get("findings") or [])
    for f in findings:
        f.setdefault("severity", "Info")
        f.setdefault("tier", "FLAG")
        f.setdefault("affected_urls", [])
        f.setdefault("title", f.get("check_id", ""))
        f.setdefault("why_it_matters", "")
        f.setdefault("recommended_fix", "")
    findings.sort(
        key=lambda f: (-_RANK.get(str(f.get("severity")), 0), signature(f))
    )
    counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Info": 0}
    for f in findings:
        sev = str(f.get("severity"))
        counts[sev] = counts.get(sev, 0) + 1
    data["findings"] = findings
    data["counts_by_severity"] = counts
    data.setdefault("summary", {})
    data.setdefault("budget", {"max_pages": 0, "pages_crawled": 0, "exceeded": False})
    data.setdefault("health_score", None)
    data.setdefault("mode", "")
    data.setdefault("target", "")
    return data


def load_baseline(path: str | Path) -> set[str]:
    """Read a baseline JSON produced by `--write-baseline` (or a plain list)."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Baseline not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("findings") or []
    else:
        raise ValueError("Baseline must be a JSON list or an object with 'findings'.")
    return {
        signature(item) if isinstance(item, dict) else str(item)
        for item in items
    }


def write_baseline(path: str | Path, payload: dict[str, Any]) -> Path:
    """Persist the current findings as a future baseline."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    findings = [
        {
            "check_id": f.get("check_id"),
            "severity": f.get("severity"),
            "url": (f.get("affected_urls") or [None])[0],
        }
        for f in payload.get("findings") or []
    ]
    p.write_text(
        json.dumps({"version": 1, "findings": findings}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return p


def compare_baseline(
    payload: dict[str, Any], baseline: set[str] | None
) -> dict[str, Any]:
    """Mark findings as new/changed relative to a baseline."""
    for f in payload.get("findings") or []:
        f["is_new"] = True if baseline is None else signature(f) not in baseline
    payload["new_count"] = sum(1 for f in payload.get("findings") or [] if f["is_new"])
    payload["baseline_used"] = baseline is not None
    return payload


def decide_exit_code(
    payload: dict[str, Any], fail_on: str = "high"
) -> int:
    """0 clean, 2 regressions, 3 budget exceeded.

    `fail_on` is the lowest severity that fails a build (default "high"). When a
    baseline was supplied, only *new* findings at or above that severity fail it.
    Without a baseline, any finding at or above that severity fails it.
    """
    budget = payload.get("budget") or {}
    if budget.get("exceeded"):
        return 3
    threshold = _RANK.get(str(fail_on).capitalize(), _RANK["High"])
    failing = [
        f for f in payload.get("findings") or []
        if _RANK.get(str(f.get("severity")), 0) >= threshold
        and f.get("is_new", True)
    ]
    return 2 if failing else 0
