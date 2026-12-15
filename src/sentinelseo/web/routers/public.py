"""Public API routes (moved from api.py, WS2)."""
from typing import Any

from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import APIRouter, BackgroundTasks, Request

from sentinelseo.db.models import (
    Client,
    Crawl,
)
from sentinelseo.db.session import (
    SessionLocal,
    set_current_owner,
)
from sentinelseo.web.core import (
    _crawl_health,
    _crawl_owner,
    _normalize_target,
    _preset_for,
    _prune_public_crawls,
    _public_client,
    _require_crawl_authz,
    _resolve_public_config,
    active_tasks,
    api_do_audit,
)

router = APIRouter()


@router.post("/api/public/audit")
async def start_public_audit(
    data: dict[str, Any], background_tasks: BackgroundTasks, request: Request
) -> dict[str, Any]:
    """Read-only deep audit of any URL — the public-window entry point. No
    WordPress connection required (this path performs no fixes), so the per-client
    audit gate doesn't apply — but a crawl is a crawl, so the same signed
    authorization + quota gate does."""
    claims = _require_crawl_authz(request)
    owner = _crawl_owner(claims)
    set_current_owner(owner)
    target = _normalize_target(str(data.get("url", "")))

    from sentinelseo.detect import detect_stack

    # Respect a stack the caller already chose in the customize panel; otherwise
    # fingerprint it now so the preset is applied automatically.
    stack = (data.get("stack") or "").strip()
    subcategory = (data.get("subcategory") or "").strip()
    detection: dict[str, Any]
    if stack:
        detection = {"stack": stack, "subcategory": subcategory, "confidence": 1.0}
    else:
        det = await detect_stack(target)
        stack, subcategory = det.stack, det.subcategory
        detection = det.to_dict()
    preset = _preset_for(stack, subcategory)
    config = _resolve_public_config(data, preset)
    # Persist the detected stack on the crawl: the agent fix prompts are rendered
    # per-platform, so a lost stack silently downgrades every prompt to generic
    # advice ("edit robots.txt") that is wrong on most frameworks.
    config["stack"] = stack
    config["subcategory"] = subcategory

    db = SessionLocal()
    public = _public_client(db)
    crawl_record = Crawl(
        client_id=public.id, target_url=target, config=config,
    )
    db.add(crawl_record)
    db.commit()
    db.refresh(crawl_record)
    crawl_id = crawl_record.id
    # Retention: the public window keeps only the latest audit. Drop older public
    # crawls now so the window always resolves to exactly this one.
    _prune_public_crawls(db, keep_id=crawl_id)
    db.commit()
    db.close()

    active_tasks[crawl_id] = {"status": "Starting...", "progress": 0}
    background_tasks.add_task(api_do_audit, crawl_id, target, config, owner)
    return {
        "crawl_id": crawl_id,
        "url": target,
        "detection": detection,
        "preset": {k: preset[k] for k in ("stack", "label", "subcategory_label")},
    }


@router.get("/api/public/latest")
def public_latest() -> dict[str, Any]:
    """The most recent public-window audit (retention keeps only one). Lets the UI
    restore the last read-only audit after the user navigates away or restarts.
    Returns ``{"crawl_id": null}`` when there's none."""
    db = SessionLocal()
    try:
        # Read-only: don't create the hidden public client just to check (that's a
        # get-or-create). No public client → no public audits yet.
        public = db.query(Client).filter(Client.is_public.is_(True)).first()
        crawl = (db.query(Crawl).filter(Crawl.client_id == public.id)
                 .order_by(Crawl.id.desc()).first()) if public else None
        if not crawl:
            return {"crawl_id": None}
        from urllib.parse import urlparse
        target = crawl.target_url or ""
        host = target
        try:
            host = urlparse(target).hostname or target
        except Exception:
            pass
        task = active_tasks.get(crawl.id)
        # "Ready" once it has produced pages; while a task is live and empty it's
        # still crawling. A finished crawl has no live task entry.
        running = bool(task) and (crawl.url_count or 0) == 0
        return {
            "crawl_id": crawl.id,
            "url": target,
            "host": host,
            "url_count": crawl.url_count or 0,
            "health_score": None if running else _crawl_health(db, crawl.id),
            "started_at": crawl.started_at.isoformat() if crawl.started_at else None,
            "running": running,
        }
    finally:
        db.close()
