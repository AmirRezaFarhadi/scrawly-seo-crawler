"""Multi-provider AI router: per-task routing, retries, fallback, budgets.

Replaces direct calls to provider.ai_complete/ai_stream for new code while the
old functions keep their signatures. Configuration is stored encrypted and is
never echoed back with secrets.

Config shape (stored encrypted):
{
  "providers": [{"id", "kind", "base_url", "api_key_ref", "models": {"fast", "strong"}}],
  "routing": {task: {"provider", "tier", "fallback": [...]}},
  "limits": {"monthly_budget_usd": 0, "per_request_max_tokens": 1500},
  "language": "auto",
  "pricing": {model_or_provider: {"input_per_1m": 0, "output_per_1m": 0}},
  "proxy": "",
  "timeouts": {task: seconds}
}
API keys live under the "keys" mapping ({ref: secret}) inside the same encrypted
blob and are redacted from logs, errors and public config.
"""
from __future__ import annotations

import json
import logging
import os
import re
import string
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

import httpx
from tenacity import (
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from sentinelseo.ai.provider import AIProviderError

log = logging.getLogger(__name__)


class RouterError(RuntimeError):
    """All providers in the route failed. The message is redacted and safe."""


class BudgetExceeded(RouterError):
    """The monthly AI budget is used up; the call was blocked before sending."""


class StructuredOutputError(RouterError):
    """The model did not return JSON matching the requested schema."""


class _ProviderHTTPError(AIProviderError):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


# Presets ship base URLs only. Model names are intentionally empty: the user
# types the model they have access to.
PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "anthropic": {"kind": "anthropic", "base_url": "https://api.anthropic.com"},
    "openai": {"kind": "openai", "base_url": "https://api.openai.com/v1"},
    "gemini": {"kind": "openai", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai"},
    "deepseek": {"kind": "openai", "base_url": "https://api.deepseek.com"},
    "openrouter": {"kind": "openai", "base_url": "https://openrouter.ai/api/v1"},
    "glm": {"kind": "openai", "base_url": "https://open.bigmodel.cn/api/paas/v4"},
    "ollama": {"kind": "openai", "base_url": "http://127.0.0.1:11434/v1"},
    "lmstudio": {"kind": "openai", "base_url": "http://127.0.0.1:1234/v1"},
    "custom": {"kind": "openai", "base_url": ""},
}

DEFAULT_TASKS = (
    "meta_rewrite", "alt_text", "analysis", "chat",
    "summary", "fix_plan", "content_review", "schema_suggest",
    "link_suggestions",
)

DEFAULT_TIMEOUT_S = 45.0
MAX_ATTEMPTS = 3


def default_config() -> dict[str, Any]:
    """Shipped defaults: providers with empty model names and no keys."""
    providers = [
        {"id": "main", "kind": "anthropic", "base_url": PROVIDER_PRESETS["anthropic"]["base_url"],
         "api_key_ref": "main", "models": {"fast": "", "strong": ""}},
        {"id": "alt", "kind": "openai", "base_url": PROVIDER_PRESETS["openai"]["base_url"],
         "api_key_ref": "alt", "models": {"fast": "", "strong": ""}},
        {"id": "local", "kind": "openai", "base_url": PROVIDER_PRESETS["ollama"]["base_url"],
         "api_key_ref": "", "models": {"fast": "", "strong": ""}},
    ]
    routing = {
        "meta_rewrite": {"provider": "main", "tier": "fast", "fallback": ["alt", "local"]},
        "alt_text": {"provider": "alt", "tier": "fast", "fallback": ["main"]},
        "analysis": {"provider": "main", "tier": "strong", "fallback": ["alt"]},
        "chat": {"provider": "main", "tier": "strong", "fallback": ["alt", "local"]},
    }
    return {
        "providers": providers,
        "routing": routing,
        "limits": {"monthly_budget_usd": 0, "per_request_max_tokens": 1500},
        "language": "auto",
        "pricing": {},
        "proxy": "",
        "timeouts": {},
        "keys": {},
    }


# ---------------------------------------------------------------------------
# Storage (encrypted)
# ---------------------------------------------------------------------------

def _data_dir() -> Path:
    raw = (os.getenv("SCRAWLY_DATA_DIR") or "").strip()
    if raw:
        return Path(raw)
    return Path(__file__).resolve().parents[3]


def _config_path() -> Path:
    return _data_dir() / "ai_router.enc"


def _spend_path() -> Path:
    return _data_dir() / "ai_spend.json"


def _fernet() -> Any:
    from cryptography.fernet import Fernet

    key = (os.getenv("SCRAWLY_ENCRYPTION_KEY") or "").strip()
    if not key:
        key_file = _data_dir() / "ai_router.key"
        if key_file.exists():
            key = key_file.read_text(encoding="utf-8").strip()
        else:
            key = Fernet.generate_key().decode()
            key_file.parent.mkdir(parents=True, exist_ok=True)
            key_file.write_text(key, encoding="utf-8")
            try:
                os.chmod(key_file, 0o600)
            except OSError:
                pass
    return Fernet(key.encode())


def load_config() -> dict[str, Any]:
    path = _config_path()
    if not path.exists():
        return default_config()
    try:
        raw = _fernet().decrypt(path.read_bytes()).decode("utf-8")
        data = json.loads(raw)
    except Exception:  # noqa: BLE001 - unreadable config falls back to defaults
        return default_config()
    if not isinstance(data, dict):
        return default_config()
    base = default_config()
    base.update(data)
    base.setdefault("keys", {})
    base.setdefault("pricing", {})
    base.setdefault("timeouts", {})
    base.setdefault("proxy", "")
    return base


def save_config(cfg: dict[str, Any]) -> None:
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    blob = _fernet().encrypt(json.dumps(cfg, ensure_ascii=False).encode("utf-8"))
    path.write_bytes(blob)


def public_config(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Config safe to return over HTTP: keys stripped, has_key flags added."""
    c = cfg if cfg is not None else load_config()
    keys = c.get("keys") or {}
    providers = []
    for p in c.get("providers") or []:
        if not isinstance(p, dict):
            continue
        item = {k: v for k, v in p.items() if k != "keys"}
        ref = str(item.get("api_key_ref") or "")
        item["has_key"] = bool(ref and keys.get(ref))
        providers.append(item)
    return {
        "providers": providers,
        "routing": c.get("routing") or {},
        "limits": c.get("limits") or {},
        "language": c.get("language") or "auto",
        "pricing": c.get("pricing") or {},
        "proxy": c.get("proxy") or "",
        "timeouts": c.get("timeouts") or {},
        "presets": PROVIDER_PRESETS,
        "tasks": sorted(set(DEFAULT_TASKS) | set((c.get("routing") or {}).keys())),
    }


def redact(text: str, cfg: dict[str, Any] | None = None) -> str:
    """Replace every configured API key in `text` with ***."""
    c = cfg if cfg is not None else load_config()
    out = str(text)
    for secret in (c.get("keys") or {}).values():
        s = str(secret or "").strip()
        if len(s) >= 4:
            out = out.replace(s, "***")
    out = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}", r"\1***", out)
    out = re.sub(r"(?i)(x-api-key[\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9._\-]{8,}", r"\1***", out)
    return out


# ---------------------------------------------------------------------------
# Budget & pricing
# ---------------------------------------------------------------------------

def _month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _load_spend() -> dict[str, Any]:
    path = _spend_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("month") == _month_key():
            return data
    except Exception:  # noqa: BLE001
        pass
    return {"month": _month_key(), "usd": 0.0}


def spent_this_month() -> float:
    return float(_load_spend().get("usd", 0.0) or 0.0)


def record_spend(amount: float) -> None:
    if amount <= 0:
        return
    data = _load_spend()
    data["usd"] = round(float(data.get("usd", 0.0)) + float(amount), 8)
    path = _spend_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def check_budget(cfg: dict[str, Any]) -> None:
    budget = float(((cfg.get("limits") or {}).get("monthly_budget_usd") or 0) or 0)
    if budget > 0 and spent_this_month() >= budget:
        raise BudgetExceeded(
            f"Monthly AI budget of ${budget:.2f} is used up (spent ${spent_this_month():.2f})."
        )


def price_for(cfg: dict[str, Any], provider_id: str, model: str) -> tuple[float, float]:
    """(input_per_1m, output_per_1m) from the user-editable pricing table."""
    pricing = cfg.get("pricing") or {}
    for key in (f"{provider_id}/{model}", model, provider_id):
        entry = pricing.get(key)
        if isinstance(entry, dict):
            return float(entry.get("input_per_1m") or 0), float(entry.get("output_per_1m") or 0)
        if isinstance(entry, (int, float)):
            return float(entry), float(entry)
    return 0.0, 0.0


def cost_usd(cfg: dict[str, Any], provider_id: str, model: str, input_tokens: int, output_tokens: int) -> float:
    p_in, p_out = price_for(cfg, provider_id, model)
    return round((input_tokens * p_in + output_tokens * p_out) / 1_000_000, 8)


def count_tokens(text: str) -> int:
    """Rough token estimate used when a provider omits usage fields."""
    return max(1, (len(text or "") + 3) // 4)


# ---------------------------------------------------------------------------
# Language & prompts
# ---------------------------------------------------------------------------

def resolve_language(language: str | None, html_lang: str | None = None) -> str:
    lang = (language or "auto").strip().lower()
    if lang in ("fa", "en"):
        return lang
    page = (html_lang or "").strip().lower()
    if page.startswith("fa") or page.startswith("pe"):
        return "fa"
    return "en"


def with_language(system: str, language: str | None) -> str:
    lang = resolve_language(language)
    if lang == "fa":
        return system.rstrip() + "\n\nWrite your answer in Persian (فارسی)."
    return system


def load_prompt(name: str, version: str = "v1", **variables: Any) -> str:
    """Load a versioned prompt template from ai/prompts/{name}_{version}.md."""
    base = Path(__file__).resolve().parent / "prompts"
    path = base / f"{name}_{version}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path.name}")
    template = string.Template(path.read_text(encoding="utf-8"))
    return template.safe_substitute(**variables)


# ---------------------------------------------------------------------------
# Provider calls
# ---------------------------------------------------------------------------

def _provider_headers(provider: dict[str, Any], key: str) -> dict[str, str]:
    kind = str(provider.get("kind") or "openai")
    if kind == "anthropic":
        headers = {"anthropic-version": "2023-06-01", "content-type": "application/json"}
        if key:
            headers["x-api-key"] = key
        return headers
    headers = {"content-type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _endpoint(provider: dict[str, Any]) -> str:
    base = str(provider.get("base_url") or "").strip().rstrip("/")
    kind = str(provider.get("kind") or "openai")
    if kind == "anthropic":
        return f"{base}/v1/messages" if not base.endswith("/v1") else f"{base}/messages"
    return f"{base}/chat/completions"


def _parse_provider_error(resp: httpx.Response, cfg: dict[str, Any]) -> _ProviderHTTPError:
    msg: Any = ""
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            msg = (err.get("message") if isinstance(err, dict) else err) or data.get("message") or ""
    except Exception:  # noqa: BLE001
        msg = ""
    text = f"The AI provider returned an error ({resp.status_code})"
    if msg:
        text += f": {redact(str(msg), cfg)[:200]}"
    return _ProviderHTTPError(text, resp.status_code)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, _ProviderHTTPError):
        return exc.status_code in (408, 409, 425, 429, 500, 502, 503, 504)
    return False


def _http_kwargs(provider: dict[str, Any], cfg: dict[str, Any], timeout: float) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"timeout": timeout}
    from sentinelseo.net import proxy_url as _global_proxy_url

    proxy = (cfg.get("proxy") or _global_proxy_url() or os.getenv("SCRAWLY_AI_PROXY") or "").strip()
    if proxy:
        kwargs["proxy"] = proxy
    return kwargs


def _model_for(provider: dict[str, Any], tier: str) -> str:
    models = provider.get("models") or {}
    if not isinstance(models, dict):
        return ""
    order = [tier, "strong", "fast"] if tier == "strong" else [tier, "fast", "strong"]
    for key in order:
        val = str(models.get(key) or "").strip()
        if val:
            return val
    return ""


def _key_for(provider: dict[str, Any], cfg: dict[str, Any]) -> str:
    ref = str(provider.get("api_key_ref") or "").strip()
    if not ref:
        return ""
    return str((cfg.get("keys") or {}).get(ref) or "").strip()


def _provider_ready(provider: dict[str, Any], cfg: dict[str, Any]) -> tuple[bool, str, str]:
    """(ready, model, key) plus a human reason stored via the second value."""
    model = _model_for(provider, str(provider.get("_tier") or "fast"))
    if not str(provider.get("base_url") or "").strip():
        return False, "", ""
    if not model:
        return False, "", ""
    key = _key_for(provider, cfg)
    ref = str(provider.get("api_key_ref") or "").strip()
    if ref and not key:
        return False, model, ""
    return True, model, key


def _post_provider(
    provider: dict[str, Any], cfg: dict[str, Any], model: str, key: str,
    system: str, messages: list[dict[str, Any]], max_tokens: int, timeout: float,
    json_mode: bool = False, tools: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], tuple[int, int]]:
    kind = str(provider.get("kind") or "openai")
    endpoint = _endpoint(provider)
    if os.environ.get("SCRAWLY_SERVER_MODE", "").strip().lower() in ("1", "true", "yes", "on"):
        from sentinelseo.server.security import validate_target

        validate_target(endpoint)  # WS10: no private/metadata LLM endpoints in server mode
    headers = _provider_headers(provider, key)
    url = endpoint
    if kind == "anthropic":
        sys_text = system + ("\n\nReturn only valid JSON." if json_mode else "")
        payload: dict[str, Any] = {
            "model": model, "max_tokens": max_tokens, "system": sys_text, "messages": messages,
        }
        if tools:
            payload["tools"] = [
                {"name": t["name"], "description": t.get("description", ""),
                 "input_schema": t.get("parameters", {"type": "object", "properties": {}})}
                for t in tools
            ]
        resp = httpx.post(url, headers=headers, json=payload, **_http_kwargs(provider, cfg, timeout))
        if not resp.is_success:
            raise _parse_provider_error(resp, cfg)
        data = resp.json()
        usage = data.get("usage") or {}
        in_tok = int(usage.get("input_tokens") or 0)
        out_tok = int(usage.get("output_tokens") or 0)
        return data, (in_tok, out_tok)

    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": system}, *messages],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if tools:
        payload["tools"] = [
            {"type": "function", "function": {
                "name": t["name"], "description": t.get("description", ""),
                "parameters": t.get("parameters", {"type": "object", "properties": {}}),
            }}
            for t in tools
        ]
    resp = httpx.post(url, headers=headers, json=payload, **_http_kwargs(provider, cfg, timeout))
    if not resp.is_success:
        raise _parse_provider_error(resp, cfg)
    data = resp.json()
    usage = data.get("usage") or {}
    in_tok = int(usage.get("prompt_tokens") or 0)
    out_tok = int(usage.get("completion_tokens") or 0)
    return data, (in_tok, out_tok)


def _text_from_response(provider: dict[str, Any], data: dict[str, Any]) -> str:
    if str(provider.get("kind") or "openai") == "anthropic":
        parts = data.get("content") or []
        return "".join(str(b.get("text") or "") for b in parts if isinstance(b, dict)).strip()
    choices = data.get("choices") or []
    if not choices:
        return ""
    msg = (choices[0] or {}).get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        return "".join(str(c.get("text") or "") for c in content if isinstance(c, dict)).strip()
    return str(content or "").strip()


@dataclass
class RouterResult:
    text: str
    provider_id: str
    model: str
    tier: str
    task: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    fallback_from: str | None = None
    attempts: list[dict[str, str]] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def _route_order(cfg: dict[str, Any], task: str) -> tuple[list[dict[str, Any]], str, str]:
    providers = [p for p in (cfg.get("providers") or []) if isinstance(p, dict) and p.get("id")]
    by_id = {str(p["id"]): p for p in providers}
    route = (cfg.get("routing") or {}).get(task) or {}
    primary_id = str(route.get("provider") or (providers[0]["id"] if providers else ""))
    tier = str(route.get("tier") or "fast")
    ids = [primary_id]
    for fb in route.get("fallback") or []:
        fid = str(fb)
        if fid not in ids:
            ids.append(fid)
    ordered: list[dict[str, Any]] = []
    for pid in ids:
        prov = by_id.get(pid)
        if prov is None:
            continue
        copy = dict(prov)
        copy["_tier"] = tier
        ordered.append(copy)
    return ordered, primary_id, tier


def _timeout_for(cfg: dict[str, Any], task: str) -> float:
    timeouts = cfg.get("timeouts") or {}
    try:
        val = float(timeouts.get(task, DEFAULT_TIMEOUT_S))
        return val if val > 0 else DEFAULT_TIMEOUT_S
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT_S


def _max_tokens_for(cfg: dict[str, Any], max_tokens: int | None) -> int:
    cap = int(((cfg.get("limits") or {}).get("per_request_max_tokens") or 0) or 0)
    wanted = int(max_tokens or cap or 1500)
    if cap > 0:
        wanted = min(wanted, cap)
    return max(1, wanted)


def _messages_for(prompt: str | list[dict[str, str]]) -> list[dict[str, str]]:
    if isinstance(prompt, list):
        return [dict(m) for m in prompt]
    return [{"role": "user", "content": str(prompt)}]


def complete_with_meta(
    task: str,
    system: str,
    prompt: str | list[dict[str, str]],
    *,
    max_tokens: int | None = None,
    cfg: dict[str, Any] | None = None,
    timeout: float | None = None,
    json_mode: bool = False,
    language: str | None = None,
    max_attempts: int = MAX_ATTEMPTS,
) -> RouterResult:
    c = cfg if cfg is not None else load_config()
    check_budget(c)
    lang = language if language is not None else str(c.get("language") or "auto")
    sys_text = with_language(system, lang)
    messages = _messages_for(prompt)
    limit = _max_tokens_for(c, max_tokens)
    ordered, primary_id, tier = _route_order(c, task)
    if not ordered:
        raise RouterError("No AI providers are configured.")
    attempts: list[dict[str, str]] = []
    t0 = time.monotonic()
    for idx, provider in enumerate(ordered):
        pid = str(provider.get("id"))
        ready, model, key = _provider_ready(provider, c)
        if not ready:
            reason = "missing model or API key" if model else "missing base URL or model"
            attempts.append({"provider": pid, "error": reason})
            continue
        attempt_timeout = timeout or _timeout_for(c, task)
        try:
            for attempt in Retrying(
                stop=stop_after_attempt(max(1, max_attempts)),
                wait=wait_exponential_jitter(multiplier=0.05, max=0.5),
                retry=retry_if_exception(_is_retryable),
                reraise=True,
            ):
                with attempt:
                    data, (in_tok, out_tok) = _post_provider(
                        provider, c, model, key, sys_text, messages, limit,
                        attempt_timeout, json_mode=json_mode,
                    )
            text = _text_from_response(provider, data)
            if not in_tok:
                in_tok = count_tokens(sys_text + " " + json.dumps(messages, ensure_ascii=False))
            if not out_tok:
                out_tok = count_tokens(text)
            cost = cost_usd(c, pid, model, in_tok, out_tok)
            record_spend(cost)
            result = RouterResult(
                text=text, provider_id=pid, model=model, tier=tier, task=task,
                input_tokens=in_tok, output_tokens=out_tok, cost_usd=cost,
                fallback_from=primary_id if idx > 0 else None, attempts=attempts,
            )
            log.info(
                "ai.route task=%s provider=%s model=%s fallback_from=%s tokens=%s/%s cost=%.6f ms=%s",
                task, pid, model, result.fallback_from, in_tok, out_tok, cost,
                int((time.monotonic() - t0) * 1000),
            )
            return result
        except Exception as exc:  # noqa: BLE001 - recorded then next provider tried
            attempts.append({"provider": pid, "error": redact(str(exc), c)[:200]})
            log.warning("ai.provider_failed task=%s provider=%s error=%s", task, pid, redact(str(exc), c)[:200])
    detail = "; ".join(f"{a['provider']}: {a['error']}" for a in attempts)
    raise RouterError(redact(f"All AI providers failed for task '{task}'. {detail}", c))


def complete(
    task: str,
    system: str,
    prompt: str | list[dict[str, str]],
    **kwargs: Any,
) -> str:
    return complete_with_meta(task, system, prompt, **kwargs).text


# ---------------------------------------------------------------------------
# Streaming
# ---------------------------------------------------------------------------

@dataclass
class StreamTrace:
    provider_id: str = ""
    model: str = ""
    fallback_from: str | None = None
    task: str = ""
    attempts: list[dict[str, str]] = field(default_factory=list)
    usage: tuple[int, int] = (0, 0)


_LAST_STREAM_TRACE: list[StreamTrace] = [StreamTrace()]


def last_stream_trace() -> StreamTrace:
    return _LAST_STREAM_TRACE[0]


def _open_stream(
    provider: dict[str, Any], cfg: dict[str, Any], model: str, key: str,
    system: str, messages: list[dict[str, str]], max_tokens: int, timeout: float,
    max_attempts: int,
) -> tuple[Any, httpx.Response]:
    kind = str(provider.get("kind") or "openai")
    headers = _provider_headers(provider, key)
    url = _endpoint(provider)
    if kind == "anthropic":
        payload: dict[str, Any] = {
            "model": model, "max_tokens": max_tokens, "system": system,
            "messages": messages, "stream": True,
        }
    else:
        payload = {
            "model": model, "max_tokens": max_tokens, "stream": True,
            "messages": [{"role": "system", "content": system}, *messages],
        }
    kwargs = _http_kwargs(provider, cfg, timeout)
    for attempt in Retrying(
        stop=stop_after_attempt(max(1, max_attempts)),
        wait=wait_exponential_jitter(multiplier=0.05, max=0.5),
        retry=retry_if_exception(_is_retryable),
        reraise=True,
    ):
        with attempt:
            cm = httpx.stream("POST", url, headers=headers, json=payload, **kwargs)
            resp = cm.__enter__()
            try:
                if not resp.is_success:
                    raise _parse_provider_error(resp, cfg)
            except BaseException:
                cm.__exit__(None, None, None)
                raise
            return cm, resp
    raise RouterError("stream could not be opened")  # type: ignore[unreachable]


def _iter_stream_chunks(
    provider: dict[str, Any], resp: httpx.Response, usage_out: list[tuple[int, int]],
) -> Iterator[str]:
    kind = str(provider.get("kind") or "openai")
    for line in resp.iter_lines():
        if not line or not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            evt = json.loads(data)
        except ValueError:
            continue
        if kind == "anthropic":
            if evt.get("type") == "content_block_delta":
                text = (evt.get("delta") or {}).get("text")
                if text:
                    yield str(text)
            usage = evt.get("usage") or ((evt.get("message") or {}).get("usage") if isinstance(evt.get("message"), dict) else None)
            if isinstance(usage, dict) and (usage.get("input_tokens") or usage.get("output_tokens")):
                usage_out[:] = [
                    (int(usage.get("input_tokens") or usage_out[0][0]),
                     int(usage.get("output_tokens") or usage_out[0][1]))
                ]
            continue
        choices = evt.get("choices") or []
        if choices:
            delta = (choices[0] or {}).get("delta") or {}
            content = delta.get("content")
            if content:
                yield str(content)
        usage = evt.get("usage")
        if isinstance(usage, dict) and (usage.get("prompt_tokens") or usage.get("completion_tokens")):
            usage_out[:] = [(int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0))]


def stream(
    task: str,
    system: str,
    messages: list[dict[str, str]],
    *,
    max_tokens: int | None = None,
    cfg: dict[str, Any] | None = None,
    timeout: float | None = None,
    language: str | None = None,
    max_attempts: int = MAX_ATTEMPTS,
) -> Iterator[str]:
    """Stream text chunks. If the primary provider fails before producing any
    text, the next provider in the fallback chain is tried; the trace of which
    provider answered is available via last_stream_trace()."""
    c = cfg if cfg is not None else load_config()
    check_budget(c)
    lang = language if language is not None else str(c.get("language") or "auto")
    sys_text = with_language(system, lang)
    limit = _max_tokens_for(c, max_tokens)
    ordered, primary_id, _tier = _route_order(c, task)
    if not ordered:
        raise RouterError("No AI providers are configured.")
    trace = StreamTrace(task=task)
    attempts: list[dict[str, str]] = []
    for idx, provider in enumerate(ordered):
        pid = str(provider.get("id"))
        ready, model, key = _provider_ready(provider, c)
        if not ready:
            attempts.append({"provider": pid, "error": "missing base URL, model or API key"})
            continue
        attempt_timeout = timeout or _timeout_for(c, task)
        yielded = False
        cm: Any = None
        try:
            cm, resp = _open_stream(provider, c, model, key, sys_text, messages, limit,
                                    attempt_timeout, max_attempts)
            usage_out: list[tuple[int, int]] = [(0, 0)]
            for chunk in _iter_stream_chunks(provider, resp, usage_out):
                yielded = True
                yield chunk
            in_tok, out_tok = usage_out[0]
            if not in_tok:
                in_tok = count_tokens(sys_text + " " + json.dumps(messages, ensure_ascii=False))
            if not out_tok:
                out_tok = count_tokens(" ".join(str(m.get("content") or "") for m in messages[-3:]))
            cost = cost_usd(c, pid, model, in_tok, out_tok)
            record_spend(cost)
            trace.provider_id = pid
            trace.model = model
            trace.fallback_from = primary_id if idx > 0 else None
            trace.attempts = attempts
            trace.usage = (in_tok, out_tok)
            _LAST_STREAM_TRACE[0] = trace
            log.info("ai.stream task=%s provider=%s fallback_from=%s", task, pid, trace.fallback_from)
            return
        except Exception as exc:  # noqa: BLE001
            if yielded:
                raise RouterError(redact(f"Stream interrupted: {exc}", c)) from exc
            attempts.append({"provider": pid, "error": redact(str(exc), c)[:200]})
        finally:
            if cm is not None:
                try:
                    cm.__exit__(None, None, None)
                except Exception:  # noqa: BLE001
                    pass
    detail = "; ".join(f"{a['provider']}: {a['error']}" for a in attempts)
    raise RouterError(redact(f"All AI providers failed for streaming task '{task}'. {detail}", c))


# ---------------------------------------------------------------------------
# Structured output
# ---------------------------------------------------------------------------

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def extract_json(text: str) -> Any:
    raw = (text or "").strip()
    raw = _FENCE_RE.sub("", raw).strip()
    try:
        return json.loads(raw)
    except ValueError:
        pass
    starts = [i for i in (raw.find("{"), raw.find("[")) if i != -1]
    if not starts:
        raise ValueError("No JSON object found in the model response.")
    start = min(starts)
    end = max(raw.rfind("}"), raw.rfind("]"))
    if end <= start:
        raise ValueError("Incomplete JSON in the model response.")
    return json.loads(raw[start:end + 1])


def validate_json_schema(data: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Small JSON-Schema subset validator: type, required, properties, items,
    enum, additionalProperties(false) and numeric min/max."""
    errors: list[str] = []
    expected = schema.get("type")
    type_map: dict[str, Any] = {
        "object": dict, "array": list, "string": str, "boolean": bool,
        "number": (int, float), "integer": int, "null": type(None),
    }
    if isinstance(expected, str) and expected in type_map:
        py_type = type_map[expected]
        ok = isinstance(data, py_type)
        if expected in ("number", "integer") and isinstance(data, bool):
            ok = False
        if not ok:
            errors.append(f"{path}: expected {expected}")
            return errors
    if isinstance(expected, list) and expected:
        ok = any(
            (isinstance(data, type_map[t]) and not (t in ("number", "integer") and isinstance(data, bool)))
            for t in expected if t in type_map
        )
        if not ok:
            errors.append(f"{path}: expected one of {expected}")
            return errors
    if "enum" in schema and data not in schema["enum"]:
        errors.append(f"{path}: value not in enum {schema['enum']}")
    if isinstance(data, dict):
        for req in schema.get("required") or []:
            if req not in data:
                errors.append(f"{path}: missing required property '{req}'")
        props = schema.get("properties") or {}
        for key, sub in props.items():
            if key in data and isinstance(sub, dict):
                errors.extend(validate_json_schema(data[key], sub, f"{path}.{key}"))
        if schema.get("additionalProperties") is False:
            for key in data:
                if key not in props:
                    errors.append(f"{path}: unexpected property '{key}'")
    if isinstance(data, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(data):
            errors.extend(validate_json_schema(item, schema["items"], f"{path}[{i}]"))
    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if "minimum" in schema and data < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and data > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")
    return errors


def complete_json(
    task: str,
    system: str,
    prompt: str | list[dict[str, str]],
    schema: dict[str, Any],
    *,
    max_tokens: int | None = None,
    cfg: dict[str, Any] | None = None,
    language: str | None = None,
) -> tuple[Any, RouterResult]:
    """Ask for JSON, validate against `schema`, repair once on failure."""
    c = cfg if cfg is not None else load_config()
    system_json = system.rstrip() + (
        "\n\nRespond with a single valid JSON value only, matching this JSON schema: "
        + json.dumps(schema, ensure_ascii=False)
    )
    first = complete_with_meta(
        task, system_json, prompt, max_tokens=max_tokens, cfg=c,
        json_mode=True, language=language,
    )
    err = ""
    try:
        data = extract_json(first.text)
        errors = validate_json_schema(data, schema)
        if not errors:
            return data, first
        err = "; ".join(errors[:5])
    except ValueError as exc:
        err = str(exc)
    repair_prompt = (
        "Your previous reply was not valid against the required JSON schema.\n"
        f"Problem: {err}\n\n"
        "Return ONLY the corrected JSON value, with no prose or code fences.\n\n"
        f"Original request:\n{prompt if isinstance(prompt, str) else json.dumps(prompt, ensure_ascii=False)}"
    )
    repair_messages = [
        {"role": "user", "content": repair_prompt},
        {"role": "assistant", "content": first.text[:4000]},
        {"role": "user", "content": "Fix the JSON now. Return only valid JSON."},
    ]
    second = complete_with_meta(
        task, system_json, repair_messages, max_tokens=max_tokens, cfg=c,
        json_mode=True, language=language,
    )
    try:
        data = extract_json(second.text)
    except ValueError as exc:
        raise StructuredOutputError(f"Model did not return JSON after repair: {exc}") from exc
    errors = validate_json_schema(data, schema)
    if errors:
        raise StructuredOutputError(
            "Model JSON did not match the schema after one repair: " + "; ".join(errors[:5])
        )
    return data, second


# ---------------------------------------------------------------------------
# Test connection
# ---------------------------------------------------------------------------

def test_connection(provider_id: str, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    c = cfg if cfg is not None else load_config()
    provider = next(
        (p for p in (c.get("providers") or []) if isinstance(p, dict) and str(p.get("id")) == provider_id),
        None,
    )
    if provider is None:
        return {"ok": False, "provider": provider_id, "detail": "Unknown provider id."}
    prov = dict(provider)
    prov["_tier"] = "fast"
    ready, model, key = _provider_ready(prov, c)
    if not ready:
        return {"ok": False, "provider": provider_id, "detail": "Provider is missing a base URL, model or API key."}
    t0 = time.monotonic()
    try:
        data, _usage = _post_provider(
            prov, c, model, key, "You are a terse assistant.", [{"role": "user", "content": "Reply with: OK"}],
            8, min(_timeout_for(c, "test"), 20.0),
        )
        reply = _text_from_response(prov, data)[:60]
        return {"ok": True, "provider": provider_id, "model": model,
                "latency_ms": int((time.monotonic() - t0) * 1000), "reply": reply}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "provider": provider_id, "model": model,
                "latency_ms": int((time.monotonic() - t0) * 1000),
                "detail": redact(str(exc), c)[:200]}


# ---------------------------------------------------------------------------
# Tool calling (read-only tools, used by chat)
# ---------------------------------------------------------------------------

def complete_with_tools(
    task: str,
    system: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    executor: Callable[[str, dict[str, Any]], Any],
    *,
    max_tokens: int | None = None,
    cfg: dict[str, Any] | None = None,
    language: str | None = None,
    max_rounds: int = 4,
) -> RouterResult:
    """Run a tool-calling loop against an OpenAI-compatible provider."""
    c = cfg if cfg is not None else load_config()
    check_budget(c)
    ordered, primary_id, tier = _route_order(c, task)
    if not ordered:
        raise RouterError("No AI providers are configured.")
    prov = ordered[0]
    pid = str(prov.get("id"))
    ready, model, key = _provider_ready(prov, c)
    if not ready:
        raise RouterError(redact(f"Provider '{pid}' is not configured for tool calling.", c))
    sys_text = with_language(system, language if language is not None else str(c.get("language") or "auto"))
    limit = _max_tokens_for(c, max_tokens)
    timeout = _timeout_for(c, task)
    history: list[dict[str, Any]] = [dict(m) for m in messages]
    tool_trace: list[dict[str, Any]] = []
    total_in = total_out = 0
    for _round in range(max_rounds):
        data, (in_tok, out_tok) = _post_provider(
            prov, c, model, key, sys_text, history, limit, timeout, tools=tools,
        )
        total_in += in_tok or count_tokens(json.dumps(history, ensure_ascii=False))
        total_out += out_tok
        if str(prov.get("kind") or "openai") == "anthropic":
            content = data.get("content") or []
            calls = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
            text = "".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text").strip()
            if not calls:
                cost = cost_usd(c, pid, model, total_in, total_out or count_tokens(text))
                record_spend(cost)
                return RouterResult(text=text, provider_id=pid, model=model, tier=tier, task=task,
                                    input_tokens=total_in, output_tokens=total_out, cost_usd=cost,
                                    fallback_from=primary_id if pid != primary_id else None,
                                    tool_calls=tool_trace)
            history.append({"role": "assistant", "content": content})
            results = []
            for call in calls:
                name = str(call.get("name") or "")
                raw_input = call.get("input")
                args: dict[str, Any] = raw_input if isinstance(raw_input, dict) else {}
                try:
                    output = executor(name, args)
                except Exception as exc:  # noqa: BLE001
                    output = {"error": redact(str(exc), c)[:200]}
                tool_trace.append({"tool": name, "args": args, "result": output})
                results.append({"type": "tool_result", "tool_use_id": call.get("id"),
                                "content": json.dumps(output, ensure_ascii=False)[:4000]})
            history.append({"role": "user", "content": results})
            continue

        choices = data.get("choices") or []
        msg = (choices[0] or {}).get("message") or {}
        calls = msg.get("tool_calls") or []
        if not calls:
            text = str(msg.get("content") or "").strip()
            cost = cost_usd(c, pid, model, total_in, total_out or count_tokens(text))
            record_spend(cost)
            return RouterResult(text=text, provider_id=pid, model=model, tier=tier, task=task,
                                input_tokens=total_in, output_tokens=total_out, cost_usd=cost,
                                fallback_from=primary_id if pid != primary_id else None,
                                tool_calls=tool_trace)
        history.append({"role": "assistant", "content": msg.get("content"), "tool_calls": calls})
        for call in calls:
            fn = call.get("function") or {}
            name = str(fn.get("name") or "")
            raw_args = fn.get("arguments") or "{}"
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except ValueError:
                args = {}
            try:
                output = executor(name, args)
            except Exception as exc:  # noqa: BLE001
                output = {"error": redact(str(exc), c)[:200]}
            tool_trace.append({"tool": name, "args": args, "result": output})
            history.append({
                "role": "tool", "tool_call_id": call.get("id"),
                "content": json.dumps(output, ensure_ascii=False)[:4000],
            })
    raise RouterError("Tool-calling loop exceeded the maximum number of rounds.")


# ---------------------------------------------------------------------------
# Backwards-compatible entry points (same signatures as provider.ai_complete
# and provider.ai_stream). A legacy single-provider cfg dict is delegated to
# the provider module unchanged; a router config dict uses the router.
# ---------------------------------------------------------------------------

def ai_complete(cfg: dict[str, Any], system: str, prompt: str, max_tokens: int = 400) -> str:
    if "providers" in cfg:
        return complete("chat", system, prompt, max_tokens=max_tokens, cfg=cfg)
    from sentinelseo.ai.provider import ai_complete as legacy_complete

    return legacy_complete(cfg, system, prompt, max_tokens=max_tokens)


def ai_stream(
    cfg: dict[str, Any], system: str, messages: list[dict[str, str]], max_tokens: int = 700,
) -> Iterator[str]:
    if "providers" in cfg:
        yield from stream("chat", system, messages, max_tokens=max_tokens, cfg=cfg)
        return
    from sentinelseo.ai.provider import ai_stream as legacy_stream

    yield from legacy_stream(cfg, system, messages, max_tokens=max_tokens)
