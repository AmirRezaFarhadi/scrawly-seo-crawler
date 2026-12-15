"""WordPress REST input source (WS4 mode 2).

Reads posts, pages, categories, media and (when present) WooCommerce products
through /wp-json/ using an Application Password, compares stored SEO meta
(Yoast SEO / Rank Math) with the rendered page, flags drift, and reports fast
content-level issues without crawling every template.
"""
from __future__ import annotations

import re
from typing import Any

import httpx
from selectolax.lexbor import LexborHTMLParser

from sentinelseo.checks._common import norm_text, text_nodes_text
from sentinelseo.checks.registry import CrawlContext

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_DESC_RE = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)["\']', re.I,
)
_CANON_RE = re.compile(
    r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']*)["\']', re.I,
)
_ROBOTS_RE = re.compile(
    r'<meta[^>]+name=["\']robots["\'][^>]+content=["\']([^"\']*)["\']', re.I,
)


class WordPressRestError(RuntimeError):
    """WordPress REST API refused the request."""


def _strip_html(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"<[^>]+>", "", value).strip()


def stored_seo(item: dict[str, Any]) -> dict[str, str]:
    """Extract stored SEO meta from a wp/v2 item (Yoast, Rank Math or generic)."""
    out: dict[str, str] = {}
    yoast = item.get("yoast_head_json")
    if isinstance(yoast, dict):
        if yoast.get("title"):
            out["title"] = _strip_html(str(yoast["title"]))
        if yoast.get("description"):
            out["description"] = str(yoast["description"]).strip()
        if yoast.get("canonical"):
            out["canonical"] = str(yoast["canonical"]).strip()
        robots = yoast.get("robots")
        if isinstance(robots, dict):
            parts = []
            if robots.get("index"):
                parts.append(str(robots["index"]))
            if robots.get("follow"):
                parts.append(str(robots["follow"]))
            if parts:
                out["robots"] = ", ".join(parts)
        elif isinstance(robots, str) and robots.strip():
            out["robots"] = robots.strip()
    rm = item.get("rank_math")
    if isinstance(rm, dict):
        for key, field in (("title", "title"), ("description", "description"),
                           ("canonical", "canonical"), ("robots", "robots")):
            if rm.get(key):
                out.setdefault(field, str(rm[key]).strip())
    for src_key, field in (
        ("rank_math_title", "title"), ("rank_math_description", "description"),
        ("rank_math_canonical", "canonical"),
    ):
        if item.get(src_key):
            out.setdefault(field, str(item[src_key]).strip())
    seo = item.get("seo")
    if isinstance(seo, dict):
        for field in ("title", "description", "canonical", "robots"):
            if seo.get(field):
                out.setdefault(field, str(seo[field]).strip())
    return out


def rendered_seo(html: str) -> dict[str, str]:
    """Extract the SEO-relevant head values from rendered page HTML."""
    out: dict[str, str] = {}
    m = _TITLE_RE.search(html or "")
    if m:
        out["title"] = _strip_html(m.group(1))
    m = _DESC_RE.search(html or "")
    if m:
        out["description"] = m.group(1).strip()
    m = _CANON_RE.search(html or "")
    if m:
        out["canonical"] = m.group(1).strip()
    m = _ROBOTS_RE.search(html or "")
    if m:
        out["robots"] = m.group(1).strip()
    return out


def _norm_field(field: str, value: str) -> str:
    if field == "robots":
        return norm_text(value).replace(" ", "")
    return norm_text(value).rstrip("/")


def compare_seo_meta(item: dict[str, Any], html: str) -> list[dict[str, Any]]:
    """Drift records where stored SEO meta disagrees with the rendered page."""
    stored = stored_seo(item)
    rendered = rendered_seo(html)
    drift: list[dict[str, Any]] = []
    for field, stored_val in stored.items():
        rendered_val = rendered.get(field)
        if rendered_val is None:
            continue
        if _norm_field(field, stored_val) != _norm_field(field, rendered_val):
            drift.append({
                "id": item.get("id"),
                "url": item.get("link") or "",
                "field": field,
                "stored": stored_val,
                "rendered": rendered_val,
            })
    return drift


