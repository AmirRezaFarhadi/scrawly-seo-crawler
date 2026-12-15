"""WS10: server mode, SSRF guard, tokens, rate limits and the job queue."""
from __future__ import annotations

import socket
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from sentinelseo.db.session import SessionLocal
from sentinelseo.server import auth, security
from sentinelseo.server.auth import ApiToken, ServerUser
from sentinelseo.server.jobs import JobQueue
from sentinelseo.web.api import app

ROOT = Path(__file__).resolve().parents[2]


def _dns(monkeypatch: pytest.MonkeyPatch, ip: str) -> list[int]:
    calls: list[int] = []

    def fake_getaddrinfo(host: str, port: Any, *a: Any, **kw: Any) -> list[Any]:
        calls.append(1)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, int(port or 80)))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    return calls


def test_ssrf_guard_rejects_private_and_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAWLY_ALLOW_LOCAL_TARGETS", raising=False)
    for url in (
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8080/",
        "http://10.0.0.5/",
        "file:///etc/passwd",
        "ftp://example.com/x",
    ):
        with pytest.raises(security.SSRFError):
            security.validate_target(url)

    calls = _dns(monkeypatch, "127.0.0.1")
    with pytest.raises(security.SSRFError):
        security.validate_target("http://rebind.example/")
    assert len(calls) == 1  # DNS resolved once, then rejected

    _dns(monkeypatch, "93.184.216.34")
    good = security.validate_target("https://public.example/path")
    assert good.address == "93.184.216.34" and good.host == "public.example"

    _dns(monkeypatch, "127.0.0.1")
    assert security.validate_target("http://localhost:8000/", allow_local=True).address == "127.0.0.1"
    monkeypatch.setenv("SCRAWLY_SERVER_MODE", "1")
    assert security.validate_target("http://localhost:8000/", allow_local=True).address == "127.0.0.1"
    monkeypatch.delenv("SCRAWLY_SERVER_MODE", raising=False)


def test_redirect_hook_rechecks_destination(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCRAWLY_SERVER_MODE", "1")
    hooks = security.client_kwargs()["event_hooks"]
    assert hooks["request"] and hooks["response"]
    request = httpx.Request("GET", "https://public.example/")
    response = httpx.Response(
        302, headers={"location": "http://169.254.169.254/latest/"}, request=request
    )
    with pytest.raises(security.SSRFError):
        hooks["response"][0](response)
    assert security.client_kwargs()["event_hooks"]  # server mode adds hooks
    monkeypatch.delenv("SCRAWLY_SERVER_MODE", raising=False)


def test_auth_tokens_hashing_and_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    hashed = auth.hash_password("correct horse")
    assert auth.verify_password(hashed, "correct horse")
    assert not auth.verify_password(hashed, "wrong")
    db = SessionLocal()
    try:
        token = auth.create_token(db, "test-token")
        record = auth.token_record(db, token)
        assert record is not None and record.name == "test-token"
        assert auth.token_record(db, "short") is None
        db.query(ApiToken).filter(ApiToken.name == "test-token").delete()
        db.commit()
    finally:
        db.close()
    assert auth.rate_limited("test-window", limit=1, window=60) is False
    assert auth.rate_limited("test-window", limit=1, window=60) is True


def test_server_api_login_token_and_ssrf_rejection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCRAWLY_ADMIN_USER", "admin")
    monkeypatch.setenv("SCRAWLY_ADMIN_PASSWORD", "a-strong-password")
    monkeypatch.setenv("SCRAWLY_SERVER_MODE", "1")
    client = TestClient(app)
    assert client.get("/api/clients").status_code == 401
    r = client.post("/api/server/login", json={"username": "admin", "password": "a-strong-password"})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/clients", headers=headers).status_code == 200
    assert client.post(
        "/api/server/crawl", headers=headers,
        json={"url": "http://169.254.169.254/"},
    ).status_code == 400
    assert client.get("/api/server/status").status_code == 200  # public status
    db = SessionLocal()
    try:
        db.query(ApiToken).delete()
        db.query(ServerUser).delete()
        db.commit()
    finally:
        db.close()
    monkeypatch.delenv("SCRAWLY_SERVER_MODE", raising=False)


def test_job_queue_limits_and_status(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake_audit(crawl_id: int, url: str, config: dict[str, Any], owner: str = "") -> None:
        return None

    monkeypatch.setattr("sentinelseo.web.core.do_audit", _fake_audit)
    queue = JobQueue(concurrency=1)
    job_id = queue.submit(
        "https://public.example/",
        config={"js_render": False},
        limits={"max_pages": 7, "timeout_s": 30},
    )
    status = queue.status(job_id)
    assert status is not None and status["job_id"] == job_id
    assert status["limits"]["max_pages"] == 7
    for _ in range(100):
        status = queue.status(job_id)
        assert status is not None
        if status["status"] in ("complete", "failed"):
            break
        import time

        time.sleep(0.05)
    assert status["status"] == "complete", status
    assert status["crawl_id"]
    assert any(j["job_id"] == job_id for j in queue.list())
    assert queue.status("missing") is None

    db = SessionLocal()
    try:
        from sentinelseo.db.models import Client, Crawl

        db.query(Crawl).filter(Crawl.id == status["crawl_id"]).delete()
        db.query(Client).filter(Client.base_url == "https://public.example/").delete()
        db.commit()
    finally:
        db.close()


def test_database_url_is_configurable() -> None:
    session = (ROOT / "src" / "sentinelseo" / "db" / "session.py").read_text(encoding="utf-8")
    assert "DATABASE_URL" in session and "postgresql" in session
