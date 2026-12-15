"""Wordpress API routes (moved from api.py, WS2)."""
import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from sentinelseo.db.models import (
    URL,
    Client,
    Crawl,
    Fix,
    Issue,
)
from sentinelseo.db.session import (
    SessionLocal,
)
from sentinelseo.web.core import (
    _FIX_PROMPTS,
    _agent_fix_value,
    _apply_meta_fix,
    _fix_field_plan,
    _issue_spec_title,
    _load_settings,
    api_ai_config,
    api_get_wp_fixer,
)

router = APIRouter()


@router.get("/api/wp/status")
def wp_status() -> dict[str, Any]:
    """Handshake with the connected WordPress site (Connector plugin or REST)."""
    settings = _load_settings()
    wp_url = settings.get("wp_url") or os.environ.get("SCRAWLY_WP_URL")
    conn_key = settings.get("wp_connection_key") or os.environ.get("SCRAWLY_WP_KEY")
    if not (wp_url and conn_key):
        return {"connected": False, "detail": "No Connector site URL + key configured."}
    try:
        from sentinelseo.wp.connector import ScrawlyConnectorClient
        client = ScrawlyConnectorClient(wp_url, conn_key)
        status = client.status()
        client.close()
        return {"connected": True, **status}
    except Exception as e:  # noqa: BLE001
        return {"connected": False, "detail": str(e)[:200]}


@router.post("/api/fix/suggest")
def fix_suggest(data: dict[str, Any]) -> dict[str, Any]:
    """Use the configured AI to generate a fix value from page context."""
    from sentinelseo.ai.provider import ai_complete, is_configured

    cfg = api_ai_config()
    if not is_configured(cfg):
        raise HTTPException(
            status_code=400,
            detail="Configure an AI provider in Settings before using AI suggestions.",
        )
    field = data.get("field") or "title"
    url = data.get("url") or ""
    db = SessionLocal()
    issue = db.query(Issue).filter(Issue.id == data.get("issue_id")).first()
    row = (
        db.query(URL).filter(URL.address == url).order_by(URL.id.desc()).first()
        if url else None
    )
    db.close()

    ctx: list[str] = []
    if url:
        ctx.append(f"URL: {url}")
    if row:
        if row.title:
            ctx.append(f"Current title: {row.title}")
        if row.h1:
            ctx.append(f"H1: {', '.join(row.h1) if isinstance(row.h1, list) else row.h1}")
        if row.meta_desc:
            ctx.append(f"Current meta description: {row.meta_desc}")
        if row.word_count:
            ctx.append(f"Word count: {row.word_count}")
    if issue:
        ctx.append(
            f"SEO issue to fix: {issue.check_id} — "
            f"{issue.recommended_fix or issue.why_it_matters or ''}"
        )

    instruction = _FIX_PROMPTS.get(
        field, "Suggest the best value to resolve this SEO issue. Return ONLY the value."
    )
    system = (
        "You are an expert technical-SEO editor. Return ONLY the requested value — "
        "no preamble, no explanation, no markdown, no surrounding quotes."
    )
    try:
        suggestion = ai_complete(
            cfg, system, f"{instruction}\n\nPage context:\n" + "\n".join(ctx)
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"AI request failed: {str(e)[:200]}") from e

    suggestion = suggestion.strip().strip('"').strip("'").strip()
    return {"suggestion": suggestion, "field": field}


@router.post("/api/fix/agent/plan")
def fix_agent_plan(data: dict[str, Any]) -> dict[str, Any]:
    """Pre-flight for the fix agent: determine mode, affected pages, and whether
    a confirming decision should be asked (surfaced via the chat assistant)."""
    from sentinelseo.ai.provider import is_configured

    db = SessionLocal()
    try:
        issue = db.query(Issue).filter(Issue.id == data.get("issue_id")).first()
        if not issue:
            raise HTTPException(status_code=404, detail="Issue not found")
        title = _issue_spec_title(issue.check_id)
        if issue.tier == "FLAG":
            return {"ok": False, "reason": "flag",
                    "error": f"“{title}” is report-only and must be handled manually."}

        plan = _fix_field_plan(issue.check_id)
        # Deterministic fixes (canonical) need no AI; only content generation
        # (title / meta / alt / h1 / anchors) does.
        if plan["ai"] and not is_configured(api_ai_config()):
            return {"ok": False, "reason": "no_ai",
                    "error": "This fix needs AI. Add an AI provider in Settings first."}

        crawl = db.query(Crawl).filter(Crawl.id == issue.crawl_id).first()
        client = db.query(Client).filter(Client.id == crawl.client_id).first() if crawl else None
        wp_connected = bool(client and client.wp_connection_key)

        ids = list(issue.affected_url_ids or [])
        rows = (
            db.query(URL).filter(URL.crawl_id == issue.crawl_id, URL.id.in_(ids)).all()
            if ids else []
        )
        count = len(rows)

        if plan["mode"] == "guidance":
            return {"ok": True, "mode": "guidance", "title": title, "count": count,
                    "recommendation": issue.recommended_fix or issue.why_it_matters
                    or "Follow the recommendation for this issue."}
        if plan["mode"] == "apply" and not wp_connected:
            return {"ok": False, "reason": "no_wp",
                    "error": "Connect this site’s WordPress (Connector plugin) to let the agent apply fixes."}
        if count == 0:
            return {"ok": False, "reason": "no_pages",
                    "error": f"“{title}” is a site-level issue with no specific pages to auto-fix."}

        if plan["mode"] == "apply":
            plural = "s" if count > 1 else ""
            options = [{"label": f"Fix all {count} page{plural}", "value": "all"}]
            if count > 1:
                options.append({"label": "Just the first page", "value": "first"})
            options.append({"label": "Cancel", "value": "cancel"})
            return {
                "ok": True, "mode": "apply", "field": plan["field"], "label": plan["label"],
                "title": title, "count": count, "needs_confirm": True,
                "question": (
                    f"I can auto-fix the **{plan['label']}** on **{count} page{plural}** and write "
                    f"the change straight to WordPress. A rollback snapshot is saved first. "
                    f"How should I proceed?"
                ),
                "options": options,
            }
        # suggest mode — no live write, so no confirmation is needed.
        return {"ok": True, "mode": "suggest", "field": plan["field"], "label": plan["label"],
                "title": title, "count": count, "needs_confirm": False}
    finally:
        db.close()


