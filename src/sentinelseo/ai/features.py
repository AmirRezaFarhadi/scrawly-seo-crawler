"""New AI features built on the multi-provider router (WS3).

Everything here is suggestion-only: no function writes to a site or database.
Each feature is a thin wrapper that picks a prompt template, calls the router
(with structured output where a schema is useful) and returns plain data.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

from sentinelseo.ai import router

SUMMARY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["summary", "top_fixes", "working_well"],
    "properties": {
        "summary": {"type": "string"},
        "top_fixes": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["title", "why"],
                "properties": {"title": {"type": "string"}, "why": {"type": "string"}},
            },
        },
        "working_well": {"type": "string"},
    },
    "additionalProperties": False,
}

FIX_PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["title", "why", "effort", "impact"],
                "properties": {
                    "title": {"type": "string"},
                    "why": {"type": "string"},
                    "effort": {"type": "string", "enum": ["low", "medium", "high"]},
                    "impact": {"type": "string", "enum": ["low", "medium", "high"]},
                    "pages": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
    "additionalProperties": False,
}

CONTENT_REVIEW_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["strengths", "gaps", "suggestions"],
    "properties": {
        "strengths": {"type": "array", "items": {"type": "string"}},
        "gaps": {"type": "array", "items": {"type": "string"}},
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["area", "suggestion"],
                "properties": {
                    "area": {"type": "string"},
                    "suggestion": {"type": "string"},
                },
            },
        },
    },
    "additionalProperties": False,
}

SCHEMA_SUGGEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["types", "jsonld", "notes"],
    "properties": {
        "types": {"type": "array", "items": {"type": "string"}},
        "jsonld": {"type": "object"},
        "notes": {"type": "array", "items": {"type": "string"}},
    },
    "additionalProperties": False,
}

LINK_SUGGEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["links"],
    "properties": {
        "links": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["from", "to", "anchor", "reason"],
                "properties": {
                    "from": {"type": "string"},
                    "to": {"type": "string"},
                    "anchor": {"type": "string"},
                    "reason": {"type": "string"},
                },
            },
        },
    },
    "additionalProperties": False,
}


def _meta(result: router.RouterResult) -> dict[str, Any]:
    return {
        "provider": result.provider_id,
        "model": result.model,
        "fallback_from": result.fallback_from,
        "cost_usd": result.cost_usd,
    }


def summarize_digest(digest: str, language: str = "auto", cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    system = router.load_prompt("summary", digest=digest)
    data, result = router.complete_json(
        "summary", system, "Summarize this audit for the site owner.", SUMMARY_SCHEMA,
        cfg=cfg, language=language, max_tokens=900,
    )
    return {**data, "suggestion_only": True, "meta": _meta(result)}


def summarize_crawl(crawl_id: int, language: str = "auto", cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    from sentinelseo.web.core import _ai_context_digest

    digest = _ai_context_digest(crawl_id)
    if not digest or digest.startswith("No audit"):
        return {"error": "No audit data is available for this crawl.", "suggestion_only": True}
    return summarize_digest(digest, language=language, cfg=cfg)


def fix_plan(digest: str, language: str = "auto", cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    system = router.load_prompt("fix_plan", digest=digest)
    data, result = router.complete_json(
        "fix_plan", system, "Produce the ranked fix plan.", FIX_PLAN_SCHEMA,
        cfg=cfg, language=language, max_tokens=1400,
    )
    return {**data, "suggestion_only": True, "meta": _meta(result)}


def fix_plan_for_crawl(crawl_id: int, language: str = "auto", cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    from sentinelseo.web.core import _ai_context_digest

    digest = _ai_context_digest(crawl_id)
    if not digest or digest.startswith("No audit"):
        return {"error": "No audit data is available for this crawl.", "suggestion_only": True}
    return fix_plan(digest, language=language, cfg=cfg)


def content_review(
    url: str, title: str, content: str, language: str = "auto", cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    system = router.load_prompt(
        "content_review", url=url, title=title, content=(content or "")[:8000],
    )
    data, result = router.complete_json(
        "content_review", system, "Review this page for quality and E-E-A-T signals.",
        CONTENT_REVIEW_SCHEMA, cfg=cfg, language=language, max_tokens=1200,
    )
    return {**data, "suggestion_only": True, "meta": _meta(result)}


def schema_suggestions(
    url: str, content: str, language: str = "auto", cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    system = router.load_prompt("schema_suggest", url=url, content=(content or "")[:8000])
    data, result = router.complete_json(
        "schema_suggest", system, "Suggest JSON-LD structured data for this page.",
        SCHEMA_SUGGEST_SCHEMA, cfg=cfg, language=language, max_tokens=1200,
    )
    return {**data, "suggestion_only": True, "meta": _meta(result)}


def internal_link_suggestions(
    pages: list[dict[str, str]], language: str = "auto", cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    compact = [
        {"url": p.get("url", ""), "title": p.get("title", ""), "summary": (p.get("summary") or "")[:300]}
        for p in pages[:60]
    ]
    system = router.load_prompt("link_suggestions", pages=json.dumps(compact, ensure_ascii=False))
    data, result = router.complete_json(
        "link_suggestions", system, "Suggest internal links between these pages.",
        LINK_SUGGEST_SCHEMA, cfg=cfg, language=language, max_tokens=1400,
    )
    allowed = {p["url"] for p in compact if p.get("url")}
    links = [
        link for link in data.get("links", [])
        if link.get("from") in allowed and link.get("to") in allowed and link.get("from") != link.get("to")
    ]
    return {"links": links, "suggestion_only": True, "meta": _meta(result)}


# ---------------------------------------------------------------------------
# Topic clustering / cannibalization (uses existing embeddings when configured)
# ---------------------------------------------------------------------------

_STOP = {
    "the", "and", "for", "with", "that", "this", "from", "your", "you", "are", "was",
    "have", "has", "not", "but", "our", "its", "into", "about", "how", "what", "why",
    "از", "به", "در", "با", "که", "این", "را", "برای", "های", "یک", "می", "شود",
}


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[\w\u0600-\u06FF]{2,}", (text or "").lower())
    return {w for w in words if w not in _STOP}


def _lexical_sim(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def topic_clusters(
    pages: list[dict[str, str]], threshold: float = 0.35,
) -> dict[str, Any]:
    """Group pages into topics and flag likely cannibalization pairs.

    Uses the embeddings provider when configured; otherwise a lexical Jaccard
    similarity over titles and summaries so the feature works offline.
    """
    items = [(p.get("url", ""), p.get("title", ""), p.get("summary") or p.get("text") or "") for p in pages]
    sims: dict[tuple[int, int], float] = {}
    method = "lexical"
    try:
        from sentinelseo.ai import embeddings

        if embeddings.is_configured():
            vectors = embeddings.embed_texts([f"{t}\n{s}"[:2000] for _u, t, s in items])
            if len(vectors) == len(items):
                method = "embeddings"
                for i in range(len(items)):
                    for j in range(i + 1, len(items)):
                        sims[(i, j)] = embeddings.cosine(vectors[i], vectors[j])
    except Exception:  # noqa: BLE001
        sims = {}
    if method == "lexical":
        toks = [_tokens(f"{t} {s}") for _u, t, s in items]
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                sims[(i, j)] = _lexical_sim(toks[i], toks[j])
    parent = list(range(len(items)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for (i, j), score in sims.items():
        if score >= threshold:
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[rj] = ri
    groups: dict[int, list[int]] = {}
    for i in range(len(items)):
        groups.setdefault(find(i), []).append(i)
    clusters = []
    for members in groups.values():
        label = items[members[0]][1] or items[members[0]][0]
        clusters.append({
            "topic": label,
            "urls": [items[m][0] for m in members],
            "size": len(members),
        })
    pairs: list[dict[str, Any]] = [
        {"a": items[i][0], "b": items[j][0], "similarity": round(score, 4)}
        for (i, j), score in sims.items()
        if score >= max(threshold, 0.5) and items[i][0] and items[j][0]
    ]
    pairs.sort(key=lambda p: -float(p["similarity"]))
    return {
        "method": method,
        "threshold": threshold,
        "clusters": sorted(clusters, key=lambda c: -int(c["size"])),
        "cannibalization": pairs[:25],
    }


# ---------------------------------------------------------------------------
# Chat with read-only tools (same data the MCP server exposes)
# ---------------------------------------------------------------------------

def read_tool_specs() -> list[dict[str, Any]]:
    """JSON-schema descriptions of the read-only tools the assistant may call."""
    return [
        {"name": "list_crawls", "description": "List recent audits (crawl ids, site, target URL, page count).",
         "parameters": {"type": "object", "properties": {"limit": {"type": "integer"}}}},
        {"name": "get_issues", "description": "List issues for a crawl, optionally filtered by severity.",
         "parameters": {"type": "object", "properties": {
             "crawl_id": {"type": "integer"}, "severity": {"type": "string"}}, "required": ["crawl_id"]}},
        {"name": "get_page_detail", "description": "Get details for one crawled page by url_id.",
         "parameters": {"type": "object", "properties": {"url_id": {"type": "integer"}}, "required": ["url_id"]}},
        {"name": "check_ai_access", "description": "Check which AI crawlers are allowed or blocked for a URL.",
         "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
        {"name": "diff_crawls", "description": "Compare two crawls and list resolved and new issues.",
         "parameters": {"type": "object", "properties": {
             "crawl_id_a": {"type": "integer"}, "crawl_id_b": {"type": "integer"}},
             "required": ["crawl_id_a", "crawl_id_b"]}},
    ]


def _tool_executor(name: str, args: dict[str, Any]) -> Any:
    from sentinelseo.mcp import server as mcp_server

    allowed: dict[str, Callable[..., Any]] = {
        "list_crawls": mcp_server.list_crawls,
        "get_issues": mcp_server.get_issues,
        "get_page_detail": mcp_server.get_page_detail,
        "check_ai_access": mcp_server.check_ai_access,
        "diff_crawls": mcp_server.diff_crawls,
    }
    fn = allowed.get(name)
    if fn is None:
        return {"error": f"Unknown or non-read-only tool: {name}"}
    return fn(**args)


def chat_with_tools(
    messages: list[dict[str, Any]],
    digest: str = "",
    language: str = "auto",
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    system = router.load_prompt("chat", digest=digest or "(no crawl loaded)")
    result = router.complete_with_tools(
        "chat", system, messages, read_tool_specs(), _tool_executor,
        cfg=cfg, language=language, max_tokens=900,
    )
    return {
        "reply": result.text,
        "tool_calls": result.tool_calls,
        "provider": result.provider_id,
        "model": result.model,
        "fallback_from": result.fallback_from,
        "suggestion_only": True,
    }
