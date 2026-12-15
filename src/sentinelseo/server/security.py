"""SSRF guard for server mode (WS10).

Server mode rejects loopback, private, link-local, reserved and cloud-metadata
targets (including redirects to them), resolves DNS once per hop and connects to
the resolved address, and refuses non-HTTP schemes. Desktop mode keeps a switch
for auditing legitimate local development servers.
"""
from __future__ import annotations

import ipaddress
import os
import socket
from dataclasses import dataclass
from typing import Any

import httpx

_METADATA_HOSTS = {
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
    "fd00:ec2::254",
    "instance-data",
}


class SSRFError(ValueError):
    """Raised when a target is unsafe for server mode."""


@dataclass(frozen=True)
class ResolvedTarget:
    url: str
    host: str
    address: str
    port: int


def server_mode() -> bool:
    return os.environ.get("SCRAWLY_SERVER_MODE", "").strip().lower() in (
        "1", "true", "yes", "on",
    )


def allow_local_targets() -> bool:
    """Desktop-only opt-in for auditing localhost / private dev servers."""
    return os.environ.get("SCRAWLY_ALLOW_LOCAL_TARGETS", "").strip().lower() in (
        "1", "true", "yes", "on",
    )


def _forbidden_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return True
    return bool(
        ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved
        or ip.is_multicast or ip.is_unspecified
    )


def validate_target(url: str, allow_local: bool | None = None) -> ResolvedTarget:
    """Validate scheme and DNS, resolving the hostname exactly once.

    ``allow_local`` overrides the environment switch; callers in server mode
    should leave it None so the default deny applies.
    """
    from urllib.parse import urlparse

    parsed = urlparse((url or "").strip())
    if parsed.scheme.lower() not in ("http", "https"):
        raise SSRFError(f"Non-HTTP scheme is not allowed: {parsed.scheme or '(none)'}")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        raise SSRFError("URL has no host")
    if host in _METADATA_HOSTS and not (allow_local or (server_mode() and allow_local_targets())):
        raise SSRFError(f"Cloud metadata host is not allowed: {host}")
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)

    # Literal IP: classify directly (no DNS).
    try:
        ipaddress.ip_address(host)
        addresses = [host]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
        except OSError as exc:
            raise SSRFError(f"Could not resolve {host}: {exc}") from exc
        addresses = []
        for info in infos:
            address = str(info[4][0])
            if address not in addresses:
                addresses.append(address)
    if not addresses:
        raise SSRFError(f"DNS returned no address for {host}")
    for address in addresses:
        if _forbidden_address(address):
            if not (allow_local or (server_mode() and allow_local_targets())):
                raise SSRFError(f"Refusing private/loopback address for {host}: {address}")
    return ResolvedTarget(url=url, host=host, address=addresses[0], port=port)


def _hooks() -> dict[str, list[Any]]:
    def on_request(request: httpx.Request) -> None:
        if server_mode():
            validate_target(str(request.url))

    def on_response(response: httpx.Response) -> None:
        if not server_mode() or response.status_code not in (301, 302, 303, 307, 308):
            return
        location = response.headers.get("location")
        if location:
            absolute = httpx.URL(str(response.request.url)).join(location)
            validate_target(str(absolute))

    return {"request": [on_request], "response": [on_response]}


def client_kwargs(**extra: Any) -> dict[str, Any]:
    """Options for every httpx client in server mode (validation hooks)."""
    if not server_mode():
        return dict(extra)
    kwargs: dict[str, Any] = dict(extra)
    hooks = dict(kwargs.get("event_hooks") or {})
    for name, handlers in _hooks().items():
        hooks.setdefault(name, []).extend(handlers)
    kwargs["event_hooks"] = hooks
    return kwargs


class _PinnedTransport(httpx.HTTPTransport):  # type: ignore[misc]
    """Connect to the pre-resolved address while keeping Host and TLS SNI."""

    def __init__(self, target: ResolvedTarget, **kwargs: Any) -> None:
        self._target = target
        super().__init__(**kwargs)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        target = self._target
        netloc = target.address if target.port in (80, 443) else f"{target.address}:{target.port}"
        url = httpx.URL(
            f"{request.url.scheme}://{netloc}{request.url.path}"
            + (f"?{request.url.query}" if request.url.query else "")
        )
        headers = httpx.Headers(request.headers)
        headers["Host"] = target.host if target.port in (80, 443) else f"{target.host}:{target.port}"
        pinned = httpx.Request(
            request.method, url, headers=headers, content=request.read(),
            extensions={**request.extensions, "sni_hostname": target.host},
        )
        return super().handle_request(pinned)


def guarded_request(
    method: str,
    url: str,
    *,
    max_redirects: int = 5,
    allow_local: bool | None = None,
    **kwargs: Any,
) -> httpx.Response:
    """Single request with SSRF validation, DNS pinning and redirect re-checks."""
    if not server_mode():
        return httpx.request(method, url, follow_redirects=True, **kwargs)
    base_kwargs = dict(kwargs)
    client_options = {
        k: v for k, v in base_kwargs.items() if k not in ("headers", "timeout", "verify")
    }

    current = url
    for _ in range(max_redirects + 1):
        target = validate_target(current, allow_local=allow_local)
        headers = dict(base_kwargs.get("headers") or {})
        headers.setdefault("Host", target.host if target.port in (80, 443) else f"{target.host}:{target.port}")
        with httpx.Client(
            transport=_PinnedTransport(target, verify=base_kwargs.get("verify", True)),
            timeout=base_kwargs.get("timeout", 15.0),
            follow_redirects=False,
            **client_options,
        ) as client:
            response = client.request(method, current, headers=headers)
        if response.status_code not in (301, 302, 303, 307, 308) or not response.headers.get("location"):
            return response
        current = str(httpx.URL(current).join(response.headers["location"]))
        if response.status_code in (301, 302, 303):
            method = "GET"
    raise SSRFError("Too many redirects")
