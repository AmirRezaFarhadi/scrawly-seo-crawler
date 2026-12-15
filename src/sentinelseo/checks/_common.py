"""Shared helpers for check implementations.

Pure functions only: they read a CrawlContext (or its cached DOM) and never
touch the network, the database or the filesystem. Both the live audit path
(URLRow objects) and the stored-SQLite path (dict-like rows) are supported.
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from sentinelseo.checks.registry import Finding

_TEXT_SKIP = {"script", "style", "noscript", "template"}
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def row_get(ctx: Any, name: str, default: Any = None) -> Any:
    """Read a field from ctx.url_row, tolerating missing attributes and None."""
    row = getattr(ctx, "url_row", None)
    if row is None:
        return default
    val = getattr(row, name, default)
    return default if val is None else val


def page_dom(ctx: Any, rendered: bool = False) -> Any:
    """The cached selectolax tree for this page (falls back to raw when no
    rendered HTML exists)."""
    try:
        if rendered and not getattr(ctx, "rendered_html", None):
            return ctx.dom()
        return ctx.dom(use_rendered=rendered)
    except Exception:  # noqa: BLE001 - malformed HTML should not crash a check
        return ctx.dom()


def anchors(ctx: Any, rendered: bool = False) -> list[dict[str, Any]]:
    """Every http(s) <a href> on the page with resolved URL and link attributes."""
    dom = page_dom(ctx, rendered)
    base_host = urlparse(getattr(ctx, "url", "") or "").netloc.lower()
    out: list[dict[str, Any]] = []
    for a in dom.css("a[href]"):
        href = (a.attributes.get("href") or "").strip()
        if not href:
            continue
        scheme = urlparse(href).scheme.lower()
        if scheme and scheme not in ("http", "https"):
            continue
        url = urljoin(getattr(ctx, "url", "") or "", href)
        host = urlparse(url).netloc.lower()
        rel = set((a.attributes.get("rel") or "").lower().split())
        out.append({
            "href": href,
            "url": url,
            "host": host,
            "external": host != base_host,
            "rel": rel,
            "target": (a.attributes.get("target") or "").strip().lower(),
            "text": (a.text(strip=True) or "")[:200],
        })
    return out


def img_nodes(ctx: Any, rendered: bool = False) -> list[dict[str, Any]]:
    """Every <img> in the DOM: lowercase attributes, DOM position, <picture> flag."""
    dom = page_dom(ctx, rendered)
    out: list[dict[str, Any]] = []
    for i, node in enumerate(dom.css("img")):
        attrs = {str(k).lower(): v for k, v in (node.attributes or {}).items()}
        in_picture = False
        p = node.parent
        for _ in range(4):
            if p is None:
                break
            if getattr(p, "tag", "") == "picture":
                in_picture = True
                break
            p = p.parent
        out.append({"index": i, "attrs": attrs, "in_picture": in_picture})
    return out


_IMG_KEYS = (
    "src", "alt", "bytes", "natural_w", "natural_h", "rendered_w", "rendered_h",
    "loading", "is_background", "srcset", "status", "content_type",
)


def image_refs(ctx: Any) -> list[dict[str, Any]]:
    """ctx.images normalized to dicts (works with ImageRef objects and stored dicts)."""
    out: list[dict[str, Any]] = []
    for im in getattr(ctx, "images", None) or []:
        if isinstance(im, dict):
            out.append(im)
        else:
            out.append({k: getattr(im, k, None) for k in _IMG_KEYS})
    return out


def jsonld_nodes(ctx: Any, rendered: bool = False) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Parse every JSON-LD script block. Returns (top-level objects, parse errors)."""
    dom = page_dom(ctx, rendered)
    nodes: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for script in dom.css('script[type="application/ld+json"]'):
        raw = (script.text() or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception as exc:  # noqa: BLE001 - invalid JSON is the finding
            errors.append({"error": str(exc)[:200], "snippet": raw[:160]})
            continue
        if isinstance(data, dict):
            nodes.append(data)
        elif isinstance(data, list):
            dicts = [x for x in data if isinstance(x, dict)]
            nodes.extend(dicts)
            if len(dicts) != len(data):
                errors.append({"error": "JSON-LD array contains non-object entries",
                               "snippet": raw[:160]})
        else:
            errors.append({"error": "JSON-LD is not an object or array", "snippet": raw[:160]})
    return nodes, errors


def flatten_jsonld(nodes: list[Any]) -> list[dict[str, Any]]:
    """Expand top-level @graph containers into a flat list of typed nodes."""
    out: list[dict[str, Any]] = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        graph = node.get("@graph")
        if isinstance(graph, list):
            out.extend(g for g in graph if isinstance(g, dict))
        else:
            out.append(node)
    return out


def types_of(node: dict[str, Any]) -> list[str]:
    """Normalized schema.org type names for a JSON-LD node."""
    raw = node.get("@type")
    vals = raw if isinstance(raw, list) else [raw]
    out: list[str] = []
    for v in vals:
        if not isinstance(v, str):
            continue
        name = v.replace("https://schema.org/", "").replace("http://schema.org/", "")
        name = name.split("/")[-1].split(":")[-1].strip()
        if name:
            out.append(name)
    return out


def text_nodes_text(node: Any) -> str:
    """Visible text under a DOM node, skipping script/style/noscript/template."""
    if node is None:
        return ""
    chunks: list[str] = []
    stack = [node]
    while stack:
        n = stack.pop()
        tag = (getattr(n, "tag", "") or "").lower()
        if tag in _TEXT_SKIP:
            continue
        is_text = getattr(n, "is_text_node", False)
        if callable(is_text):
            is_text = is_text()
        if is_text:
            t = n.text() or ""
            if t.strip():
                chunks.append(t.strip())
            continue
        kids = []
        c = n.first_child
        while c is not None:
            kids.append(c)
            c = c.next
        stack.extend(reversed(kids))
    return " ".join(chunks)


def visible_text(ctx: Any) -> str:
    """Visible page text: the parser's main/full text when present, else the DOM."""
    for attr in ("main_text", "full_text"):
        val = row_get(ctx, attr, "")
        if val:
            return str(val)
    dom = page_dom(ctx)
    return text_nodes_text(dom.css_first("body") or dom.root)


def norm_text(text: str) -> str:
    """Lowercase, collapse whitespace (used for loose text comparisons)."""
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def abs_url(base: str, href: str) -> str:
    """Resolve a possibly relative URL and drop the fragment."""
    joined = urljoin(base or "", (href or "").strip())
    return joined.split("#", 1)[0]


def hreflang_entries(ctx: Any) -> list[tuple[str, str]]:
    """(language code, absolute target URL) hreflang annotations on the page."""
    row_entries = row_get(ctx, "hreflang", None)
    out: list[tuple[str, str]] = []
    if row_entries:
        for item in row_entries:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                out.append((str(item[0]).strip().lower(), abs_url(ctx.url, str(item[1]))))
            elif isinstance(item, dict):
                lang = item.get("hreflang") or item.get("lang") or ""
                href = item.get("href") or item.get("url") or ""
                if lang and href:
                    out.append((str(lang).strip().lower(), abs_url(ctx.url, str(href))))
        if out:
            return out
    dom = page_dom(ctx)
    for link in dom.css('link[rel="alternate"][hreflang]'):
        lang = (link.attributes.get("hreflang") or "").strip().lower()
        href = (link.attributes.get("href") or "").strip()
        if lang and href:
            out.append((lang, abs_url(ctx.url, href)))
    return out


def path_of(url: str) -> str:
    return urlparse(url).path or "/"


def is_root_url(url: str) -> bool:
    p = path_of(url).rstrip("/")
    return p == "" or p == "/index.html" or p == "/index.php"


def make_finding(
    check_id: str, severity: str, tier: str, url: str,
    evidence: dict[str, Any], why: str = "", fix: str = "",
) -> Finding:
    """Build a Finding with the given check metadata."""
    return Finding(
        check_id=check_id,
        severity=severity,
        tier=tier,
        affected_urls=[url],
        wp_object_map={},
        evidence=evidence,
        why_it_matters=why,
        recommended_fix=fix,
    )
