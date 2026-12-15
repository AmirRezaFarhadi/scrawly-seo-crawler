"""Redirect map and migration validator (WS7 P1)."""
from __future__ import annotations

from typing import Any, Callable
from urllib.parse import urlparse

Fetcher = Callable[[str], dict[str, Any]]


def _default_fetch(url: str) -> dict[str, Any]:
    import httpx

    with httpx.Client(follow_redirects=False, timeout=10.0) as client:
        response = client.get(url)
    return {
        "status": response.status_code,
        "location": response.headers.get("location") or "",
        "canonical": "",
    }


def validate_redirect_map(
    old_urls: list[str],
    fetch: Fetcher | None = None,
    max_hops: int = 10,
) -> dict[str, Any]:
    """Check each old URL's status, chain length, final target and canonical.

    `fetch(url)` returns {status, location, canonical}; in the real app it is an
    HTTP HEAD/GET probe. Tests can inject a fake to cover migration fixtures.
    """
    probe = fetch or _default_fetch
    results: list[dict[str, Any]] = []
    for original in old_urls:
        url = original.strip()
        if not url:
            continue
        chain: list[str] = [url]
        status = 0
        canonical = ""
        for _ in range(max_hops):
            data = probe(url)
            status = int(data.get("status") or 0)
            canonical = str(data.get("canonical") or "")
            location = str(data.get("location") or "")
            if status not in (301, 302, 303, 307, 308) or not location:
                break
            if location.startswith("/"):
                parsed = urlparse(url)
                location = f"{parsed.scheme}://{parsed.netloc}{location}"
            url = location
            chain.append(url)
        final = chain[-1]
        results.append({
            "old_url": original,
            "status": status,
            "hops": max(0, len(chain) - 1),
            "chain": chain[: max_hops + 1],
            "final_url": final,
            "canonical": canonical,
            "canonical_agrees": (not canonical) or canonical.rstrip("/") == final.rstrip("/"),
            "ok": status in (200, 301, 308) and len(chain) <= 3
            and ((not canonical) or canonical.rstrip("/") == final.rstrip("/")),
        })
    problems = [r for r in results if not r["ok"]]
    return {
        "checked": len(results),
        "problem_count": len(problems),
        "results": results,
        "problems": problems,
    }
