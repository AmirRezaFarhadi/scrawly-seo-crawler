"""Shared network policy: explicit proxy and offline mode (WS9).

Every outgoing call should use :func:`httpx_kwargs` (or the equivalent proxy
setting) and skip hosted services when :func:`offline_mode` is on. Error text
comes from the i18n catalogue so 'blocked/unreachable' and 'wrong key' are
distinguishable in every language.
"""
from __future__ import annotations

import os
from typing import Any


def offline_mode(settings: dict[str, Any] | None = None) -> bool:
    if (os.environ.get("SCRAWLY_OFFLINE") or "").strip().lower() in ("1", "true", "yes", "on"):
        return True
    if settings is None:
        try:
            from sentinelseo.web.core import _load_settings

            settings = _load_settings()
        except Exception:  # noqa: BLE001 - net helpers must work outside the app
            settings = {}
    return bool(settings.get("offline_mode"))


def proxy_url(settings: dict[str, Any] | None = None) -> str:
    value = (settings or {}).get("proxy_url")
    if value:
        return str(value).strip()
    for name in ("SCRAWLY_PROXY_URL", "SCRAWLY_HTTPS_PROXY", "HTTPS_PROXY", "https_proxy"):
        found = (os.environ.get(name) or "").strip()
        if found:
            return found
    return ""


def httpx_kwargs(settings: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = dict(extra)
    proxy = proxy_url(settings)
    if proxy:
        kwargs["proxy"] = proxy
    return kwargs


def proxy_environ(settings: dict[str, Any] | None = None) -> dict[str, str]:
    """Environment overlay for subprocesses (Playwright install, updater helpers)."""
    proxy = proxy_url(settings)
    if not proxy:
        return {}
    return {
        "HTTP_PROXY": proxy, "HTTPS_PROXY": proxy, "ALL_PROXY": proxy,
        "http_proxy": proxy, "https_proxy": proxy, "all_proxy": proxy,
    }


def describe_network_error(exc: BaseException, language: str = "auto") -> str:
    """Classify auth failures separately from blocked/unreachable services."""
    from sentinelseo.i18n.catalogue import network_error_message

    text = str(exc).lower()
    auth = any(marker in text for marker in ("401", "403", "unauthorized", "invalid api key", "permission"))
    return network_error_message("auth" if auth else "blocked", language)
