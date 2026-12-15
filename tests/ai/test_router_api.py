"""WS3 API tests: encrypted router config, connection test and offline topics."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from sentinelseo.web.api import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCRAWLY_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SCRAWLY_ENCRYPTION_KEY", Fernet.generate_key().decode())


def test_router_config_roundtrip_never_echoes_keys() -> None:
    payload: dict[str, Any] = {
        "providers": [
            {"id": "main", "kind": "anthropic", "base_url": "https://api.anthropic.com",
             "api_key_ref": "main", "models": {"fast": "m-fast", "strong": "m-strong"},
             "api_key": "sk-ant-very-secret"},
        ],
        "routing": {"chat": {"provider": "main", "tier": "fast", "fallback": []}},
        "limits": {"monthly_budget_usd": 5, "per_request_max_tokens": 800},
        "language": "fa",
    }
    r = client.put("/api/ai/router/config", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert "sk-ant-very-secret" not in json.dumps(body)
    assert body["providers"][0]["has_key"] is True
    assert body["language"] == "fa"
    assert "keys" not in body
    # Blank api_key on a later save preserves the stored secret.
    r2 = client.put("/api/ai/router/config", json={"providers": [
        {"id": "main", "kind": "anthropic", "base_url": "https://api.anthropic.com",
         "api_key_ref": "main", "models": {"fast": "m-fast", "strong": "m-strong"}, "api_key": ""},
    ]})
    assert r2.json()["providers"][0]["has_key"] is True
    cfg = client.get("/api/ai/router/config").json()
    assert "presets" in cfg and "gemini" in cfg["presets"]
    assert "sk-ant-very-secret" not in json.dumps(cfg)


@respx.mock
def test_router_test_endpoint() -> None:
    client.put("/api/ai/router/config", json={"providers": [
        {"id": "main", "kind": "openai", "base_url": "https://api.openai.com/v1",
         "api_key_ref": "main", "models": {"fast": "gpt-x", "strong": "gpt-x"}, "api_key": "sk-key-123456"},
    ]})
    respx.post("https://api.openai.com/v1/chat/completions").mock(return_value=httpx.Response(200, json={
        "choices": [{"message": {"content": "OK"}}], "usage": {"prompt_tokens": 2, "completion_tokens": 1},
    }))
    r = client.post("/api/ai/router/test", json={"provider_id": "main"})
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert "sk-key-123456" not in r.text


def test_topics_endpoint_works_offline() -> None:
    r = client.post("/api/ai/topics", json={"pages": [
        {"url": "https://e.com/a", "title": "SEO audit checklist"},
        {"url": "https://e.com/b", "title": "SEO audit checklist guide"},
    ]})
    assert r.status_code == 200
    body = r.json()
    assert body["method"] == "lexical"
    assert body["clusters"][0]["size"] == 2
