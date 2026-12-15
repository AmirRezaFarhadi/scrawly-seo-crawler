"""Internal link opportunities from structure, anchors and depth (WS7 P1)."""
from __future__ import annotations

import re
from typing import Any

_WORD = re.compile(r"[\w\u0600-\u06ff]+", re.UNICODE)


def _tokens(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text or "") if len(w) > 3}


def suggest_internal_links(
    pages: list[dict[str, Any]], limit: int = 30
) -> dict[str, Any]:
    """pages: [{url, title, text, inlinks, depth, outlinks:[url], anchor_text:[str]}].

    Proposes source -> target links for important, deep or orphan pages. Uses
    optional precomputed `embedding` vectors when present, otherwise lexical
    similarity over title/anchor text.
    """
    by_url = {p.get("url"): p for p in pages if p.get("url")}
    targets = [
        p for p in pages
        if p.get("status", 200) == 200
        and (int(p.get("inlinks") or 0) == 0 or int(p.get("depth") or 0) >= 3)
    ]
    targets.sort(key=lambda p: (int(p.get("inlinks") or 0), -int(p.get("depth") or 0)))
    suggestions: list[dict[str, Any]] = []
    for target in targets:
        t_tokens = _tokens(f"{target.get('title') or ''} {target.get('text') or ''}")
        candidates = []
        for source in pages:
            src = source.get("url")
            if not src or src == target.get("url") or src in (target.get("outlinks") or []):
                continue
            s_tokens = _tokens(f"{source.get('title') or ''} {' '.join(source.get('anchor_text') or [])}")
            if not s_tokens or not t_tokens:
                score = 0.0
            elif str(source.get("embedding")) not in ("None", "") and target.get("embedding"):
                score = float(source.get("embedding") or 0) * float(target.get("embedding") or 0)
            else:
                score = len(s_tokens & t_tokens) / max(1, len(s_tokens | t_tokens))
            if score > 0:
                candidates.append({"url": src, "score": round(score, 4)})
        candidates.sort(key=lambda c: -c["score"])
        if candidates:
            best = candidates[0]
            suggestions.append({
                "from": best["url"],
                "to": target.get("url"),
                "reason": "orphan" if not int(target.get("inlinks") or 0) else "deep",
                "anchor": str(target.get("title") or "").strip()[:80] or "Read more",
                "score": best["score"],
            })
        if len(suggestions) >= limit:
            break
    return {
        "target_count": len(targets),
        "suggestions": suggestions[:limit],
        "note": "Lexical similarity is used when no embeddings are configured.",
        "pages_indexed": len(by_url),
    }