@router.post("/api/fix/agent/run")
def fix_agent_run(data: dict[str, Any]) -> StreamingResponse:
    """Run the fix agent, streaming per-page progress (SSE). Body:
    {issue_id, scope: "all"|"first"|[url_ids]}."""
    from sentinelseo.ai.provider import is_configured

    def _sse(payload: dict[str, Any]) -> str:
        return f"data: {json.dumps(payload)}\n\n"

    def _gen() -> Any:
        db = SessionLocal()
        try:
            issue = db.query(Issue).filter(Issue.id == data.get("issue_id")).first()
            if not issue:
                yield _sse({"stage": "error", "detail": "Issue not found."})
                return
            if issue.tier == "FLAG":
                yield _sse({"stage": "error", "detail": "FLAG-tier issues are manual only."})
                return

            title = _issue_spec_title(issue.check_id)
            plan = _fix_field_plan(issue.check_id)
            if plan["mode"] == "guidance":
                yield _sse({"stage": "error", "detail": "This issue needs a manual change."})
                return
            # Live writes need an explicit confirmation from the person (Invariant I3),
            # enforced here, not only in the UI.
            if plan["mode"] == "apply" and data.get("confirm") is not True:
                yield _sse({"stage": "error", "detail": "Please confirm before changing the live site."})
                return
            cfg = api_ai_config()
            if plan["ai"] and not is_configured(cfg):
                yield _sse({"stage": "error", "detail": "This fix needs an AI provider (Settings)."})
                return
            crawl = db.query(Crawl).filter(Crawl.id == issue.crawl_id).first()
            client_id = crawl.client_id if crawl else None

            ids = list(issue.affected_url_ids or [])
            rows = db.query(URL).filter(URL.crawl_id == issue.crawl_id, URL.id.in_(ids)).all()
            by_id = {r.id: r for r in rows}
            scope = data.get("scope", "all")
            if scope == "first":
                targets = rows[:1]
            elif isinstance(scope, list):
                sel = set(scope)
                targets = [by_id[i] for i in sel if i in by_id]
            else:
                targets = rows
            if not targets:
                yield _sse({"stage": "error", "detail": "No pages to fix."})
                return

            fixer = None
            if plan["mode"] == "apply":
                try:
                    fixer = api_get_wp_fixer(client_id)
                except HTTPException as e:
                    yield _sse({"stage": "error", "detail": str(e.detail)})
                    return

            total = len(targets)
            yield _sse({"stage": "start", "total": total, "mode": plan["mode"], "label": plan["label"]})
            applied = suggested = failed = 0
            results: list[dict[str, Any]] = []
            for i, row in enumerate(targets, 1):
                yield _sse({"stage": "progress", "i": i, "total": total, "url": row.address, "state": "working"})
                try:
                    value = _agent_fix_value(cfg, plan["field"], row, issue, title)
                    if plan["mode"] == "apply":
                        fix_id = _apply_meta_fix(db, fixer, issue, row.address, plan["field"], value)
                        applied += 1
                        results.append({"url": row.address, "value": value, "fix_id": fix_id})
                        yield _sse({"stage": "progress", "i": i, "total": total, "url": row.address,
                                    "state": "applied", "value": value})
                    else:
                        suggested += 1
                        results.append({"url": row.address, "value": value})
                        yield _sse({"stage": "progress", "i": i, "total": total, "url": row.address,
                                    "state": "suggested", "value": value})
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    yield _sse({"stage": "progress", "i": i, "total": total, "url": row.address,
                                "state": "failed", "detail": str(e)[:140]})
            if applied:
                issue.status = "fixed"
                db.commit()
            yield _sse({"stage": "done", "mode": plan["mode"], "applied": applied,
                        "suggested": suggested, "failed": failed, "results": results[:50]})
        finally:
            db.close()

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.get("/api/fixes/{crawl_id}")
def get_fixes(crawl_id: int) -> dict[str, Any]:
    """Every fix the agent has applied to this crawl's issues — surfaced on the
    Fix button (Fixed state), a dashboard widget and the report."""
    db = SessionLocal()
    try:
        issue_ids = [i.id for i in db.query(Issue.id).filter(Issue.crawl_id == crawl_id)]
        if not issue_ids:
            return {"fixes": [], "count": 0, "by_issue": {}}
        fixes = (
            db.query(Fix).filter(Fix.issue_id.in_(issue_ids)).order_by(Fix.id.desc()).all()
        )
        out: list[dict[str, Any]] = []
        by_issue: dict[int, int] = {}
        for f in fixes:
            after = f.after_state or {}
            if not f.reverted:
                by_issue[f.issue_id] = by_issue.get(f.issue_id, 0) + 1
            out.append({
                "id": f.id,
                "issue_id": f.issue_id,
                "check_id": f.check_id,
                "title": _issue_spec_title(f.check_id),
                "field": after.get("field"),
                "value": after.get("new_value"),
                "url": after.get("url"),
                "applied_at": f.applied_at.isoformat() if f.applied_at else None,
                "applied_by": f.applied_by,
                "reverted": bool(f.reverted),
            })
        return {"fixes": out, "count": sum(by_issue.values()), "by_issue": by_issue}
    finally:
        db.close()


