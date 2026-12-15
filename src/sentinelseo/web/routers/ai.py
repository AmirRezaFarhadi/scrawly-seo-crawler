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
