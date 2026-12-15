"""Search Console depth analysis (WS7 P1)."""
from __future__ import annotations

from typing import Any

_EXPECTED_CTR = {
    1: 0.28, 2: 0.15, 3: 0.11, 4: 0.08, 5: 0.07, 6: 0.06, 7: 0.05,
    8: 0.04, 9: 0.035, 10: 0.03, 15: 0.015, 20: 0.01,
}


def _expected_ctr(position: float) -> float:
    pos = max(1, int(round(float(position))))
    if pos in _EXPECTED_CTR:
        return _EXPECTED_CTR[pos]
    lower = max(k for k in _EXPECTED_CTR if k <= pos)
    upper = min([k for k in _EXPECTED_CTR if k > pos] or [pos])
    if lower == upper:
        return _EXPECTED_CTR[lower]
    fraction = (pos - lower) / (upper - lower)
    return _EXPECTED_CTR[lower] * (1 - fraction) + _EXPECTED_CTR[upper] * fraction


def analyze_gsc(rows: list[dict[str, Any]], ratio_threshold: float = 0.5) -> dict[str, Any]:
    """Rows: {query, page, position, clicks, impressions, ctr, [clicks_prev]}.

    Returns striking-distance queries (positions 8-20), CTR outliers against an
    expected-by-position curve, query cannibalization across pages and per-page
    click decay.
    """
    valid = [r for r in rows if r.get("query") and r.get("page")]
    striking = [
        {"query": r["query"], "page": r["page"], "position": float(r.get("position") or 0),
         "clicks": int(r.get("clicks") or 0)}
        for r in valid if 8 <= float(r.get("position") or 0) <= 20
    ]
    striking.sort(key=lambda x: x["position"])
    outliers = []
    for r in valid:
        position = float(r.get("position") or 0)
        if position <= 0:
            continue
        impressions = int(r.get("impressions") or 0)
        if impressions < 20:
            continue
        raw_ctr: Any = r.get("ctr")
        ctr = float(raw_ctr) if raw_ctr is not None else int(r.get("clicks") or 0) / impressions
        expected = _expected_ctr(position)
        if ctr < expected * ratio_threshold:
            outliers.append({
                "query": r["query"], "page": r["page"], "position": position,
                "ctr": round(ctr, 4), "expected_ctr": round(expected, 4),
                "ratio": round(ctr / expected, 3),
            })
    outliers.sort(key=lambda x: x["ratio"])
    by_query: dict[str, set[str]] = {}
    for r in valid:
        by_query.setdefault(str(r["query"]), set()).add(str(r["page"]))
    cannibalization = [
        {"query": q, "pages": sorted(pages), "page_count": len(pages)}
        for q, pages in sorted(by_query.items()) if len(pages) > 1
    ]
    by_page: dict[str, dict[str, float]] = {}
    for r in valid:
        entry = by_page.setdefault(str(r["page"]), {"clicks": 0, "prev": 0})
        entry["clicks"] += float(r.get("clicks") or 0)
        entry["prev"] += float(r.get("clicks_prev") or r.get("clicks") or 0)
    decay: list[dict[str, Any]] = []
    for page, values in by_page.items():
        prev, now = values["prev"], values["clicks"]
        if prev > 0:
            change = (now - prev) / prev
            if change < -0.2:
                decay.append({"page": page, "clicks": int(now), "previous": int(prev),
                              "change": round(change, 3)})
    decay.sort(key=lambda x: float(x["change"]))
    return {
        "striking_distance": striking[:100],
        "ctr_outliers": outliers[:100],
        "cannibalization": cannibalization[:100],
        "clicks_decay": decay[:100],
        "counts": {
            "striking_distance": len(striking), "ctr_outliers": len(outliers),
            "cannibalization": len(cannibalization), "clicks_decay": len(decay),
        },
    }
