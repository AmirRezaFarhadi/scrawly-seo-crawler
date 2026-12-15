"""Agentic API routes (moved from api.py, WS2)."""
from typing import Any

from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import APIRouter, HTTPException

from sentinelseo.db.models import (
    Client,
    Crawl,
)
from sentinelseo.db.session import (
    SessionLocal,
)

router = APIRouter()


@router.get("/api/agentic/{crawl_id}")
def agentic_report(crawl_id: int) -> dict[str, Any]:
    """Origin-level Agentic Web readiness report for a crawl.

    Returns the stored report as produced by the probe engine: overall score and
    readiness level, per-category scores, and every probe with its request/
    response audit trail plus a copy-pasteable agent fix prompt. Empty (but
    well-formed) when the crawl predates the agentic pass or it could not run.
    """
    db = SessionLocal()
    crawl = db.query(Crawl).filter(Crawl.id == crawl_id).first()
    db.close()
    rep = (crawl.agentic_report if crawl else None) or {}
    if not rep:
        return {
            "available": False, "origin": "", "score": 0, "level": "",
            "level_label": "", "passed": 0, "scored": 0, "is_commerce": False,
            "categories": [], "results": [],
        }
    return {"available": True, **rep}


@router.post("/api/agentic/{crawl_id}/rerun")
async def agentic_rerun(crawl_id: int) -> dict[str, Any]:
    """Re-probe the origin without re-crawling the whole site.

    The agentic surface is a handful of well-known paths, so once a user has
    acted on a prompt they should be able to re-verify in seconds rather than
    sitting through another full crawl.
    """
    db = SessionLocal()
    crawl = db.query(Crawl).filter(Crawl.id == crawl_id).first()
    if crawl is None:
        db.close()
        raise HTTPException(status_code=404, detail="Crawl not found")
    client = db.query(Client).filter(Client.id == crawl.client_id).first()
    target = crawl.target_url or (client.base_url if client else "") or ""
    # Crawls created before the stack was persisted fall back to the client's
    # detected stack, so re-running still yields platform-correct prompts.
    stack = str((crawl.config or {}).get("stack") or "")
    if not stack and client is not None:
        stack = str((client.detected_stack or {}).get("stack") or "")
    if not target:
        db.close()
        raise HTTPException(status_code=400, detail="Crawl has no target URL")

    from sentinelseo.agentic import run_agentic_audit
    _pw = None
    browser = None
    try:
        from playwright.async_api import async_playwright
        _pw = await async_playwright().start()
        from sentinelseo.crawl.browser import launch_chromium
        browser = await launch_chromium(_pw, headless=True)
    except Exception:
        browser = None
    try:
        rep = await run_agentic_audit(target, browser=browser, stack=stack)
        crawl.agentic_report = rep.to_dict()
        db.commit()
        out = crawl.agentic_report
    finally:
        if browser is not None:
            try:
                await browser.close()
            except Exception:
                pass
        if _pw is not None:
            try:
                await _pw.stop()
            except Exception:
                pass
        db.close()
    return {"available": True, **out}