@router.post("/api/fix/apply")
def apply_issue_fix(data: dict[str, Any]) -> dict[str, Any]:
    """Apply a guarded meta fix to a WordPress post (I2/I3 enforced)."""
    from sentinelseo.ai.provider import is_configured

    # Gate: fixes require the operator to have connected an AI provider.
    if not is_configured(api_ai_config()):
        raise HTTPException(
            status_code=400,
            detail="Connect an AI provider in Settings before applying fixes.",
        )
    if not data.get("confirm"):
        raise HTTPException(status_code=400, detail="confirm=true is required.")
    db = SessionLocal()
    issue = db.query(Issue).filter(Issue.id == data.get("issue_id")).first()
    if not issue:
        db.close()
        raise HTTPException(status_code=404, detail="Issue not found")
    if issue.tier == "FLAG":  # I3 — report-only, never auto
        db.close()
        raise HTTPException(status_code=403, detail="FLAG-tier issues are manual only.")

    # Route the fix through the owning client's connection.
    crawl = db.query(Crawl).filter(Crawl.id == issue.crawl_id).first()
    client_id = crawl.client_id if crawl else None

    try:
        fixer = api_get_wp_fixer(client_id)
    except HTTPException:
        db.close()
        raise

    post_id = (
        fixer.client.resolve_post_id(data["url"]) if data.get("url") else None
    )
    if post_id is None:
        db.close()
        raise HTTPException(
            status_code=400, detail="Could not resolve a WordPress post for that URL."
        )

    args = {
        "post_id": post_id,
        "field": data.get("field", "title"),
        "new_value": data.get("new_value", ""),
        "tier": issue.tier,
        "url": data.get("url"),   # shown in the fix history / Undo list
    }
    # I2 — persist the rollback record before the write.
    before = fixer.snapshot("meta", args)
    fix = Fix(
        issue_id=issue.id, check_id=issue.check_id, tier=issue.tier,
        before_state=before, after_state={}, applied_by="ui",
    )
    db.add(fix)
    db.commit()
    db.refresh(fix)
    fix_id = fix.id
    try:
        token = fixer.commit_write(before)
    except Exception as e:
        issue.status = "failed"
        db.commit()
        db.close()
        raise HTTPException(
            status_code=500,
            detail=f"Write failed; rollback record preserved (fix_id={fix_id}).",
        ) from e

    fix.before_state = token
    fix.after_state = args
    issue.status = "fixed"
    db.commit()
    db.close()
    return {"status": "success", "fix_id": fix_id, "rollback_token": token}


@router.post("/api/fix/revert")
def revert_issue_fix(data: dict[str, Any]) -> dict[str, Any]:
    db = SessionLocal()
    try:
        fix = db.query(Fix).filter(Fix.id == data.get("fix_id")).first()
        if not fix:
            raise HTTPException(status_code=404, detail="Fix record not found")
        if fix.reverted:
            return {"status": "already_reverted"}
        # Revert on the same site the fix was written to: the issue's crawl knows
        # its client, whose own Connector made the write (Invariant I2).
        issue = db.query(Issue).filter(Issue.id == fix.issue_id).first()
        crawl = db.query(Crawl).filter(Crawl.id == issue.crawl_id).first() if issue else None
        fixer = api_get_wp_fixer(crawl.client_id if crawl else None)
        fix_type = "redirect" if "redirect_id" in (fix.before_state or {}) else "meta"
        ok = fixer.revert_fix(fix_type, fix.before_state)
        if ok:
            fix.reverted = True
            if issue:
                issue.status = "open"
            db.commit()
        return {"status": "success", "reverted": ok}
    finally:
        db.close()
