"""WS3 tests: multi-provider router with mocked HTTP (respx)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from cryptography.fernet import Fernet

from sentinelseo.ai import features, router

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
LOCAL_URL = "http://127.0.0.1:11434/v1/chat/completions"


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCRAWLY_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SCRAWLY_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.delenv("SCRAWLY_AI_PROXY", raising=False)


def _cfg(**overrides: Any) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "providers": [
            {"id": "main", "kind": "anthropic", "base_url": "https://api.anthropic.com",
             "api_key_ref": "main", "models": {"fast": "claude-fast", "strong": "claude-strong"}},
            {"id": "alt", "kind": "openai", "base_url": "https://api.openai.com/v1",
             "api_key_ref": "alt", "models": {"fast": "gpt-fast", "strong": "gpt-strong"}},
            {"id": "local", "kind": "openai", "base_url": "http://127.0.0.1:11434/v1",
             "api_key_ref": "", "models": {"fast": "llama3", "strong": "llama3"}},
        ],
        "routing": {
            "analysis": {"provider": "main", "tier": "strong", "fallback": ["alt", "local"]},
            "chat": {"provider": "alt", "tier": "strong", "fallback": ["main"]},
        },
        "limits": {"monthly_budget_usd": 0, "per_request_max_tokens": 500},
        "language": "auto",
        "pricing": {"main/claude-strong": {"input_per_1m": 10, "output_per_1m": 30}},
        "proxy": "",
        "timeouts": {"analysis": 5},
        "keys": {"main": "sk-ant-secret-12345", "alt": "sk-openai-secret-67890"},
    }
    cfg.update(overrides)
    return cfg


def _anthropic_ok(text: str = "hello", in_tok: int = 1000, out_tok: int = 500) -> httpx.Response:
    return httpx.Response(200, json={
        "content": [{"type": "text", "text": text}],
        "usage": {"input_tokens": in_tok, "output_tokens": out_tok},
    })


def _openai_ok(text: str = "hello", in_tok: int = 10, out_tok: int = 5) -> httpx.Response:
    return httpx.Response(200, json={
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": in_tok, "completion_tokens": out_tok},
    })


# --- defaults & storage -------------------------------------------------------
def test_presets_have_base_urls_only() -> None:
    expected = {"anthropic", "openai", "gemini", "deepseek", "openrouter", "glm", "ollama", "lmstudio", "custom"}
    assert expected <= set(router.PROVIDER_PRESETS)
    for name, preset in router.PROVIDER_PRESETS.items():
        assert "model" not in preset, name
        assert set(preset) == {"kind", "base_url"}, name
    cfg = router.default_config()
    for prov in cfg["providers"]:
        assert prov["models"] == {"fast": "", "strong": ""}
    assert "gemini" in router.PROVIDER_PRESETS
    assert "127.0.0.1" in router.PROVIDER_PRESETS["ollama"]["base_url"]


def test_config_is_encrypted_and_public_config_redacts_keys() -> None:
    cfg = _cfg()
    router.save_config(cfg)
    raw = router._config_path().read_bytes()
    assert b"sk-ant-secret-12345" not in raw
    assert b"sk-openai-secret-67890" not in raw
    loaded = router.load_config()
    assert loaded["keys"]["main"] == "sk-ant-secret-12345"
    public = router.public_config(loaded)
    text = json.dumps(public)
    assert "sk-ant-secret-12345" not in text
    assert "sk-openai-secret-67890" not in text
    assert "keys" not in public
    assert all(p["has_key"] is True for p in public["providers"][:2])
    assert public["providers"][2]["has_key"] is False


def test_redact_masks_keys_and_bearer_tokens() -> None:
    cfg = _cfg()
    text = "failed with key sk-ant-secret-12345 and Authorization: Bearer abcdefghijklmnop"
    redacted = router.redact(text, cfg)
    assert "sk-ant-secret-12345" not in redacted
    assert "abcdefghijklmnop" not in redacted
    assert "***" in redacted


# --- retry & fallback ---------------------------------------------------------
@respx.mock
def test_retry_then_success() -> None:
    route = respx.post(ANTHROPIC_URL).mock(side_effect=[
        httpx.Response(500, json={"error": {"message": "temporary"}}),
        _anthropic_ok("recovered"),
    ])
    res = router.complete_with_meta("analysis", "sys", "hi", cfg=_cfg())
    assert res.text == "recovered"
    assert res.provider_id == "main"
    assert res.model == "claude-strong"
    assert route.call_count == 2
    assert res.attempts == []


@respx.mock
def test_fallback_order_on_failure() -> None:
    main = respx.post(ANTHROPIC_URL).mock(return_value=httpx.Response(401, json={"error": {"message": "bad key sk-ant-secret-12345"}}))
    alt = respx.post(OPENAI_URL).mock(return_value=_openai_ok("from alt"))
    res = router.complete_with_meta("analysis", "sys", "hi", cfg=_cfg())
    assert res.text == "from alt"
    assert res.provider_id == "alt"
    assert res.fallback_from == "main"
    assert main.call_count == 1  # 401 is not retried
    assert alt.call_count == 1
    assert res.attempts and res.attempts[0]["provider"] == "main"
    assert "sk-ant-secret-12345" not in res.attempts[0]["error"]


@respx.mock
def test_fallback_to_local_when_key_providers_down() -> None:
    respx.post(ANTHROPIC_URL).mock(return_value=httpx.Response(503))
    respx.post(OPENAI_URL).mock(return_value=httpx.Response(500))
    local = respx.post(LOCAL_URL).mock(return_value=_openai_ok("local answer"))
    res = router.complete_with_meta("analysis", "sys", "hi", cfg=_cfg())
    assert res.text == "local answer"
    assert res.provider_id == "local"
    assert res.fallback_from == "main"
    assert local.call_count == 1


@respx.mock
def test_all_providers_fail_raises_redacted_error() -> None:
    respx.post(ANTHROPIC_URL).mock(return_value=httpx.Response(401, json={"error": {"message": "key sk-ant-secret-12345 rejected"}}))
    respx.post(OPENAI_URL).mock(return_value=httpx.Response(401, json={"error": {"message": "bad"}}))
    respx.post(LOCAL_URL).mock(return_value=httpx.Response(500))
    with pytest.raises(router.RouterError) as err:
        router.complete_with_meta("analysis", "sys", "hi", cfg=_cfg())
    assert "sk-ant-secret-12345" not in str(err.value)
    assert "main" in str(err.value) and "local" in str(err.value)


# --- budget & cost ------------------------------------------------------------
@respx.mock
def test_budget_block_prevents_http_call() -> None:
    route = respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok())
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    router._spend_path().write_text(json.dumps({"month": month, "usd": 2.0}), encoding="utf-8")
    cfg = _cfg(limits={"monthly_budget_usd": 1.0, "per_request_max_tokens": 500})
    with pytest.raises(router.BudgetExceeded):
        router.complete_with_meta("analysis", "sys", "hi", cfg=cfg)
    assert route.call_count == 0


@respx.mock
def test_cost_recorded_from_usage_and_pricing() -> None:
    respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok("ok", in_tok=1000, out_tok=500))
    res = router.complete_with_meta("analysis", "sys", "hi", cfg=_cfg())
    assert res.input_tokens == 1000 and res.output_tokens == 500
    assert res.cost_usd == pytest.approx((1000 * 10 + 500 * 30) / 1_000_000)
    assert router.spent_this_month() == pytest.approx(res.cost_usd)


# --- structured output --------------------------------------------------------
def test_extract_json_and_schema_validation() -> None:
    assert router.extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert router.extract_json('Here: {"a": [1, 2]} done') == {"a": [1, 2]}
    schema = {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer"}}, "additionalProperties": False}
    assert router.validate_json_schema({"a": 1}, schema) == []
    assert router.validate_json_schema({"a": "x"}, schema)
    assert router.validate_json_schema({"b": 1}, schema)
    assert router.validate_json_schema({"a": 1, "c": 2}, schema)


@respx.mock
def test_structured_output_repair_once() -> None:
    route = respx.post(ANTHROPIC_URL).mock(side_effect=[
        _anthropic_ok('{"answer": "not an integer"}'),
        _anthropic_ok('{"answer": 42}'),
    ])
    schema = {"type": "object", "required": ["answer"], "properties": {"answer": {"type": "integer"}}}
    data, result = router.complete_json("analysis", "sys", "question", schema, cfg=_cfg())
    assert data == {"answer": 42}
    assert route.call_count == 2
    assert result.provider_id == "main"
    repair_body = json.loads(route.calls[1].request.content)
    assert "not valid" in json.dumps(repair_body)


@respx.mock
def test_structured_output_fails_after_one_repair() -> None:
    respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok("not json at all"))
    schema = {"type": "object", "required": ["answer"]}
    with pytest.raises(router.StructuredOutputError):
        router.complete_json("analysis", "sys", "question", schema, cfg=_cfg())


# --- language -----------------------------------------------------------------
def test_language_resolution_and_prompt_injection() -> None:
    assert router.resolve_language("auto", "fa-IR") == "fa"
    assert router.resolve_language("auto", "en-US") == "en"
    assert router.resolve_language("fa", "en") == "fa"
    assert "Persian" in router.with_language("sys", "fa")
    assert "Persian" not in router.with_language("sys", "en")


@respx.mock
def test_complete_sends_language_instruction() -> None:
    route = respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok("سلام"))
    router.complete_with_meta("analysis", "sys", "hi", cfg=_cfg(), language="fa")
    body = json.loads(route.calls[0].request.content)
    assert "Persian" in body["system"]


def test_prompt_templates_load_with_variables() -> None:
    text = router.load_prompt("summary", digest="AUDIT-DIGEST")
    assert "AUDIT-DIGEST" in text and "$digest" not in text
    assert router.load_prompt("chat", digest="D").strip()


# --- streaming ----------------------------------------------------------------
@respx.mock
def test_stream_fallback_visible() -> None:
    respx.post(ANTHROPIC_URL).mock(return_value=httpx.Response(500))
    sse = (
        'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"lo"}}]}\n\n'
        "data: [DONE]\n\n"
    )
    respx.post(OPENAI_URL).mock(return_value=httpx.Response(200, text=sse))
    chunks = list(router.stream("analysis", "sys", [{"role": "user", "content": "hi"}], cfg=_cfg()))
    assert "".join(chunks) == "Hello"
    trace = router.last_stream_trace()
    assert trace.provider_id == "alt"
    assert trace.fallback_from == "main"


# --- connection test ----------------------------------------------------------
@respx.mock
def test_connection_ok_and_unknown() -> None:
    respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok("OK", 3, 1))
    res = router.test_connection("main", cfg=_cfg())
    assert res["ok"] is True and res["provider"] == "main"
    assert "sk-ant-secret-12345" not in json.dumps(res)
    missing = router.test_connection("nope", cfg=_cfg())
    assert missing["ok"] is False


# --- tool calling -------------------------------------------------------------
@respx.mock
def test_tool_calling_loop() -> None:
    tool_call = {
        "choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "list_crawls", "arguments": '{"limit": 2}'}},
        ]}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }
    final = {"choices": [{"message": {"role": "assistant", "content": "Two crawls found."}}],
             "usage": {"prompt_tokens": 20, "completion_tokens": 6}}
    route = respx.post(OPENAI_URL).mock(side_effect=[httpx.Response(200, json=tool_call), httpx.Response(200, json=final)])
    calls: list[tuple[str, dict[str, Any]]] = []

    def executor(name: str, args: dict[str, Any]) -> Any:
        calls.append((name, args))
        return {"crawls": [1, 2]}

    res = router.complete_with_tools(
        "chat", "sys", [{"role": "user", "content": "list crawls"}],
        features.read_tool_specs(), executor, cfg=_cfg(),
    )
    assert res.text == "Two crawls found."
    assert calls == [("list_crawls", {"limit": 2})]
    assert res.tool_calls and res.tool_calls[0]["tool"] == "list_crawls"
    assert route.call_count == 2


# --- offline features ---------------------------------------------------------
def test_topic_clusters_lexical_offline() -> None:
    pages = [
        {"url": "https://e.com/a", "title": "Technical SEO audit guide", "summary": "technical seo audit checklist"},
        {"url": "https://e.com/b", "title": "Technical SEO audit checklist", "summary": "technical seo audit checklist guide"},
        {"url": "https://e.com/c", "title": "Best coffee recipes", "summary": "espresso coffee brewing recipes"},
    ]
    out = features.topic_clusters(pages, threshold=0.4)
    assert out["method"] == "lexical"
    clusters = {tuple(sorted(c["urls"])) for c in out["clusters"]}
    assert ("https://e.com/a", "https://e.com/b") in clusters
    assert any(p["a"] in ("https://e.com/a", "https://e.com/b") for p in out["cannibalization"])


@respx.mock
def test_summarize_digest_structured() -> None:
    payload = {
        "summary": "Site is mostly healthy.",
        "top_fixes": [{"title": "Fix titles", "why": "Click-through rate"}],
        "working_well": "Fast pages",
    }
    respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok(json.dumps(payload)))
    out = features.summarize_digest("Health: 80", language="en", cfg=_cfg())
    assert out["summary"] == "Site is mostly healthy."
    assert out["suggestion_only"] is True
    assert out["meta"]["provider"] == "main"
