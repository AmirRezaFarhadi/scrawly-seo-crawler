"""Ai API routes (moved from api.py, WS2)."""
import json
from typing import Any

from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from sentinelseo.checks import load_all_checks
from sentinelseo.db.models import (
    URL,
    Client,
    Crawl,
    Issue,
)
from sentinelseo.db.session import (
    SessionLocal,
)
from sentinelseo.web.core import (
    _AI_SYSTEM_PROMPT,
    _ai_context_digest,
    api_ai_config,
)

router = APIRouter()


@router.post("/api/ai/test")
def ai_test() -> dict[str, Any]:
    """Verify the configured AI provider with a tiny prompt."""
    from sentinelseo.ai.provider import ai_complete, is_configured

    cfg = api_ai_config()
    if not is_configured(cfg):
        return {"ok": False, "detail": "AI not configured (api key, base URL, model)."}
    try:
        reply = ai_complete(cfg, "You are a terse assistant.", "Reply with exactly: OK", max_tokens=10)
        return {"ok": True, "model": cfg["model"], "reply": reply[:60]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": str(e)[:200]}


@router.post("/api/ai/chat")
def ai_chat(body: dict[str, Any]) -> StreamingResponse:
    """Streaming (SSE) chat with the localized audit analyst. Body:
    {crawl_id?: int, messages: [{role, content}]}. The provider key stays
    server-side; only assistant text deltas are streamed back."""
    from sentinelseo.ai.provider import ai_stream, is_configured

    def _sse(payload: dict[str, Any]) -> str:
        return f"data: {json.dumps(payload)}\n\n"

    cfg = api_ai_config()
    if not is_configured(cfg):
        def _unconfigured() -> Any:
            yield _sse({"error": "AI is not configured. Add your provider key in Settings → AI provider."})
        return StreamingResponse(_unconfigured(), media_type="text/event-stream")

    # Sanitize the client history: keep only user/assistant string turns, capped.
    raw = body.get("messages") or []
    messages: list[dict[str, str]] = []
    for m in raw[-12:]:
        role = m.get("role")
        content = m.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            messages.append({"role": role, "content": content[:4000]})
    if not messages:
        def _empty() -> Any:
            yield _sse({"error": "No message provided."})
        return StreamingResponse(_empty(), media_type="text/event-stream")

    crawl_id = body.get("crawl_id")
    digest = _ai_context_digest(int(crawl_id)) if crawl_id else "No audit is currently loaded."
    system = f"{_AI_SYSTEM_PROMPT}\n\n{digest}"

    def _gen() -> Any:
        try:
            for chunk in ai_stream(cfg, system, messages, max_tokens=700):
                yield _sse({"delta": chunk})
            yield _sse({"done": True})
        except Exception as e:  # noqa: BLE001
            yield _sse({"error": str(e)[:300]})

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.get("/api/prompt/{crawl_id}/{issue_id}")
def issue_fix_prompt(crawl_id: int, issue_id: int) -> dict[str, Any]:
    """Copy-pasteable agent fix prompt for one audit finding.

    Rendered for the crawl's detected stack, so the prompt names the file the
    agent should actually edit on that platform.
    """
    from sentinelseo.checks.registry import get_all_checks
    from sentinelseo.prompts import build_check_prompt

    db = SessionLocal()
    try:
        issue = db.query(Issue).filter(Issue.id == issue_id).first()
        if issue is None or issue.crawl_id != crawl_id:
            raise HTTPException(status_code=404, detail="Issue not found")
        crawl = db.query(Crawl).filter(Crawl.id == crawl_id).first()
        client = (
            db.query(Client).filter(Client.id == crawl.client_id).first()
            if crawl else None
        )
        stack = str((crawl.config or {}).get("stack") or "") if crawl else ""
        if not stack and client is not None:
            stack = str((client.detected_stack or {}).get("stack") or "")
        site = (crawl.target_url if crawl else "") or (
            client.base_url if client else "")
        # Resolve the affected URLs so the prompt tells the agent exactly which
        # pages to touch rather than describing the defect in the abstract.
        ids = list(issue.affected_url_ids or [])
        urls = [
            u.address for u in
            db.query(URL).filter(URL.id.in_(ids)).all()
        ] if ids else []

        load_all_checks()
        entry = get_all_checks().get(issue.check_id)
        spec = entry[0] if entry else None
        prompt = build_check_prompt(
            issue.check_id,
            title=(spec.title if spec else issue.check_id),
            domain=(spec.domain if spec else ""),
            why_it_matters=issue.why_it_matters or (spec.why_it_matters if spec else ""),
            recommended_fix=issue.recommended_fix or "",
            severity=issue.severity or "",
            site_url=site, stack=stack,
            evidence=dict(issue.evidence or {}),
            affected_urls=urls,
        )
        if prompt is None:
            raise HTTPException(status_code=404, detail="No prompt for this check")
        return {"ok": True, **prompt.to_dict(), "affected": len(urls)}
    finally:
        db.close()


# ---------------------------------------------------------------------------
# WS3: multi-provider router config, connection test and new AI features
# ---------------------------------------------------------------------------

def _merge_router_config(incoming: dict[str, Any]) -> dict[str, Any]:
    from sentinelseo.ai import router as ai_router

    current = ai_router.load_config()
    keys = dict(current.get("keys") or {})
    for key_ref, secret in (incoming.get("keys") or {}).items():
        ref = str(key_ref).strip()
        if not ref:
            continue
        if secret:
            keys[ref] = str(secret)
        elif incoming.get("clear_keys"):
            keys.pop(ref, None)
    providers = incoming.get("providers")
    if isinstance(providers, list):
        cleaned: list[dict[str, Any]] = []
        for prov in providers:
            if not isinstance(prov, dict) or not prov.get("id"):
                continue
            item = {k: v for k, v in prov.items() if k not in ("api_key", "has_key", "clear_key")}
            ref = str(item.get("api_key_ref") or "").strip()
            api_key = prov.get("api_key")
            if ref and isinstance(api_key, str) and api_key.strip():
                keys[ref] = api_key.strip()
            if ref and prov.get("clear_key"):
                keys.pop(ref, None)
            item.setdefault("models", {"fast": "", "strong": ""})
            cleaned.append(item)
        current["providers"] = cleaned
    for field in ("routing", "limits", "language", "pricing", "proxy", "timeouts"):
        if field in incoming and incoming[field] is not None:
            current[field] = incoming[field]
    current["keys"] = keys
    ai_router.save_config(current)
    return current


@router.get("/api/ai/router/config")
def get_ai_router_config() -> dict[str, Any]:
    """Public router configuration: provider list, routing, limits and presets.
    API keys are never returned; only a has_key flag per provider."""
    from sentinelseo.ai import router as ai_router

    return ai_router.public_config()


@router.put("/api/ai/router/config")
def put_ai_router_config(data: dict[str, Any]) -> dict[str, Any]:
    """Update router config. Send a provider's api_key to set/replace its key;
    blank api_key preserves the stored secret."""
    from sentinelseo.ai import router as ai_router

    saved = _merge_router_config(data)
    return ai_router.public_config(saved)


@router.post("/api/ai/router/test")
def test_ai_router_provider(data: dict[str, Any]) -> dict[str, Any]:
    """Test one router provider with a tiny prompt (never returns the key)."""
    from sentinelseo.ai import router as ai_router

    provider_id = str(data.get("provider_id") or data.get("id") or "").strip()
    if not provider_id:
        raise HTTPException(status_code=400, detail="provider_id is required")
    return ai_router.test_connection(provider_id)


def _router_error(exc: Exception) -> HTTPException:
    from sentinelseo.ai import router as ai_router

    if isinstance(exc, ai_router.BudgetExceeded):
        return HTTPException(status_code=402, detail=str(exc))
    return HTTPException(status_code=502, detail=str(exc))


@router.post("/api/ai/summary")
def ai_summary(data: dict[str, Any]) -> dict[str, Any]:
    """Plain-language crawl summary for a non-expert (suggestion only)."""
    from sentinelseo.ai import features
    from sentinelseo.ai import router as ai_router

    try:
        if data.get("digest"):
            return features.summarize_digest(str(data["digest"]), str(data.get("language") or "auto"))
        return features.summarize_crawl(int(data["crawl_id"]), str(data.get("language") or "auto"))
    except (ai_router.RouterError, KeyError, ValueError) as exc:
        raise _router_error(exc) from exc


@router.post("/api/ai/fix-plan")
def ai_fix_plan(data: dict[str, Any]) -> dict[str, Any]:
    """Ranked fix plan with effort and impact (suggestion only)."""
    from sentinelseo.ai import features
    from sentinelseo.ai import router as ai_router

    try:
        if data.get("digest"):
            return features.fix_plan(str(data["digest"]), str(data.get("language") or "auto"))
        return features.fix_plan_for_crawl(int(data["crawl_id"]), str(data.get("language") or "auto"))
    except (ai_router.RouterError, KeyError, ValueError) as exc:
        raise _router_error(exc) from exc


@router.post("/api/ai/content-review")
def ai_content_review(data: dict[str, Any]) -> dict[str, Any]:
    """Content quality and E-E-A-T signal review for a page (suggestion only)."""
    from sentinelseo.ai import features
    from sentinelseo.ai import router as ai_router

    try:
        return features.content_review(
            str(data.get("url") or ""), str(data.get("title") or ""),
            str(data.get("content") or data.get("text") or ""),
            str(data.get("language") or "auto"),
        )
    except ai_router.RouterError as exc:
        raise _router_error(exc) from exc


@router.post("/api/ai/schema-suggest")
def ai_schema_suggest(data: dict[str, Any]) -> dict[str, Any]:
    """Suggest JSON-LD schema for a page (suggestion only)."""
    from sentinelseo.ai import features
    from sentinelseo.ai import router as ai_router

    try:
        return features.schema_suggestions(
            str(data.get("url") or ""), str(data.get("content") or ""),
            str(data.get("language") or "auto"),
        )
    except ai_router.RouterError as exc:
        raise _router_error(exc) from exc


@router.post("/api/ai/link-suggestions")
def ai_link_suggestions(data: dict[str, Any]) -> dict[str, Any]:
    """Internal link suggestions between a list of pages (suggestion only)."""
    from sentinelseo.ai import features
    from sentinelseo.ai import router as ai_router

    pages = data.get("pages") or []
    if not isinstance(pages, list) or not pages:
        raise HTTPException(status_code=400, detail="pages must be a non-empty list")
    try:
        return features.internal_link_suggestions(
            [p for p in pages if isinstance(p, dict)], str(data.get("language") or "auto"),
        )
    except ai_router.RouterError as exc:
        raise _router_error(exc) from exc


@router.post("/api/ai/topics")
def ai_topics(data: dict[str, Any]) -> dict[str, Any]:
    """Topic clusters and cannibalization pairs (works offline without AI)."""
    from sentinelseo.ai import features

    pages = data.get("pages") or []
    if not isinstance(pages, list) or not pages:
        raise HTTPException(status_code=400, detail="pages must be a non-empty list")
    try:
        threshold = float(data.get("threshold") or 0.35)
    except (TypeError, ValueError):
        threshold = 0.35
    return features.topic_clusters([p for p in pages if isinstance(p, dict)], threshold)


@router.post("/api/ai/assistant")
def ai_assistant(data: dict[str, Any]) -> dict[str, Any]:
    """Chat that can call the same read-only tools the MCP server exposes."""
    from sentinelseo.ai import features
    from sentinelseo.ai import router as ai_router

    raw = data.get("messages") or []
    messages: list[dict[str, Any]] = []
    for m in raw[-12:]:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str):
            messages.append({"role": m["role"], "content": m["content"][:4000]})
    if not messages:
        raise HTTPException(status_code=400, detail="messages is required")
    digest = str(data.get("digest") or "")
    crawl_id = data.get("crawl_id")
    if crawl_id and not digest:
        digest = _ai_context_digest(int(crawl_id))
    try:
        return features.chat_with_tools(messages, digest, str(data.get("language") or "auto"))
    except ai_router.RouterError as exc:
        raise _router_error(exc) from exc