class WordPressRestClient:
    """Minimal read-only WordPress REST client with Application Passwords."""

    def __init__(
        self,
        site_url: str,
        username: str = "",
        app_password: str = "",
        timeout: float = 15.0,
        verify: bool = True,
        client: httpx.Client | None = None,
    ) -> None:
        from sentinelseo.net import proxy_url

        self.site_url = site_url.rstrip("/")
        self.username = username
        auth = (username, app_password) if username else None
        self.client = client or httpx.Client(
            base_url=self.site_url,
            auth=auth,
            timeout=timeout,
            verify=verify,
            follow_redirects=True,
            proxy=proxy_url() or None,
            headers={"User-Agent": "ScrawlyBot/1.0", "Accept": "application/json"},
        )

    def close(self) -> None:
        self.client.close()

    def _get_all(self, path: str, params: dict[str, Any] | None = None, optional: bool = False) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        base_params = dict(params or {})
        base_params.setdefault("per_page", 100)
        while page <= 50:
            try:
                resp = self.client.get(path, params={**base_params, "page": page})
            except httpx.HTTPError as exc:
                raise WordPressRestError(f"Request failed for {path}: {exc}") from exc
            if optional and resp.status_code in (401, 403, 404):
                return items
            if resp.status_code == 400 and page > 1:
                break  # WordPress returns 400 when page exceeds total pages
            if not resp.is_success:
                raise WordPressRestError(
                    f"WordPress REST error ({resp.status_code}) for {path}: {resp.text[:200]}"
                )
            try:
                data = resp.json()
            except ValueError as exc:
                raise WordPressRestError(f"WordPress returned non-JSON for {path}") from exc
            if not isinstance(data, list):
                break
            items.extend(x for x in data if isinstance(x, dict))
            total_pages = int(resp.headers.get("X-WP-TotalPages") or 1)
            if page >= total_pages or not data:
                break
            page += 1
        return items

    def fetch_content(self, include_products: bool = True) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {
            "posts": self._get_all("/wp-json/wp/v2/posts"),
            "pages": self._get_all("/wp-json/wp/v2/pages"),
            "categories": self._get_all("/wp-json/wp/v2/categories"),
            "media": self._get_all("/wp-json/wp/v2/media"),
        }
        out["products"] = (
            self._get_all("/wp-json/wc/v3/products", optional=True) if include_products else []
        )
        return out

    def fetch_html(self, url: str) -> str:
        try:
            resp = self.client.get(url)
            if resp.is_success:
                return str(resp.text)
        except httpx.HTTPError:
            pass
        return ""


def _content_items(content: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for kind in ("posts", "pages", "products"):
        for raw in content.get(kind) or []:
            items.append({
                "type": kind[:-1] if kind != "pages" else "page",
                "id": raw.get("id"),
                "url": raw.get("link") or "",
                "title": _strip_html((raw.get("title") or {}).get("rendered") if isinstance(raw.get("title"), dict) else raw.get("title")),
                "modified": raw.get("modified") or raw.get("date"),
                "status": raw.get("status") or "publish",
                "raw": raw,
            })
    return items


def audit_wordpress_rest(
    site_url: str,
    username: str = "",
    app_password: str = "",
    client: WordPressRestClient | None = None,
    include_products: bool = True,
    fetch_html: bool = True,
    verify: bool = True,
) -> dict[str, Any]:
    """Audit a WordPress site through its REST API and report SEO drift."""
    own = client is None
    rest = client or WordPressRestClient(
        site_url, username=username, app_password=app_password, verify=verify,
    )
    try:
        content = rest.fetch_content(include_products=include_products)
        counts = {
            "posts": len(content.get("posts") or []),
            "pages": len(content.get("pages") or []),
            "categories": len(content.get("categories") or []),
            "media": len(content.get("media") or []),
            "products": len(content.get("products") or []),
        }
        drift: list[dict[str, Any]] = []
        issues: list[dict[str, Any]] = []
        items_out: list[dict[str, Any]] = []
        for item in _content_items(content):
            raw = item["raw"]
            url = str(item["url"])
            html = rest.fetch_html(url) if (fetch_html and url) else ""
            stored = stored_seo(raw)
            rendered = rendered_seo(html) if html else {}
            title = stored.get("title") or rendered.get("title") or str(item["title"] or "")
            desc = stored.get("description") or rendered.get("description") or ""
            robots = (rendered.get("robots") or stored.get("robots") or "").lower()
            item_drift = compare_seo_meta(raw, html) if html else []
            drift.extend(item_drift)
            item_issues: list[dict[str, str]] = []
            if not title.strip():
                item_issues.append({"check": "missing_title", "detail": "No SEO title found."})
            elif len(title) > 60:
                item_issues.append({"check": "long_title", "detail": f"Title is {len(title)} characters."})
            if not desc.strip():
                item_issues.append({"check": "missing_description", "detail": "No meta description found."})
            elif len(desc) < 70:
                item_issues.append({"check": "short_description", "detail": f"Description is {len(desc)} characters."})
            if "noindex" in robots:
                item_issues.append({"check": "noindex", "detail": f"Robots directive: {robots}"})
            if item_drift:
                item_issues.append({
                    "check": "seo_meta_drift",
                    "detail": "Stored SEO meta differs from the rendered page: "
                              + ", ".join(sorted({d["field"] for d in item_drift})),
                })
            for issue in item_issues:
                issues.append({**issue, "id": item["id"], "type": item["type"], "url": url})
            items_out.append({
                "type": item["type"], "id": item["id"], "url": url, "title": title,
                "modified": item["modified"], "issues": [i["check"] for i in item_issues],
            })
        return {
            "mode": "wordpress_rest",
            "site_url": site_url.rstrip("/"),
            "counts": counts,
            "items": items_out,
            "issues": issues,
            "drift": drift,
            "issue_count": len(issues),
            "drift_count": len(drift),
        }
    finally:
        if own:
            rest.close()


# Keep the import used for type checking / downstream helper reuse.
__all__ = [
    "CrawlContext", "LexborHTMLParser", "WordPressRestClient", "WordPressRestError",
    "audit_wordpress_rest", "compare_seo_meta", "rendered_seo", "stored_seo",
    "text_nodes_text",
]
