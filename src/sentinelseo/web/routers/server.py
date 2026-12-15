"""Server-mode remote API: login, tokens, queued crawls and job status (WS10)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from sentinelseo.db.session import SessionLocal
from sentinelseo.server import auth
from sentinelseo.server.alerts import AlertError, send_telegram
from sentinelseo.server.auth import ApiToken
from sentinelseo.server.jobs import queue
from sentinelseo.server.security import (
    allow_local_targets,
    server_mode,
    validate_target,
)

router = APIRouter()


@router.get("/api/server/status")
def server_status() -> dict[str, Any]:
    return {
        "server_mode": server_mode(),
        "allow_local_targets": allow_local_targets(),
        "job_concurrency": queue._concurrency,
        "https_guidance": (
            "Put Scrawly behind HTTPS (reverse proxy) before exposing it beyond "
            "localhost; set SCRAWLY_ALLOWED_HOSTS and use a bearer token."
        ),
    }


@router.post("/api/server/login")
def login(data: dict[str, Any]) -> dict[str, Any]:
    db = SessionLocal()
    try:
        user = auth.authenticate(db, str(data.get("username") or ""), str(data.get("password") or ""))
        if user is None:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        token = auth.create_token(db, name=str(data.get("name") or "login"))
        return {"access_token": token, "token_type": "bearer", "user": user.username}
    finally:
        db.close()


@router.post("/api/server/tokens")
def issue_token(data: dict[str, Any]) -> dict[str, Any]:
    db = SessionLocal()
    try:
        name = str(data.get("name") or "token")
        token = auth.create_token(db, name=name, scopes=str(data.get("scopes") or "read,write"))
        return {"access_token": token, "token_type": "bearer", "name": name}
    finally:
        db.close()


@router.get("/api/server/tokens")
def list_tokens() -> dict[str, Any]:
    db = SessionLocal()
    try:
        tokens = db.query(ApiToken).all()
        return {"tokens": [
            {"id": t.id, "name": t.name, "scopes": t.scopes, "created_at": t.created_at}
            for t in tokens
        ]}
    finally:
        db.close()


@router.post("/api/server/crawl")
def enqueue_crawl(data: dict[str, Any]) -> dict[str, Any]:
    url = str(data.get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="url is required")
    try:
        validate_target(url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    limits: dict[str, Any] = {}
    for key, cap in (("max_pages", 2000), ("timeout_s", 86400)):
        if key in data:
            limits[key] = max(1, min(int(data[key]), cap))
    job_id = queue.submit(url, config=dict(data.get("config") or {}), limits=limits)
    return {"job_id": job_id, "status": "queued", "url": url}


@router.get("/api/server/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    job = queue.status(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/api/server/jobs")
def job_list(limit: int = 50) -> dict[str, Any]:
    return {"jobs": queue.list(limit)}


@router.post("/api/alerts/telegram")
def send_telegram_alert(data: dict[str, Any]) -> dict[str, Any]:
    """Send a short alert through a user-supplied Telegram bot (WS7/WS11)."""
    from sentinelseo.net import offline_mode

    if offline_mode():
        raise HTTPException(status_code=503, detail="Alerts are disabled in offline mode.")
    try:
        result = send_telegram(
            str(data.get("bot_token") or ""),
            str(data.get("chat_id") or ""),
            str(data.get("message") or ""),
        )
    except AlertError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"status": "sent", "message_id": (result.get("result") or {}).get("message_id")}
