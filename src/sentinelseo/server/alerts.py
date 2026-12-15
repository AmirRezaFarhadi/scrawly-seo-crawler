"""Alert delivery helpers for scheduled audits and the mobile client (WS7/WS11)."""
from __future__ import annotations

from typing import Any

import httpx

from sentinelseo.i18n.catalogue import network_error_message


class AlertError(RuntimeError):
    pass


def send_telegram(
    bot_token: str, chat_id: str, message: str, *, timeout: float = 10.0,
    language: str = "auto",
) -> dict[str, Any]:
    """Send one Markdown-safe Telegram message through the bot API."""
    if not bot_token or not chat_id or not message:
        raise AlertError("bot_token, chat_id and message are required")
    from sentinelseo.net import httpx_kwargs
    from sentinelseo.server.security import client_kwargs

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        resp = httpx.post(
            url,
            json={"chat_id": chat_id, "text": message[:3500], "parse_mode": "HTML"},
            timeout=timeout,
            **httpx_kwargs(), **client_kwargs(),
        )
    except httpx.HTTPError as exc:
        raise AlertError(network_error_message("blocked", language)) from exc
    if not resp.is_success:
        kind = "auth" if resp.status_code in (401, 403) else "blocked"
        raise AlertError(f"{network_error_message(kind, language)} (HTTP {resp.status_code})")
    data = resp.json()
    if not isinstance(data, dict) or not data.get("ok"):
        raise AlertError("Telegram rejected the message")
    return data
