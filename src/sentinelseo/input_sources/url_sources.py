"""URL-list and sitemap-only input sources (WS4 mode 3)."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")


def _clean_url(value: str, base_url: str = "") -> str:
    url = (value or "").strip()
    if not url:
        return ""
    if url.startswith("//"):
        url = "https:" + url
    elif not _SCHEME_RE.match(url):
        base = (base_url or "").strip().rstrip("/")
        first_segment = url.split("/", 1)[0]
        if not url.startswith("/") and "." in first_segment:
            url = "https://" + url
        elif base:
            url = base + "/" + url.lstrip("/")
        else:
            url = "https://" + url.lstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return url.split("#", 1)[0]


def parse_url_list(raw: str, base_url: str = "") -> list[str]:
    """Parse a newline-separated URL list: comments, blank lines and duplicates
    are dropped, missing schemes get https:// (or base_url), order is kept."""
    out: list[str] = []
    seen: set[str] = set()
    for line in (raw or "").splitlines():
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        # Allow "url  # comment" style.
        if " #" in text:
            text = text.split(" #", 1)[0].strip()
        url = _clean_url(text, base_url)
        if url and url not in seen:
            seen.add(url)
            out.append(url)
    return out


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_sitemap_urls(xml_text: str) -> dict[str, list[str]]:
    """Return {"urls": [...], "sitemaps": [...]} from a urlset or sitemapindex."""
    result: dict[str, list[str]] = {"urls": [], "sitemaps": []}
    try:
        root = ET.fromstring((xml_text or "").strip())
    except ET.ParseError:
        return result
    kind = _local(root.tag)
    for child in root:
        loc = ""
        for sub in child:
            if _local(sub.tag) == "loc":
                loc = (sub.text or "").strip()
                break
        if not loc:
            continue
        if kind == "sitemapindex" or _local(child.tag) == "sitemap":
            result["sitemaps"].append(loc)
        else:
            result["urls"].append(loc)
    return result


def fetch_sitemap_urls(
    sitemap_url: str,
    client: httpx.Client | None = None,
    timeout: float = 15.0,
    max_sitemaps: int = 50,
) -> dict[str, Any]:
    """Fetch a sitemap (following a sitemap index one level deep)."""
    own = client is None
    http = client or httpx.Client(follow_redirects=True, timeout=timeout,
                                  headers={"User-Agent": "ScrawlyBot/1.0"})
    urls: list[str] = []
    seen: set[str] = set()
    sitemaps: list[str] = [sitemap_url]
    errors: list[dict[str, str]] = []
    try:
        pending = [sitemap_url]
        visited: set[str] = set()
        while pending and len(visited) < max_sitemaps:
            current = pending.pop(0)
            if current in visited:
                continue
            visited.add(current)
            try:
                resp = http.get(current)
                if not resp.is_success:
                    errors.append({"url": current, "error": f"status_{resp.status_code}"})
                    continue
                parsed = parse_sitemap_urls(resp.text)
            except Exception as exc:  # noqa: BLE001
                errors.append({"url": current, "error": str(exc)[:200]})
                continue
            if not parsed["urls"] and not parsed["sitemaps"] and "<" not in resp.text:
                errors.append({"url": current, "error": "not_xml"})
            for loc in parsed["urls"]:
                if loc not in seen:
                    seen.add(loc)
                    urls.append(loc)
            for child in parsed["sitemaps"]:
                if child not in visited:
                    sitemaps.append(child)
                    pending.append(child)
        return {"urls": urls, "sitemaps": sitemaps, "errors": errors}
    finally:
        if own:
            http.close()


def collect_input_urls(
    mode: str,
    source: str,
    base_url: str = "",
    client: httpx.Client | None = None,
) -> list[str]:
    """Resolve an input source into a list of URLs.

    Modes: "url" (one URL), "list" (newline list or path to a list file),
    "sitemap" / "sitemap_only" (fetch a sitemap), "file" (path to a list file).
    """
    kind = (mode or "").strip().lower()
    if kind == "url":
        url = _clean_url(source, base_url)
        if not url:
            raise ValueError("Invalid URL")
        return [url]
    if kind in ("list", "file"):
        path = Path(source)
        raw = path.read_text(encoding="utf-8") if path.is_file() else source
        return parse_url_list(raw, base_url)
    if kind in ("sitemap", "sitemap_only"):
        url = _clean_url(source, base_url)
        if not url:
            raise ValueError("Invalid sitemap URL")
        return list(fetch_sitemap_urls(url, client=client)["urls"])
    raise ValueError(f"Unknown input mode: {mode}")


def detect_input_mode(target: str) -> str:
    """Best-effort guess of which input mode a CLI/API target means."""
    raw = (target or "").strip()
    if not raw:
        return "url"
    if Path(raw).is_dir():
        return "directory"
    path = Path(raw)
    if path.is_file():
        return "list" if path.suffix.lower() in (".txt", ".csv", ".lst") else "url"
    lower = raw.lower().split("?", 1)[0]
    if lower.endswith(".xml") or "sitemap" in lower:
        return "sitemap"
    return "url"
