"""Email, Slack and generic webhook regression alerts (WS7 P1)."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any

import httpx

from sentinelseo.i18n.catalogue import network_error_message
from sentinelseo.server.alerts import AlertError


def send_email(
    smtp_host: str, port: int, sender: str, password: str,
    recipient: str, subject: str, body: str, *, use_tls: bool = True,
) -> dict[str, Any]:
    if not all((smtp_host, sender, recipient, subject)):
        raise AlertError("smtp_host, sender, recipient and subject are required")
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body[:10000])
    try:
        with smtplib.SMTP(smtp_host, int(port or 587), timeout=15) as smtp:
            if use_tls:
                smtp.starttls()
            if password:
                smtp.login(sender, password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise AlertError(f"{network_error_message('blocked')} {exc}") from exc
    return {"status": "sent", "channel": "email"}


def _post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not url.startswith(("https://", "http://")):
        raise AlertError("Webhook URL must use http or https")
    from sentinelseo.net import httpx_kwargs
    from sentinelseo.server.security import client_kwargs

    try:
        response = httpx.post(url, json=payload, timeout=10.0,
                              **httpx_kwargs(), **client_kwargs())
    except httpx.HTTPError as exc:
        raise AlertError(network_error_message("blocked")) from exc
    if response.status_code >= 400:
        kind = "auth" if response.status_code in (401, 403) else "blocked"
        raise AlertError(f"{network_error_message(kind)} (HTTP {response.status_code})")
    return {"status": "sent", "http_status": response.status_code}


def send_slack(webhook_url: str, message: str) -> dict[str, Any]:
    result = _post_json(webhook_url, {"text": message[:3500]})
    return {**result, "channel": "slack"}


def send_webhook(url: str, event: str, payload: dict[str, Any]) -> dict[str, Any]:
    result = _post_json(url, {"event": event, "payload": payload})
    return {**result, "channel": "webhook"}
