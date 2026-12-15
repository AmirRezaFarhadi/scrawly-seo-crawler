#!/usr/bin/env python3
"""WS12: static security invariants for Scrawly Personal."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src"
UI = ROOT / "ui"

FORBIDDEN_HOSTS = ("google-analytics.com", "segment.io", "sentry.io", "mixpanel.com")
HARD_CODED_SECRET = re.compile(
    r"(api[_-]?key|secret|token|password)\s*=\s*['\"][A-Za-z0-9_\-]{24,}['\"]", re.I
)


def check() -> list[str]:
    problems: list[str] = []
    for path in [*SOURCE.rglob("*.py"), *UI.rglob("*.js")]:
        if any(part in ("node_modules", "dist", "checks") for part in path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for host in FORBIDDEN_HOSTS:
            if host in text.lower():
                problems.append(f"{path}: telemetry host {host}")
        match = HARD_CODED_SECRET.search(text)
        if match:
            problems.append(f"{path}: possible hard-coded secret ({match.group(1)})")
    # Invariants that must exist in code, not only in documentation.
    fix_source = (SOURCE / "sentinelseo" / "mcp" / "server.py").read_text(encoding="utf-8")
    if 'issue.tier == "FLAG"' not in fix_source or "confirm=True" not in fix_source:
        problems.append("MCP fix tier/confirm gate missing")
    security = (SOURCE / "sentinelseo" / "server" / "security.py").read_text(encoding="utf-8")
    for marker in ("validate_target", "is_loopback", "is_link_local", "metadata"):
        if marker not in security:
            problems.append(f"SSRF guard missing: {marker}")
    middleware = (SOURCE / "sentinelseo" / "web" / "middleware.py").read_text(encoding="utf-8")
    if "server_mode()" not in middleware or "Rate limit" not in middleware:
        problems.append("server-mode auth/rate-limit middleware missing")
    return problems


def main() -> int:
    problems = check()
    if problems:
        print(f"Security scan: {len(problems)} problem(s)")
        for item in problems:
            print(" -", item)
        return 1
    print("Security scan: clean (no telemetry, no hard-coded secrets, gates present)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
