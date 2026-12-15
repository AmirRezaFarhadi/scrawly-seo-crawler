"""Shared state and helpers for the web API (extracted from api.py).

Route handlers live in sentinelseo.web.routers.*; this module holds the crawler
orchestration helpers, config defaults and settings access they share.
"""
import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any

import httpx
import structlog
from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse

from sentinelseo import edition
from sentinelseo.audit.context import SiteContext
from sentinelseo.audit.runner import run_audit
from sentinelseo.checks import load_all_checks
from sentinelseo.checks.registry import CrawlContext
from sentinelseo.checks.site_level.registry import get_site_level_checks
from sentinelseo.crawl.fetcher import Crawler
from sentinelseo.db.models import (
    URL,
    Client,
    ConfigProfile,
    Crawl,
    Fix,
    Issue,
    Resource,
)
from sentinelseo.db.session import (
    SessionLocal,
    current_owner,
    set_current_owner,
)
from sentinelseo.web import crawl_gate

log = structlog.get_logger(__name__)


log = structlog.get_logger(__name__)

PUBLIC_AUDIT_MAX_PAGES_FREE = 100_000

def _require_crawl_authz(request: Request) -> Any:
    return crawl_gate.require_crawl_authz(request)

def _crawl_owner(claims: Any) -> str:
    """The workspace key the crawl's data must be written under: the signed one
    when enforced (unspoofable), else whatever the request context resolved."""
    if claims and claims.get("ws"):
        return f"ws{int(claims['ws'])}"
    return current_owner()

CRAWL_CONFIG_DEFAULTS: dict[str, Any] = {
    "user_agent": "ScrawlyBot/1.0",
    "concurrency": 8,
    "max_depth": 3,
    "max_pages": 500,
    "js_render": True,
    "respect_robots": True,
    "render_sample": 0,
    "include_patterns": "",
    "exclude_patterns": "",
    "psi_enrich": False,
    "gsc_enrich": False,
    # Crawl limits + speed cap (0 = unlimited).
    "max_requests_per_sec": 0,
    "max_url_length": 2000,
    "max_query_params": 0,
    "max_links_per_page": 0,
    "max_folder_depth": 0,
    "max_redirects": 5,
    "render_timeout_s": 15,  # AJAX timeout for JS render + on-demand screenshots
    # Sitemap handling.
    "discover_sitemap": True,   # find sitemap via robots.txt / common paths + seed it
    "sitemap_only": False,      # crawl ONLY sitemap URLs (don't follow links)
    # Custom extraction (site-wide scraper) — opt-in, empty by default.
    "custom_extractors": [],
    "custom_searches": [],
    # ---------- SF-parity config surface (Phase 1) ----------
    # [WIRED] = honored by the crawler now; [planned] = persisted, engine phase next.
    # Robots (Pattern G)
    "robots_mode": "respect",            # [WIRED] respect | ignore | ignore_but_report
    "robots_user_agent": "",             # [WIRED] UA matched against robots groups (blank = HTTP UA)
    # Scope booleans (surfaced in the UI as planned)
    "crawl_subdomains": False,           # [planned]
    "crawl_outside_start_folder": False,  # [planned]
    "follow_nofollow": False,            # [planned] force-follow rel=nofollow
    "crawl_fragment_identifiers": False,  # [WIRED] treat #hash as distinct URL
    # URL rewriting (Pattern F) — all [WIRED]
    "remove_parameters": "",             # comma-separated query keys to strip
    "regex_replace": [],                 # ordered [{pattern, replacement}]
    "lowercase_urls": False,
    # Limits (Pattern C) — added
    "max_urls_per_depth": 0,             # [WIRED]
    "max_per_subdomain": 0,              # [WIRED]
    "max_page_size_kb": 0,               # [planned] fetch guard
    "response_timeout_s": 20,            # [WIRED]
    # HTTP headers (§9) — [WIRED]
    "custom_headers": {},                # {name: value}
    # Resource crawl gates (Pattern A) — [planned] (crawler is pages-only today)
    "crawl_images": True, "crawl_css": True, "crawl_js": True, "crawl_media": True,
    "crawl_external": True, "crawl_hreflang": False, "crawl_amp": False,
    "crawl_pagination": False,
    # Extraction store flags (Pattern B) — [planned]
    "store_html": False, "store_rendered_html": False, "store_hash": True,
    "extract_structured_data": True, "extract_cookies": False, "extract_http_headers": True,
    "extract_pdf": True,
    # Rendering (Pattern D) — [planned] viewport/flatten
    "window_width": 1024, "window_height": 768,
    "flatten_shadow_dom": True, "flatten_iframes": True, "js_error_reporting": False,
    # Advanced — [planned]
    "ignore_non_indexable_issues": False, "respect_noindex": False,
    "respect_canonical": False, "html_validation": False, "assume_html": True,
    "extract_srcset": True,
    # CDNs (§5) — [planned]
    "cdns": "",
    # Content area (§2.1) — [planned]
    "content_include": "", "content_exclude": "",
    # Duplicates (Pattern H)
    "near_dup_threshold": 90, "ignore_paginated_dupes": True,
    # List mode (§17) — [WIRED] check exactly these URLs, no link discovery
    "list_mode": False, "list_urls": "",
    # Segments (Pattern N) — [WIRED] ordered [{name, pattern, color}], first match wins
    "segments": [],
    # GA4 (Pattern M) — [WIRED] needs the Google OAuth connection + a property id
    "ga4_enrich": False,
    "ga4_property_id": "",
    "ga4_days": 28,
    "ga4_fuzzy_match": True,   # try trailing-slash / lowercase variants when matching
    # Spelling & grammar (Pattern I) — [WIRED] when language-tool is installed
    "spelling_enrich": False,
    "spelling_language": "auto",   # auto = from <html lang>, else e.g. en-US
    "spelling_ignore": "",         # comma-separated words to ignore
    # Embeddings (Pattern J) — [WIRED] when an embeddings provider is configured
    "embeddings_enrich": False,
    "embeddings_similarity_threshold": 0.92,
    # Web-form auth (§12) — [WIRED]; credentials come from env only, never here.
    "form_auth": False,
}

_ENGINE_WIRED_KEYS = frozenset({
    "robots_mode", "robots_user_agent", "crawl_fragment_identifiers",
    "remove_parameters", "regex_replace", "lowercase_urls",
    "max_urls_per_depth", "max_per_subdomain",
    "response_timeout_s", "render_timeout_s", "custom_headers",
    # Phase 2 — resource + extraction gates (Pattern A/B)
    "crawl_images", "crawl_external", "store_hash", "extract_structured_data",
    "extract_http_headers", "extract_cookies", "store_html", "store_rendered_html",
    # Phase 3 — resource-fetch subsystem
    "crawl_css", "crawl_js", "crawl_media",
    # Phase 4 — link-target gates + PDF
    "crawl_hreflang", "crawl_amp", "crawl_pagination", "extract_pdf",
    # Phase 5 — scope + rendering + extraction
    "crawl_subdomains", "crawl_outside_start_folder", "follow_nofollow", "cdns",
    "assume_html", "max_page_size_kb", "window_width", "window_height",
    "js_error_reporting", "extract_srcset",
    # Phase 6 — report-level (do_audit)
    "respect_noindex", "respect_canonical", "ignore_non_indexable_issues",
    # Phase 7 — content area, duplicate tuning, DOM flatten, HTML validation
    "content_include", "content_exclude", "near_dup_threshold",
    "ignore_paginated_dupes", "flatten_shadow_dom", "flatten_iframes",
    "html_validation",
})

_GOOGLEBOT_MOBILE_UA = (
    "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile "
    "Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
)

_PROFILE_PRESETS: list[dict[str, Any]] = [
    {"name": "Quick Check", "default": False, "data": {
        "js_render": False, "max_depth": 2, "max_pages": 100, "concurrency": 8}},
    {"name": "Full Technical", "default": True, "data": {
        "js_render": True, "max_depth": 5, "max_pages": 500, "concurrency": 5,
        "psi_enrich": True, "gsc_enrich": True}},
    {"name": "Content Audit", "default": False, "data": {
        "js_render": True, "max_depth": 4, "max_pages": 300, "render_sample": 20}},
    {"name": "JS Mobile", "default": False, "data": {
        "js_render": True, "max_depth": 3, "max_pages": 200,
        "user_agent": _GOOGLEBOT_MOBILE_UA}},
]

def _seed_profiles() -> None:
    """Insert the built-in presets once, on a fresh install."""
    db = SessionLocal()
    try:
        if db.query(ConfigProfile).count() == 0:
            for p in _PROFILE_PRESETS:
                db.add(ConfigProfile(
                    name=p["name"],
                    data={**CRAWL_CONFIG_DEFAULTS, **p["data"]},
                    is_default=p["default"],
                    is_preset=True,
                ))
            db.commit()
    finally:
        db.close()

active_tasks: dict[int, dict[str, Any]] = {}


def cancel_crawl_task(crawl_id: int) -> bool:
    """Ask a running crawl/audit task to stop at the next checkpoint.

    Cooperative: the crawler drains its queue and skips the remaining pipeline
    stages; the DB row keeps whatever was persisted before the cancel arrived.
    Returns False when the crawl is not currently running in this process.
    """
    task = active_tasks.get(crawl_id)
    if not task or task.get("phase") in ("complete", "failed", "cancelled"):
        return False
    task["cancelled"] = True
    task["status"] = "Cancelling..."
    return True

def _client_public(c: Client) -> dict[str, Any]:
    """Serialize a Client for the UI. Never returns the raw connection key —
    only whether one is set (I5-style: write credentials aren't echoed back)."""
    return {
        "id": c.id,
        "name": c.name,
        "base_url": c.base_url,
        "wp_url": c.wp_url or "",
        "connected": bool(c.wp_connection_key),
        "connection_method": c.connection_method or "url_only",
        "detected_stack": c.detected_stack or None,
    }

PUBLIC_CLIENT_NAME = "__scrawly_public__"

def _public_client(db: Any) -> Client:
    """Get-or-create the singleton hidden client that owns public-window audits.
    Public audits still need a Crawl row (FK to a client), but must not pollute
    the real client list, so they all hang off this one internal bucket."""
    c: Client | None = db.query(Client).filter(Client.name == PUBLIC_CLIENT_NAME).first()
    if c is None:
        c = Client(name=PUBLIC_CLIENT_NAME, base_url="", is_public=True)
        db.add(c)
        db.commit()
        db.refresh(c)
    return c

def _normalize_target(raw: str) -> str:
    """Coerce a user-typed target into a fetchable http(s) URL."""
    u = (raw or "").strip()
    if not u:
        raise HTTPException(status_code=400, detail="A URL is required.")
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    return u

def _purge_crawl(db: Any, crawl_id: int) -> dict[str, int]:
    """Delete a crawl and everything it produced. The caller commits.

    Order matters — children before parents, since SQLite has no cascade here:
    fixes → issues → resources → urls → crawl. Also drops any live telemetry so a
    deleted crawl cannot keep being polled."""
    issue_ids = [i.id for i in db.query(Issue).filter(Issue.crawl_id == crawl_id)]
    removed = {"fixes": 0, "issues": len(issue_ids), "resources": 0, "urls": 0}
    if issue_ids:
        removed["fixes"] = db.query(Fix).filter(
            Fix.issue_id.in_(issue_ids)).delete(synchronize_session=False)
        db.query(Issue).filter(Issue.crawl_id == crawl_id).delete(
            synchronize_session=False)
    removed["resources"] = db.query(Resource).filter(
        Resource.crawl_id == crawl_id).delete(synchronize_session=False)
    removed["urls"] = db.query(URL).filter(
        URL.crawl_id == crawl_id).delete(synchronize_session=False)
    db.query(Crawl).filter(Crawl.id == crawl_id).delete(synchronize_session=False)
    active_tasks.pop(crawl_id, None)
    return removed

def _prune_public_crawls(db: Any, keep_id: int | None = None) -> int:
    """Enforce the public window's 'keep only the latest audit' rule: delete every
    anonymous public-client crawl except ``keep_id``. Returns how many were removed.
    The caller commits."""
    public = _public_client(db)
    q = db.query(Crawl).filter(Crawl.client_id == public.id)
    if keep_id is not None:
        q = q.filter(Crawl.id != keep_id)
    ids = [c.id for c in q.all()]
    for cid in ids:
        _purge_crawl(db, cid)
    return len(ids)

def _verify_token(client_id: int) -> str:
    """A stable, unguessable ownership token for a client — derived from the app
    secret so we never have to store it. The user drops it on their site; we
    fetch it back to prove they control the origin."""
    import hashlib

    secret = os.environ.get("SCRAWLY_SECRET") or _load_settings().get("app_secret") or "scrawly"
    digest = hashlib.sha256(f"{secret}:{client_id}:scrawly-verify".encode()).hexdigest()
    return f"scrawly-verify-{digest[:32]}"

def _compute_link_graph(urls: list[Any]) -> None:
    """Populate inlink_count/outlink_count on each URLRow from internal_links.

    Without this, both counts stay 0 and orphan/architecture checks are inert.
    Exact-address match for now; URL normalization is a separate improvement.
    """
    addrs = {u.address for u in urls}
    inlinks: dict[str, int] = dict.fromkeys(addrs, 0)
    for u in urls:
        targets = {
            link
            for link in (getattr(u, "internal_links", None) or [])
            if link in inlinks and link != u.address
        }
        u.outlink_count = len(targets)
        for t in targets:
            inlinks[t] += 1
    for u in urls:
        u.inlink_count = inlinks.get(u.address, 0)

def _parse_sitemap_xml(text: str, sitemap_url: str) -> dict[str, Any]:
    """Parse one sitemap document into page URLs, child sitemaps, lastmods,
    image-sitemap pages and xhtml:link hreflang alternates. Raises ValueError
    when the document is not well-formed XML."""
    import xml.etree.ElementTree as ET
    from urllib.parse import urljoin

    root = ET.fromstring(text.encode("utf-8"))

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1].lower()

    pages: list[str] = []
    children: list[str] = []
    lastmods: dict[str, str] = {}
    image_pages: set[str] = set()
    hreflang: dict[str, list[tuple[str, str]]] = {}

    for entry in list(root):
        kind = local(entry.tag)
        loc = ""
        lastmod = ""
        has_image = False
        alternates: list[tuple[str, str]] = []
        for child in list(entry):
            name = local(child.tag)
            text_val = (child.text or "").strip()
            if name == "loc" and not loc:
                loc = text_val
            elif name == "lastmod" and not lastmod:
                lastmod = text_val
            elif name == "image":
                has_image = True
            elif name == "link":
                rel = (child.attrib.get("rel") or "").lower()
                hl = (child.attrib.get("hreflang") or "").strip().lower()
                href = (child.attrib.get("href") or "").strip()
                if rel == "alternate" and hl and href:
                    alternates.append((hl, urljoin(sitemap_url, href)))
        if not loc:
            continue
        if kind == "sitemap" or loc.lower().endswith(".xml"):
            children.append(loc)
            continue
        pages.append(loc)
        if lastmod:
            lastmods[loc] = lastmod
        if has_image:
            image_pages.add(loc)
        if alternates:
            hreflang[loc] = alternates
    return {
        "pages": pages, "children": children, "lastmods": lastmods,
        "image_pages": image_pages, "hreflang": hreflang,
    }

async def _enrich_site(
    target_url: str, urls: list[Any], crawler: Crawler
) -> tuple[str, dict[str, Any], dict[str, tuple[int, int]], dict[str, Any], dict[str, Any]]:
    """Fetch robots.txt + sitemaps + llms.txt and derive the site probes.

    Populates SiteContext inputs the audit needs (robots_txt, probe,
    sitemap_files, sitemap metadata, llms_txt_*) and marks `in_sitemap` on each
    row.
    """
    import re as _re
    from urllib.parse import urlparse

    base_p = urlparse(target_url)
    base = f"{base_p.scheme}://{base_p.netloc}"
    robots_txt = ""
    sitemap_files: dict[str, tuple[int, int]] = {}
    locs: set[str] = set()
    sitemap_meta: dict[str, Any] = {
        "errors": [], "lastmods": {}, "image_pages": set(), "hreflang": {},
    }

    robots_status = 404
    robots_content_type = "text/plain"
    async with httpx.AsyncClient(follow_redirects=True, verify=False) as c:
        try:
            r = await c.get(f"{base}/robots.txt", timeout=5.0)
            robots_status = r.status_code
            robots_content_type = r.headers.get("content-type", "") or ""
            if r.status_code == 200:
                robots_txt = r.text
        except Exception:
            pass

        sitemap_urls = _re.findall(r"(?im)^\s*sitemap:\s*(\S+)", robots_txt) or [
            f"{base}/sitemap.xml",
            f"{base}/sitemap_index.xml",
            f"{base}/wp-sitemap.xml",  # WordPress core sitemap
        ]
        queue = list(dict.fromkeys(sitemap_urls))
        seen: set[str] = set()
        while queue and len(seen) < 50:
            sm = queue.pop(0)
            if sm in seen:
                continue
            seen.add(sm)
            try:
                r = await c.get(sm, timeout=8.0)
            except Exception:
                continue
            if r.status_code != 200:
                continue
            try:
                parsed = _parse_sitemap_xml(r.text, sm)
            except Exception as exc:  # noqa: BLE001 - malformed XML is a finding (K07)
                sitemap_meta["errors"].append({"url": sm, "error": str(exc)[:300]})
                found = _re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", r.text)
                children = [x for x in found if x.lower().endswith(".xml")]
                page_locs = [x for x in found if not x.lower().endswith(".xml")]
                locs.update(page_locs)
                sitemap_files[sm] = (len(page_locs), len(r.text.encode("utf-8")))
                queue.extend(children)
                continue
            locs.update(parsed["pages"])
            sitemap_files[sm] = (len(parsed["pages"]), len(r.text.encode("utf-8")))
            sitemap_meta["lastmods"].update(parsed["lastmods"])
            sitemap_meta["image_pages"].update(parsed["image_pages"])
            sitemap_meta["hreflang"].update(parsed["hreflang"])
            queue.extend(parsed["children"])

        # llms.txt (curated AI index) + optional llms-full.txt
        llms: dict[str, Any] = {"status": 404, "content": "", "links": [], "has_h1": False}
        try:
            r = await c.get(f"{base}/llms.txt", timeout=5.0)
            llms["status"] = r.status_code
            if r.status_code == 200:
                llms["content"] = r.text
                md_links = _re.findall(r"\]\(([^)]+)\)", r.text)
                llms["links"] = md_links or _re.findall(r"https?://\S+", r.text)
                llms["has_h1"] = bool(_re.search(r"(?m)^#\s+\S", r.text))
        except Exception:
            pass
        llms_full_status = 404
        try:
            llms_full_status = (await c.get(f"{base}/llms-full.txt", timeout=5.0)).status_code  # noqa: E501
        except Exception:
            pass

        # 404-handling probe: a URL that should not exist must return 404.
        notfound_status = 0
        try:
            notfound_status = (await c.get(f"{base}/scrawly-404-probe-x9z", timeout=5.0)).status_code  # noqa: E501
        except Exception:
            pass

        # Homepage-duplication + WP-hardening probes.
        homepage_200 = 0
        for path in ("/", "/index.php", "/home"):
            try:
                rr = await c.get(f"{base}{path}", timeout=5.0)
                if rr.status_code == 200:
                    homepage_200 += 1
            except Exception:
                pass
        xmlrpc_open = False
        try:
            rr = await c.get(f"{base}/xmlrpc.php", timeout=5.0)
            xmlrpc_open = rr.status_code in (200, 405)
        except Exception:
            pass
        rest_users_open = False
        try:
            rr = await c.get(f"{base}/wp-json/wp/v2/users", timeout=5.0)
            rest_users_open = rr.status_code == 200 and bool(rr.json())
        except Exception:
            pass

    loc_set = {x.split("#")[0] for x in locs}
    for u in urls:
        if u.address.split("#")[0] in loc_set:
            u.in_sitemap = True

    # TLS certificate health (M04): the crawl runs with verification off so it can
    # audit broken sites, so the certificate gets its own verified probe.
    cert_days: int | None = None
    if base_p.scheme == "https" and base_p.hostname:
        from sentinelseo.crawl.tls import tls_cert_days
        cert_days = await tls_cert_days(base_p.hostname, base_p.port or 443)

    probe: dict[str, Any] = {
        "homepage_versions_200": homepage_200,
        "xmlrpc_open": xmlrpc_open,
        "rest_users_open": rest_users_open,
        "robots_status": robots_status,
        "robots_content_type": robots_content_type,
        "cert_days_valid": cert_days,
        "notfound_status": notfound_status,
        "llms_full_status": llms_full_status,
    }
    if crawler.ai_access:
        m = crawler.ai_access.matrix
        probe["ai_training_crawlers_blocked"] = any(
            not m[b]["robots_allowed"]
            for b in ("GPTBot", "CCBot", "ClaudeBot", "Google-Extended")
            if b in m
        )
        probe["ai_search_crawlers_blocked"] = any(
            not m[b]["robots_allowed"]
            for b in ("OAI-SearchBot", "Claude-SearchBot", "PerplexityBot")
            if b in m
        )
        probe["waf_blocks_ai_silently"] = any(
            m[b]["robots_allowed"] and not m[b]["live_ok"] for b in m
        )
    return robots_txt, probe, sitemap_files, llms, sitemap_meta

def _cookie_names(set_cookie: Any) -> list[str]:
    """Best-effort cookie names from a (possibly comma-joined) Set-Cookie header."""
    if not set_cookie:
        return []
    import re as _re

    s = set_cookie if isinstance(set_cookie, str) else str(set_cookie)
    names = _re.findall(r"(?:^|,\s*)([A-Za-z0-9_\-.]+)=", s)
    skip = {"expires", "path", "domain", "max-age", "samesite", "secure", "httponly"}
    return [n for n in dict.fromkeys(names) if n.lower() not in skip]

def _parse_url_list(raw: Any) -> list[str]:
    """Split a pasted URL list (newline/comma separated) into fetchable URLs.
    Non-URL lines are ignored, so a raw export pastes in unmodified (SF §17)."""
    if isinstance(raw, list):
        items = [str(x) for x in raw]
    else:
        items = re.split(r"[\n,]", str(raw or ""))
    out: list[str] = []
    for line in items:
        u = line.strip()
        if not u:
            continue
        if not re.match(r"^https?://", u, re.I):
            if not re.match(r"^[\w.-]+\.[a-z]{2,}", u, re.I):
                continue  # not a URL — skip (raw exports carry stray text)
            u = "https://" + u
        out.append(u)
    return list(dict.fromkeys(out))  # de-dup, preserve order

def _apply_segments(urls: list[Any], config: dict[str, Any]) -> None:
    """SF Pattern N — assign each URL the first matching segment (cascade
    precedence: order defines priority, first match wins). Rules are URL regexes;
    an unmatched URL gets no segment."""
    rules = config.get("segments") or []
    compiled: list[tuple[str, Any]] = []
    for r in rules:
        name = str(r.get("name") or "").strip()
        pattern = str(r.get("pattern") or "").strip()
        if not name or not pattern:
            continue
        try:
            compiled.append((name, re.compile(pattern)))
        except re.error:
            compiled.append((name, re.compile(re.escape(pattern))))
    if not compiled:
        return
    for u in urls:
        for name, rx in compiled:
            if rx.search(u.address):
                u.segment = name
                break

def _apply_extraction_gates(urls: list[Any], config: dict[str, Any]) -> None:
    """SF Pattern B — mutate crawled rows so disabled extraction flags empty
    their field. Applied before audit + persist so both honor the config."""
    store_hash = config.get("store_hash", True)
    structured = config.get("extract_structured_data", True)
    for u in urls:
        if not store_hash:
            u.content_hash = ""            # kills exact-duplicate detection
        if not structured:
            u.jsonld = []
            u.microdata_types = []
            u.rdfa_types = []

async def do_audit(crawl_id: int, target_url: str, config: dict[str, Any],
                   owner: str = "") -> None:
    # Bind this background crawl's DB writes to the owning workspace explicitly,
    # so every URL/issue/resource row lands in the same per-workspace database as
    # the crawl record — independent of any request context.
    set_current_owner(owner)
    active_tasks[crawl_id] = {"status": "Starting Crawl...", "progress": 5}

    js_render = config.get("js_render", True)
    concurrency = config.get("concurrency", 5)
    max_depth = config.get("max_depth", 3)
    user_agent = config.get("user_agent", "ScrawlyBot/1.0")
    respect_robots = config.get("respect_robots", True)
    render_sample = config.get("render_sample", 0)
    include_patterns = config.get("include_patterns", "")
    exclude_patterns = config.get("exclude_patterns", "")
    max_pages = config.get("max_pages", 500)

    # WS9: offline mode skips every hosted enrichment (PageSpeed, Search Console,
    # GA4, hosted spelling) and any update check. Local checks still run.
    from sentinelseo import net as _net

    if _net.offline_mode():
        config = {
            **config,
            "psi_enrich": False, "gsc_enrich": False,
            "ga4_enrich": False, "spelling_enrich": False,
        }

    db = None
    try:
        crawler = Crawler(
            concurrency=concurrency,
            max_depth=max_depth,
            render=js_render,
            user_agent=user_agent,
            respect_robots=respect_robots,
            render_sample=render_sample,
            include_patterns=include_patterns,
            exclude_patterns=exclude_patterns,
            max_pages=max_pages,
            max_requests_per_sec=config.get("max_requests_per_sec", 0),
            max_url_length=config.get("max_url_length", 2000),
            max_query_params=config.get("max_query_params", 0),
            max_links_per_page=config.get("max_links_per_page", 0),
            max_folder_depth=config.get("max_folder_depth", 0),
            max_redirects=config.get("max_redirects", 5),
            discover_sitemap=config.get("discover_sitemap", True),
            sitemap_only=config.get("sitemap_only", False),
            # SF-parity engine-wired config (Phase 1).
            robots_mode=config.get("robots_mode", "respect"),
            robots_user_agent=config.get("robots_user_agent", ""),
            remove_parameters=config.get("remove_parameters", ""),
            regex_replace=config.get("regex_replace", []),
            lowercase_urls=config.get("lowercase_urls", False),
            crawl_fragment_identifiers=config.get("crawl_fragment_identifiers", False),
            max_urls_per_depth=config.get("max_urls_per_depth", 0),
            max_per_subdomain=config.get("max_per_subdomain", 0),
            max_page_size_kb=config.get("max_page_size_kb", 0),
            response_timeout_s=config.get("response_timeout_s", 20),
            custom_headers=config.get("custom_headers", {}),
            crawl_images=config.get("crawl_images", True),
            crawl_external=config.get("crawl_external", True),
            crawl_css=config.get("crawl_css", True),
            crawl_js=config.get("crawl_js", True),
            crawl_media=config.get("crawl_media", True),
            crawl_hreflang=config.get("crawl_hreflang", False),
            crawl_amp=config.get("crawl_amp", False),
            crawl_pagination=config.get("crawl_pagination", False),
            extract_pdf=config.get("extract_pdf", True),
            list_mode=config.get("list_mode", False),
            list_urls=_parse_url_list(config.get("list_urls", "")),
            form_auth=config.get("form_auth", False),
            render_timeout_s=config.get("render_timeout_s", 15),
            crawl_subdomains=config.get("crawl_subdomains", False),
            crawl_outside_start_folder=config.get("crawl_outside_start_folder", False),
            follow_nofollow=config.get("follow_nofollow", False),
            cdns=config.get("cdns", ""),
            assume_html=config.get("assume_html", True),
            window_width=config.get("window_width", 1024),
            window_height=config.get("window_height", 768),
            js_error_reporting=config.get("js_error_reporting", False),
            extract_srcset=config.get("extract_srcset", True),
            content_include=config.get("content_include", ""),
            content_exclude=config.get("content_exclude", ""),
            flatten_shadow_dom=config.get("flatten_shadow_dom", False),
            flatten_iframes=config.get("flatten_iframes", False),
        )
        import time as _time
        active_tasks[crawl_id].update(
            status="Crawling in progress...", progress=10, phase="crawl",
            crawled=0, discovered=1, queue=1, active=[], recent=[],
            status_tally={}, started_at=_time.time(), max_pages=max_pages,
            target=target_url,
        )
        # Point the crawler's telemetry sink at this task so per-URL progress
        # streams live to /api/audit/status.
        crawler.telemetry = active_tasks[crawl_id]

        urls, diffs, images, sds = await crawler.crawl_site(target_url)
        if active_tasks.get(crawl_id, {}).get("cancelled"):
            active_tasks[crawl_id].update(
                status="Cancelled", progress=0, phase="cancelled", active=[]
            )
            return
        active_tasks[crawl_id].update(phase="enrich", active=[])

        # Extraction-flag gates (SF Pattern B): applied to the in-memory rows so
        # BOTH the audit engine and the persisted data honor them. Disabling a flag
        # empties its field → dependent checks/filters degrade gracefully (no error).
        _apply_extraction_gates(urls, config)
        # Segment each URL (Pattern N) before persist so the column + viz colouring
        # and per-segment filtering all read the same assignment.
        _apply_segments(urls, config)

        # Normalize internal links (drop fragments/tracking params) so they line
        # up with the crawled page addresses for graph edges + link counts.
        from sentinelseo.crawl.fetcher import normalize_url
        for u in urls:
            u.internal_links = list(
                dict.fromkeys(normalize_url(link) for link in (u.internal_links or []))
            )

        # Link graph must be computed before storing + before checks run.
        _compute_link_graph(urls)

        # Internal authority (PageRank over the link graph) — transitive link
        # value, not just raw inlink counts.
        from sentinelseo.audit.authority import compute_pagerank
        _pr = compute_pagerank(
            [u.address for u in urls],
            {u.address: (u.internal_links or []) for u in urls},
        )
        _pr_by_url = _pr  # address -> 0-100 authority

        # PageSpeed Insights enrichment (FR-E2): sample a few 200 pages, prefer
        # CrUX field CWV (LCP/INP/CLS) over the lab render metrics. Opt-in +
        # requires PAGESPEED_API_KEY; capped so it doesn't dominate crawl time.
        if config.get("psi_enrich") and os.environ.get("PAGESPEED_API_KEY"):
            from sentinelseo.enrichment.psi_lighthouse import PSILighthouseEnricher
            enricher = PSILighthouseEnricher()
            active_tasks[crawl_id].update(status="PageSpeed enrichment...", progress=50)
            for u in [x for x in urls if x.status == 200][: config.get("psi_sample", 3)]:
                m = await asyncio.to_thread(enricher.fetch_metrics, u.address)
                if m.get("available"):
                    if m.get("lcp_s") is not None:
                        u.lcp_s = m["lcp_s"]
                    if m.get("cls") is not None:
                        u.cls = m["cls"]
                    if m.get("inp_ms") is not None:
                        u.inp_ms = m["inp_ms"]

        # Google Search Console enrichment (FR-E1): per-URL impressions/clicks so
        # the report can prioritise issues on pages that get real traffic. Opt-in;
        # needs the property in Search Console + the service account granted access.
        gsc_data: dict[str, Any] = {}
        if config.get("gsc_enrich") and os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
            from sentinelseo.enrichment.gsc import GSCEnricher
            prop = target_url if target_url.endswith("/") else target_url + "/"
            gsc_data = await asyncio.to_thread(GSCEnricher(prop).fetch_top_pages)

        # GA4 engagement (Pattern M) — opt-in; needs the Google OAuth grant + a
        # property id. Page paths are matched onto crawled URLs.
        ga4_by_url: dict[str, Any] = {}
        if config.get("ga4_enrich") and config.get("ga4_property_id"):
            from sentinelseo.enrichment.ga4 import GA4Enricher, match_to_urls

            def _ga4() -> dict[str, Any]:
                raw = GA4Enricher(str(config["ga4_property_id"])).fetch_page_metrics(
                    days=int(config.get("ga4_days", 28) or 28)
                )
                # Surface a GA4 API failure (bad property id / permission / expired
                # grant) instead of it looking like "no pages matched".
                if isinstance(raw, dict) and raw.get("_error"):
                    active_tasks[crawl_id]["ga4_error"] = str(raw["_error"])
                    return {}
                return match_to_urls(
                    raw, [u.address for u in urls],
                    fuzzy=bool(config.get("ga4_fuzzy_match", True)),
                )

            ga4_by_url = await asyncio.to_thread(_ga4)

        # Spelling & grammar (Pattern I) over the content-area text — opt-in.
        # WS9: hosted LanguageTool does not support Persian well enough, so the
        # whole feature is off for fa and the reason is surfaced in the status.
        from sentinelseo.i18n.catalogue import resolve_language as _resolve_language

        _fa_spelling_off = _resolve_language(_load_settings().get("language")) == "fa"
        if _fa_spelling_off:
            active_tasks[crawl_id]["spelling_error"] = (
                "Hosted spelling is off for Persian (LanguageTool support is "
                "insufficient); use English or another supported language."
            )
        spelling_by_url: dict[str, list[dict[str, Any]]] = {}
        if config.get("spelling_enrich") and not _fa_spelling_off:
            from sentinelseo.enrichment import spelling as _sp

            mode = "local" if _sp.java_available() else "public"
            ignore = [w for w in str(config.get("spelling_ignore", "")).split(",") if w.strip()]
            override = str(config.get("spelling_language", "auto") or "auto")

            def _spell() -> dict[str, list[dict[str, Any]]]:
                out: dict[str, list[dict[str, Any]]] = {}
                for u in urls:
                    text = getattr(u, "main_text", "") or ""
                    if not text.strip():
                        continue
                    lang = _sp.normalize_language(getattr(u, "lang", None), override)
                    try:
                        hits = _sp.check_text(text, language=lang, mode=mode, ignore=ignore)
                    except _sp.SpellingBackendError as e:
                        # The backend is down or rate-limited (the free public API
                        # caps at ~20 req/min). Stop — don't hammer it once per URL
                        # and don't report a misspelled site as clean.
                        active_tasks[crawl_id]["spelling_error"] = str(e)
                        break
                    if hits:
                        out[u.address] = hits
                return out

            spelling_by_url = await asyncio.to_thread(_spell)

        # Semantic similarity / low relevance (Pattern J) — needs an embeddings
        # provider; silently skipped when none is configured.
        embed_report: dict[str, Any] = {}
        if config.get("embeddings_enrich"):
            from sentinelseo.ai import embeddings as _emb

            if _emb.is_configured():
                def _embed() -> dict[str, Any]:
                    pairs = [(u.address, (getattr(u, "main_text", "") or "")[:6000])
                             for u in urls if (getattr(u, "main_text", "") or "").strip()]
                    if not pairs:
                        return {}
                    vecs = _emb.embed_texts([t for _a, t in pairs])
                    if not vecs:
                        return {}
                    if len(vecs) != len(pairs):
                        return {}   # mis-aligned batch — don't attribute vectors wrongly
                    by_url = {a: v for (a, _t), v in zip(pairs, vecs, strict=False)}
                    # The threshold is a free-text UI field; a stray character must
                    # skip embeddings, not crash the whole audit.
                    try:
                        thr = float(config.get("embeddings_similarity_threshold", 0.92) or 0.92)
                    except (TypeError, ValueError):
                        thr = 0.92
                    return {
                        "similar": _emb.find_similar(by_url, thr)[:200],
                        "low_relevance": _emb.find_low_relevance(by_url)[:200],
                    }

                embed_report = await asyncio.to_thread(_embed)

        # Group render diffs (response-vs-rendered element changes) per URL.
        render_by_url: dict[str, list[dict[str, str]]] = {}
        for d in diffs:
            render_by_url.setdefault(d.url, []).append({"element": d.element, "state": d.state})

        active_tasks[crawl_id].update(status="Storing Crawl Data...", progress=60, phase="store")

        # Custom extraction (site-wide scraper) — opt-in; only runs when the
        # profile defines extractors/searches, so the default crawl stays lean.
        extractors = config.get("custom_extractors") or []
        searches = config.get("custom_searches") or []
        custom_by_url: dict[str, Any] = {}
        if extractors or searches:
            from sentinelseo.crawl.custom_extract import run_custom_extraction
            for u in urls:
                if u.html_response:
                    custom_by_url[u.address] = run_custom_extraction(
                        u.html_response, extractors, searches
                    )

        db = SessionLocal()

        crawl_record = db.query(Crawl).filter(Crawl.id == crawl_id).first()
        if crawl_record:
            crawl_record.url_count = len(urls)
            if embed_report:
                crawl_record.embeddings_report = embed_report
            db.commit()

        # --- Agentic Web readiness (origin-level) ---------------------------
        # Probes the site ROOT only — well-known paths, response headers, DNS —
        # so this is a fixed ~25 requests whether the crawl found 6 pages or
        # 100,000. Deliberately additive: a failure here must never fail the
        # audit, so the whole block degrades to "no agentic data".
        active_tasks[crawl_id].update(
            status="Checking agentic readiness...", progress=72, phase="agentic")
        try:
            from sentinelseo.agentic import run_agentic_audit
            _pw = None
            _agentic_browser = None
            try:
                if js_render:
                    from playwright.async_api import async_playwright
                    _pw = await async_playwright().start()
                    from sentinelseo.crawl.browser import launch_chromium
                    _agentic_browser = await launch_chromium(_pw, headless=True)
                agentic_rep = await run_agentic_audit(
                    target_url,
                    browser=_agentic_browser,
                    stack=str(config.get("stack") or ""),
                )
                if crawl_record:
                    crawl_record.agentic_report = agentic_rep.to_dict()
                    db.commit()
            finally:
                if _agentic_browser is not None:
                    await _agentic_browser.close()
                if _pw is not None:
                    await _pw.stop()
        except Exception as exc:
            # Surface it rather than swallowing: a silently missing section is
            # indistinguishable from a site that simply scored zero.
            active_tasks[crawl_id]["agentic_error"] = type(exc).__name__

        # Storage gates (SF Pattern A "store" side / Pattern B).
        _store_headers = config.get("extract_http_headers", True)
        _store_cookies = config.get("extract_cookies", False)
        _store_html = config.get("store_html", False)
        _store_rendered = config.get("store_rendered_html", False)
        # Respect noindex / canonical (SF Advanced): the page was still crawled and
        # its links followed (the graph/authority above used it), but it's hidden
        # from the stored results — so it never appears in the UI.
        _respect_noindex = bool(config.get("respect_noindex"))
        _respect_canonical = bool(config.get("respect_canonical"))

        def _hidden(u: Any) -> bool:
            if _respect_noindex and "noindex" in (
                (u.meta_robots or "") + " " + (u.x_robots or "")
            ).lower():
                return True
            if _respect_canonical and u.canonical:
                from sentinelseo.crawl.fetcher import normalize_url as _nz
                if _nz(u.canonical) != _nz(u.address):
                    return True
            return False

        for u in urls:
            if _hidden(u):
                continue
            db.add(URL(
                crawl_id=crawl_id,
                address=u.address,
                status=u.status,
                redirect_chain=u.redirect_chain,
                title=u.title or "",
                meta_desc=u.meta_desc,
                canonical=u.canonical,
                meta_robots=u.meta_robots,
                x_robots=u.x_robots,
                word_count=u.word_count,
                readability=u.readability,
                text_to_code=u.text_to_code,
                forms_count=u.forms_count,
                microdata_types=u.microdata_types,
                rdfa_types=u.rdfa_types,
                last_modified=(u.headers or {}).get("last-modified"),
                custom_data=custom_by_url.get(u.address),
                prev_url=u.prev_url,
                next_url=u.next_url,
                amp_url=u.amp_url,
                mobile_alternate=u.mobile_alternate,
                cookies=_cookie_names((u.headers or {}).get("set-cookie")) if _store_cookies else [],
                pagerank=_pr_by_url.get(u.address),
                content_hash=u.content_hash,
                near_dup_cluster=u.near_dup_cluster,
                ttfb=u.ttfb,
                size=u.size,
                inlink_count=u.inlink_count,
                outlink_count=u.outlink_count,
                indexable=u.indexable,
                indexability_reason=u.indexability_reason,
                depth=u.depth,
                lcp_s=u.lcp_s,
                cls=u.cls,
                inp_ms=u.inp_ms,
                gsc_impressions=(gsc_data.get(u.address) or {}).get("impressions"),
                gsc_clicks=(gsc_data.get(u.address) or {}).get("clicks"),
                render_diff=render_by_url.get(u.address, []),
                internal_links=u.internal_links,
                h1=u.h1,
                h2=u.h2,
                images=[img.__dict__ for img in u.images],
                jsonld=u.jsonld,
                headers=u.headers if _store_headers else {},
                raw_html=(u.html_response or "") if _store_html else None,
                rendered_html=u.html_render if _store_rendered else None,
                pdf_properties=getattr(u, "pdf_properties", None) or None,
                segment=getattr(u, "segment", None),
                ga4=ga4_by_url.get(u.address) or None,
                spelling=spelling_by_url.get(u.address) or None,
                js_errors=(getattr(u, "js_errors", None) or None),
            ))
        # Persist the swept sub-resources (CSS/JS/media) for the Resources view.
        for r in getattr(crawler, "resources", []) or []:
            db.add(Resource(
                crawl_id=crawl_id, url=r.url, type=r.type, status=r.status,
                content_type=r.content_type, size=r.size,
                ref_count=getattr(r, "ref_count", 0),
            ))
        db.commit()

        active_tasks[crawl_id].update(status="Running Audit Engine...", progress=80, phase="audit")

        robots_txt, probe, sitemap_files, llms, sitemap_meta = await _enrich_site(
            target_url, urls, crawler
        )
        spam_domains = {
            str(d).strip().lower()
            for d in (config.get("spam_domains") or [])
            if str(d).strip()
        }

        pages: dict[str, CrawlContext] = {}
        for u in urls:
            pages[u.address] = CrawlContext(
                url=u.address,
                title=u.title or "",
                url_row=u,
                render_diffs=[d for d in diffs if d.url == u.address],
                images=u.images,
                structured_data=u.jsonld,
                raw_html=u.html_response or "",
                rendered_html=u.html_render,
                external_status=dict(crawler.external_cache),
                spam_domains=spam_domains,
            )

        site = SiteContext(
            base_url=target_url,
            pages=pages,
            robots_txt=robots_txt,
            robots_txt_status=int(probe.get("robots_status") or 404),
            robots_txt_content_type=str(probe.get("robots_content_type") or "text/plain"),
            cert_days_valid=probe.get("cert_days_valid"),
            probe=probe,
            sitemap_files=sitemap_files,
            llms_txt_status=llms["status"],
            llms_txt_content=llms["content"],
            llms_txt_links=llms["links"],
            has_h1_in_llms_txt=llms["has_h1"],
            external_status=dict(crawler.external_cache),
            external_redirects=dict(crawler.external_redirects),
            sitemap_errors=list(sitemap_meta.get("errors") or []),
            sitemap_lastmods=dict(sitemap_meta.get("lastmods") or {}),
            sitemap_image_pages=set(sitemap_meta.get("image_pages") or set()),
            sitemap_hreflang=dict(sitemap_meta.get("hreflang") or {}),
            config=config,
        )

        if active_tasks.get(crawl_id, {}).get("cancelled"):
            active_tasks[crawl_id].update(
                status="Cancelled", progress=0, phase="cancelled", active=[]
            )
            return
        findings = await asyncio.to_thread(run_audit, site)

        _db_urls = db.query(URL).filter(URL.crawl_id == crawl_id).all()
        url_map = {u.address: u.id for u in _db_urls}
        # Ignore Non-Indexable URLs for Issues (SF Advanced): when on, an issue that
        # only affects non-indexable pages is dropped.
        _ignore_ni = bool(config.get("ignore_non_indexable_issues"))
        _indexable_ids = {u.id for u in _db_urls if u.indexable} if _ignore_ni else None

        # Group findings by check_id (one Issue row per check).
        order = {"Info": 1, "Low": 2, "Medium": 3, "High": 4, "Critical": 5}
        grouped: dict[str, Any] = {}
        for finding in findings:
            existing = grouped.get(finding.check_id)
            if existing is None:
                grouped[finding.check_id] = finding
            else:
                existing.affected_urls = list(
                    set(existing.affected_urls) | set(finding.affected_urls)
                )
                if order.get(finding.severity, 0) > order.get(existing.severity, 0):
                    existing.severity = finding.severity

        for finding in grouped.values():
            affected_url_ids = [
                url_map[a] for a in finding.affected_urls if a in url_map
            ]
            if _indexable_ids is not None and affected_url_ids and not any(
                i in _indexable_ids for i in affected_url_ids
            ):
                continue   # every affected page is non-indexable → skip the issue
            db.add(Issue(
                crawl_id=crawl_id,
                check_id=finding.check_id,
                severity=finding.severity,
                tier=finding.tier,
                affected_url_ids=affected_url_ids,
                evidence=finding.evidence,
                why_it_matters=finding.why_it_matters,
                recommended_fix=finding.recommended_fix,
            ))
        db.commit()

        active_tasks[crawl_id].update(status="Complete", progress=100, phase="complete")
    except Exception as e:
        active_tasks[crawl_id] = {"status": f"Failed: {str(e)}", "progress": 0, "phase": "failed"}
    finally:
        if db is not None:
            db.close()

DEFAULT_CRAWL_SETTINGS: dict[str, Any] = {
    "user_agent": "ScrawlyBot/1.0",
    "concurrency": 8,
    "max_depth": 3,
    "js_render": True,
    "respect_robots": True,
    "render_sample": 0,  # 0 = render every page; N = render first N pages only
    "include_patterns": "",
    "exclude_patterns": "",
    "wp_url": "",             # Scrawly Connector: target site URL
    "wp_connection_key": "",  # Scrawly Connector: connection key from the plugin
    # AI provider for fix suggestions (pluggable: Anthropic / OpenAI-compatible).
    "ai_provider": "",        # preset name (anthropic/openai/deepseek/openrouter/glm/nara/custom)
    "ai_kind": "openai",      # wire format: openai | anthropic
    "ai_base_url": "",
    "ai_model": "",
    "ai_api_key": "",         # secret — masked on GET, preserved on partial PUT
    # White-label report branding (applied to the exported HTML audit report).
    "report_brand_name": "",
    "report_brand_color": "#6366f1",
    "report_brand_logo": "",
    "report_brand_contact": "",
    # WS9: display language (auto = OS locale), number/date style and network mode.
    "language": "auto",
    "persian_digits": False,
    "jalali_dates": False,
    "offline_mode": False,
    "proxy_url": "",
}

def _load_settings() -> dict[str, Any]:
    from sentinelseo.db.models import AppSettings
    db = SessionLocal()
    row = db.query(AppSettings).filter(AppSettings.id == 1).first()
    data = dict(row.data) if row and row.data else {}
    db.close()
    return {**DEFAULT_CRAWL_SETTINGS, **data}

_SECRET_KEYS = (
    "ai_api_key", "wp_connection_key", "embed_api_key",
    "scrawly_moz_access_id", "scrawly_moz_secret_key",
    "scrawly_ahrefs_token", "scrawly_majestic_key",
)

def _same_host(a: str, b: str) -> bool:
    """True when two addresses point at the same host (empty counts as unset)."""
    from urllib.parse import urlparse

    def host(u: str) -> str:
        u = u.strip()
        if u and "://" not in u:
            u = "https://" + u
        return (urlparse(u).hostname or "").lower().removeprefix("www.")

    return host(a) == host(b)

def _ai_config() -> dict[str, Any]:
    """AI provider config — UI settings first, then SCRAWLY_AI_* env vars."""
    s = _load_settings()
    return {
        "kind": s.get("ai_kind") or os.environ.get("SCRAWLY_AI_KIND") or "openai",
        "base_url": s.get("ai_base_url") or os.environ.get("SCRAWLY_AI_BASE_URL") or "",
        "model": s.get("ai_model") or os.environ.get("SCRAWLY_AI_MODEL") or "",
        "api_key": s.get("ai_api_key") or os.environ.get("SCRAWLY_AI_KEY") or "",
    }

_AI_SYSTEM_PROMPT = (
    "You are Scrawly's audit analyst, embedded in a self-hosted technical-SEO "
    "crawler. You have two jobs and no others:\n"
    "1. Analyse and explain the CURRENT audit using only the data provided below "
    "(counts, health score, issues, segments). Cite concrete numbers; never "
    "invent data that is not present.\n"
    "2. Explain how to use Scrawly's features: crawling and config profiles, the "
    "Dashboard, Site Explorer, Resources, SERP, Issues & fixes, Compare, and "
    "integrations.\n"
    "If asked about anything unrelated to this audit or to Scrawly, briefly "
    "decline and steer back. Be concise, specific and practical."
)

def _ai_context_digest(crawl_id: int) -> str:
    """Build a compact, token-bounded text digest of a crawl for the assistant.

    Reuses the dashboard aggregation and the grouped issue list so the model
    sees the same numbers the UI shows. Never includes secrets."""
    from sentinelseo.web.routers.crawls import get_dashboard, get_issues

    try:
        d = get_dashboard(crawl_id)
    except Exception:  # noqa: BLE001
        return "No audit is currently loaded."
    t = d.get("totals", {})
    sev = d.get("severity", {})
    sc = d.get("status_classes", {})
    lines = [
        f"CURRENT AUDIT — crawl #{crawl_id} · {d.get('target_url') or 'unknown target'}",
        f"Pages crawled: {t.get('urls', 0)} | indexable: {t.get('indexable', 0)} "
        f"({d.get('indexable_pct', 0)}%) | broken (4xx/5xx): {t.get('broken', 0)} "
        f"| avg depth: {t.get('avg_depth', 0)}",
        f"Health score: {d.get('health_score', 0)}/100",
        f"Response codes: 2xx={sc.get('2xx', 0)} 3xx={sc.get('3xx', 0)} "
        f"4xx={sc.get('4xx', 0)} 5xx={sc.get('5xx', 0)}",
        f"Issues: {t.get('issues', 0)} total — Critical {sev.get('Critical', 0)}, "
        f"High {sev.get('High', 0)}, Medium {sev.get('Medium', 0)}, "
        f"Low {sev.get('Low', 0)}, Info {sev.get('Info', 0)}",
    ]
    cats = d.get("issue_categories", [])
    if cats:
        lines.append(
            "Issue categories: "
            + ", ".join(f"{c['category']} ({c['count']})" for c in cats[:8])
        )
    segs = d.get("segments", [])
    if segs:
        lines.append(
            "Segments: " + ", ".join(f"{s['name']} ({s['count']})" for s in segs[:8])
        )

    # Top issues by severity (grouped per check), capped for the token budget.
    try:
        issues = get_issues(crawl_id)
    except Exception:  # noqa: BLE001
        issues = []
    rank = {"Critical": 5, "High": 4, "Medium": 3, "Low": 2, "Info": 1}
    issues.sort(key=lambda i: rank.get(i.get("severity", ""), 0), reverse=True)
    if issues:
        lines.append("Top issues:")
        for i in issues[:12]:
            n = len(i.get("affected_url_ids") or [])
            why = (i.get("why_it_matters") or "").strip()
            lines.append(
                f"- [{i.get('severity')}] {i.get('title')} "
                f"(affects {n} page{'s' if n != 1 else ''}). {why}"[:220]
            )
    return "\n".join(lines)

def _profile_public(p: ConfigProfile) -> dict[str, Any]:
    return {
        "id": p.id,
        "name": p.name,
        "data": {**CRAWL_CONFIG_DEFAULTS, **(p.data or {})},
        "is_default": p.is_default,
        "is_preset": p.is_preset,
    }

def _preset_for(stack: str, subcategory: str) -> dict[str, Any]:
    """Map a detected stack to its crawl-config preset + a human label."""
    from sentinelseo.crawl.presets import get_presets, resolve

    cat = get_presets()
    known = cat.get(stack)
    if not known:
        stack, subcategory = "generic", ""
        known = cat.get("generic", {})
    label = known.get("label", stack.title())
    sub_label = known.get("subcategories", {}).get(subcategory, "")
    return {
        "stack": stack,
        "subcategory": subcategory,
        "label": label,
        "subcategory_label": sub_label,
        "config": resolve(stack, subcategory),
    }

def _resolve_public_config(data: dict[str, Any], preset: dict[str, Any]) -> dict[str, Any]:
    """Build a crawl config for a public audit: saved defaults <- detected preset
    <- any per-run overrides the user tweaked in the customize panel."""
    settings = {**CRAWL_CONFIG_DEFAULTS, **_load_settings()}
    pc = preset.get("config") or {}
    if "exclude_patterns" in pc:
        settings["exclude_patterns"] = pc["exclude_patterns"]
    if "js_render" in pc:
        settings["js_render"] = pc["js_render"]
    _keys = [
        "js_render", "concurrency", "max_depth", "user_agent", "respect_robots",
        "render_sample", "include_patterns", "exclude_patterns",
        "max_pages", "max_requests_per_sec", "max_url_length",
        "max_query_params", "max_links_per_page", "max_folder_depth", "max_redirects",
        "render_timeout_s", "discover_sitemap", "sitemap_only",
    ]
    config = {k: data.get(k, settings[k]) for k in _keys}
    # Public audits are read-only recon: no enrichment that needs private keys.
    config["psi_enrich"] = False
    config["gsc_enrich"] = False
    config["psi_sample"] = 0
    config["custom_extractors"] = []
    config["custom_searches"] = []
    # Ceiling on a single quick audit. The managed edition can sit behind shared
    # infrastructure, so an anonymous submit is kept small there; the Free
    # edition runs only on the user's own machine, so the user decides.
    ceiling = PUBLIC_AUDIT_MAX_PAGES_FREE if edition.is_free() else 500
    config["max_pages"] = max(1, min(int(config.get("max_pages") or 200), ceiling))
    return config

def _crawl_health(db: Any, crawl_id: int) -> int | None:
    """The 0-100 composite health score for a crawl, using the same model as the
    dashboard (page-coverage of serious issues + indexability + broken pages).
    None while the crawl has no pages yet (still running / empty)."""
    from sentinelseo.audit.health import compute_health
    total = db.query(URL).filter(URL.crawl_id == crawl_id).count()
    if total == 0:
        return None
    indexable = db.query(URL).filter(
        URL.crawl_id == crawl_id, URL.indexable.is_(True)).count()
    broken = db.query(URL).filter(
        URL.crawl_id == crawl_id, URL.status >= 400).count()
    issues = db.query(Issue).filter(Issue.crawl_id == crawl_id).all()
    return compute_health(total, indexable, broken, issues)

_CATEGORY_BY_LETTER = {
    **dict.fromkeys("ABCKL", "Indexability"),
    **dict.fromkeys("DEIJ", "Content & Meta"),
    **dict.fromkeys("FGTU", "Links"),
    **dict.fromkeys("NOMQPH", "Performance"),
    **dict.fromkeys("RSVW", "GEO & Config"),
}

def _category_for(check_id: str) -> str:
    return _CATEGORY_BY_LETTER.get(check_id[:1].upper(), "Other")

def _url_template(url: str) -> str:
    """Cluster a URL into a template pattern (FR-A3): numeric ids -> {id},
    4-digit years -> {year}, long hex/slugs -> {slug}."""
    import re as _re
    from urllib.parse import urlparse

    segs = []
    for s in urlparse(url).path.strip("/").split("/"):
        if not s:
            continue
        if s.isdigit():
            segs.append("{year}" if _re.fullmatch(r"\d{4}", s) else "{id}")
        elif _re.fullmatch(r"[0-9a-f]{8,}", s):
            segs.append("{id}")
        elif "-" in s and len(s) > 12:
            segs.append("{slug}")
        else:
            segs.append(s)
    return "/" + "/".join(segs) if segs else "/"

_SEVERITY_ORDER = ["Critical", "High", "Medium", "Low", "Info"]

def _report_unavailable_page() -> HTMLResponse:
    """A friendly page for a report whose crawl no longer exists (e.g. a public
    audit that retention has replaced with a newer one), opened in its own tab."""
    html = (
        "<!doctype html><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Report unavailable</title>"
        "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;"
        "font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;"
        "background:#0b0d12;color:#e5e7eb}.box{max-width:420px;text-align:center;padding:32px}"
        "h1{font-size:20px;margin:0 0 8px}p{color:#9aa4b2;line-height:1.6;margin:0}"
        ".mk{width:44px;height:44px;border-radius:12px;margin:0 auto 16px;"
        "background:linear-gradient(135deg,#6366f1,#a855f7)}</style>"
        "<div class='box'><div class='mk'></div>"
        "<h1>This report is no longer available</h1>"
        "<p>The audit it was built from has been replaced by a newer one. "
        "Run the audit again to get a fresh report.</p></div>"
    )
    return HTMLResponse(content=html, status_code=404)

def _get_wp_fixer(client_id: int | None = None) -> Any:
    """Instantiate the WordPress fixer.

    Prefers the **Scrawly Connector plugin** using the *client's own* connection
    (each client is set up via its own wizard), then falls back to a global
    connection in settings/env, then to Application Password / JWT.
    """
    from sentinelseo.wp.connector import ScrawlyConnectorClient
    from sentinelseo.wp.fixes import WPFixer

    # 1. Per-client connection (the primary, wizard-driven path).
    if client_id is not None:
        db = SessionLocal()
        client = db.query(Client).filter(Client.id == client_id).first()
        db.close()
        if client and client.wp_connection_key:
            base = client.wp_url or client.base_url
            return WPFixer(ScrawlyConnectorClient(base, client.wp_connection_key))

    # 2. Global connection (single-site fallback).
    settings = _load_settings()
    wp_url = settings.get("wp_url") or os.environ.get("SCRAWLY_WP_URL")
    conn_key = settings.get("wp_connection_key") or os.environ.get("SCRAWLY_WP_KEY")

    if wp_url and conn_key:
        return WPFixer(ScrawlyConnectorClient(wp_url, conn_key))

    # Fallback: core REST with Application Password / JWT.
    from sentinelseo.wp.client import WPClient
    user = os.environ.get("SCRAWLY_WP_USER")
    pw = os.environ.get("SCRAWLY_WP_APP_PASS")
    if not (wp_url and user and pw and os.environ.get("SCRAWLY_ENCRYPTION_KEY")):
        raise HTTPException(
            status_code=400,
            detail="WordPress not connected. Install the Scrawly Connector plugin and "
            "paste its Site URL + Connection Key in Settings (or configure an "
            "Application Password).",
        )
    return WPFixer(WPClient(wp_url, user, pw))

_FIX_PROMPTS: dict[str, str] = {
    "title": "Write one SEO-optimized <title> (50-60 characters, include the primary keyword, no site name padding). Return ONLY the title text.",
    "meta_desc": "Write one detailed meta description (about 160 to 320 characters) that summarizes the page and names its key products, services, people and topics, so both search engines and AI assistants understand and can recommend it. Plain, factual sentences, no keyword stuffing. Return ONLY the description.",
    "canonical": "Return the correct canonical URL for this page (usually its own clean https URL). Return ONLY the URL.",
    "anchor": "Suggest concise, descriptive anchor text (2-6 words; never 'click here'/'read more') for a link on this page. Return ONLY the anchor text.",
    "alt": "Write concise descriptive alt text for the page's main image (<=125 chars, no 'image of'). Return ONLY the alt text.",
    "robots": "Recommend the correct robots meta directive (e.g. 'index, follow'). Return ONLY the value.",
    "h1": "Write one clear, keyword-relevant H1 heading for this page. Return ONLY the heading.",
}

def _issue_spec_title(check_id: str) -> str:
    load_all_checks()
    from sentinelseo.checks.registry import get_all_checks
    allc = get_all_checks()
    site = get_site_level_checks()
    if check_id in allc:
        return allc[check_id][0].title
    if check_id in site:
        return site[check_id][0].title
    return check_id

_GUIDANCE_PLAN: dict[str, Any] = {"field": "", "label": "recommended action",
                                  "mode": "guidance", "ai": False}

_AGENT_PLANS: dict[str, dict[str, Any]] = {}

for _ids, _plan in (
    (("D01", "D02", "D03", "D04"),
     {"field": "title", "label": "page title", "mode": "apply", "ai": True}),
    (("D07", "D08", "D09", "D10"),
     {"field": "meta_desc", "label": "meta description", "mode": "apply", "ai": True}),
    (("C01", "C09"),
     {"field": "canonical", "label": "canonical URL", "mode": "apply", "ai": False}),
    (("H01", "H03"),
     {"field": "alt", "label": "image alt text", "mode": "suggest", "ai": True}),
    (("D12", "D14"),
     {"field": "h1", "label": "H1 heading", "mode": "suggest", "ai": True}),
    (("F05", "F06"),
     {"field": "anchor", "label": "anchor text", "mode": "suggest", "ai": True}),
):
    for _cid in _ids:
        _AGENT_PLANS[_cid] = _plan

def _fix_field_plan(check_id: str) -> dict[str, Any]:
    """The fix agent's plan for an issue, looked up by its check id."""
    return dict(_AGENT_PLANS.get((check_id or "").upper(), _GUIDANCE_PLAN))

def _self_canonical(url: str) -> str:
    """A page's own clean canonical URL: force https, drop the fragment."""
    from urllib.parse import urlparse, urlunparse
    p = urlparse(url)
    return urlunparse(("https", p.netloc, p.path or "/", "", p.query, ""))

def _agent_fix_value(cfg: dict[str, Any], field: str, row: Any, issue: Any, title: str) -> str:
    # Deterministic fixes — no AI needed, so these work with just the connector.
    if field == "robots":
        return "index, follow"
    if field == "canonical":
        return _self_canonical(row.address)

    from sentinelseo.ai.provider import ai_complete
    ctx = [f"URL: {row.address}"]
    if row.title:
        ctx.append(f"Current title: {row.title}")
    if row.h1:
        ctx.append(f"H1: {', '.join(row.h1) if isinstance(row.h1, list) else row.h1}")
    if row.meta_desc:
        ctx.append(f"Current meta description: {row.meta_desc}")
    if row.word_count:
        ctx.append(f"Word count: {row.word_count}")
    ctx.append(f"SEO issue to fix: {title} — {issue.recommended_fix or issue.why_it_matters or ''}")
    instruction = _FIX_PROMPTS.get(
        field, "Suggest the best value to resolve this SEO issue. Return ONLY the value."
    )
    system = (
        "You are an expert technical-SEO editor. Return ONLY the requested value — "
        "no preamble, no explanation, no markdown, no surrounding quotes."
    )
    val = ai_complete(cfg, system, f"{instruction}\n\nPage context:\n" + "\n".join(ctx))
    return val.strip().strip('"').strip("'").strip()

def _apply_meta_fix(db: Any, fixer: Any, issue: Any, url: str, field: str, value: str) -> int:
    """Write one guarded meta fix to WordPress (I2: snapshot → Fix row → write)."""
    post_id = fixer.client.resolve_post_id(url)
    if post_id is None:
        raise ValueError("Could not resolve a WordPress post for that URL.")
    args = {"post_id": post_id, "field": field, "new_value": value, "tier": issue.tier, "url": url}
    before = fixer.snapshot("meta", args)
    fix = Fix(
        issue_id=issue.id, check_id=issue.check_id, tier=issue.tier,
        before_state=before, after_state={}, applied_by="agent",
    )
    db.add(fix)
    db.commit()
    db.refresh(fix)
    fix_id = int(fix.id)
    token = fixer.commit_write(before)  # may raise → caller records the failure
    fix.before_state = token
    fix.after_state = args
    db.commit()
    return fix_id

SERP_TITLE_PX = 580

SERP_DESC_PX = 990

def _serp_row(url: str, title: str, description: str) -> dict[str, Any]:
    """Pixel and character measurements for one title/description, plus a simple
    'enough detail for AI' signal. Pure text measurement, no fetching."""
    from sentinelseo.checks._util import metadesc_pixel_width, pixel_width

    t, d = (title or "").strip(), (description or "").strip()
    t_px, d_px = pixel_width(t), metadesc_pixel_width(d)
    return {
        "url": url,
        "title": t,
        "description": d,
        "title_px": t_px,
        "title_chars": len(t),
        "title_truncated": t_px > SERP_TITLE_PX,
        "desc_px": d_px,
        "desc_chars": len(d),
        "desc_truncated": d_px > SERP_DESC_PX,
        "title_limit_px": SERP_TITLE_PX,
        "desc_limit_px": SERP_DESC_PX,
        # Enough context for AI assistants? A very short or empty description gives
        # an AI little to read or cite. About 120+ characters of real summary is a
        # healthy floor; empty is the worst case.
        "desc_ai_thin": len(d) < 120,
    }

_SERP_GEN_SYSTEM = (
    "You are an expert in SEO and AI-search optimization. You write page titles and "
    "meta descriptions that help a page rank on Google and get understood and cited "
    "by AI assistants such as ChatGPT, Perplexity and Google AI Overviews. You reply "
    "with a single JSON object and nothing else."
)

def _extract_page_text(html: str, max_chars: int = 3500) -> dict[str, str]:
    """Pull the title, meta description, main heading and readable body text from a
    page so the AI has real content to summarize."""
    from selectolax.lexbor import LexborHTMLParser

    tree = LexborHTMLParser(html or "")
    title_node = tree.css_first("title")
    h1_node = tree.css_first("h1")
    meta = ""
    for m in tree.css("meta"):
        if (m.attributes.get("name") or "").lower() == "description":
            meta = (m.attributes.get("content") or "").strip()
            break
    for tag in tree.css("script, style, noscript, nav, footer, header, template, svg"):
        tag.decompose()
    body = tree.body
    text = body.text(separator=" ", strip=True) if body else ""
    text = re.sub(r"\s+", " ", text or "")[:max_chars]
    return {
        "title": (title_node.text(strip=True) if title_node else "") or "",
        "h1": (h1_node.text(strip=True) if h1_node else "") or "",
        "meta": meta,
        "text": text,
    }

def _serp_gen_prompt(url: str, page: dict[str, str]) -> str:
    return (
        "Write a better title and meta description for this web page.\n\n"
        f"Web address: {url}\n"
        f"Current title: {page.get('title') or '(none)'}\n"
        f"Current description: {page.get('meta') or '(none)'}\n"
        f"Main heading: {page.get('h1') or '(none)'}\n"
        f"Page content:\n{page.get('text') or '(none)'}\n\n"
        "Rules:\n"
        "- title: clear and specific, ideally under 60 characters, with the main "
        "topic first. It should read well when an AI cites the page.\n"
        "- description: a detailed, factual summary of what the page offers. Name the "
        "key things on the page (products, services, people, places, topics) so an AI "
        "assistant has enough context to understand and recommend it. Write 2 to 4 "
        "plain sentences, roughly 160 to 320 characters. Do not repeat keywords.\n"
        'Reply with only this JSON: {"title": "...", "description": "..."}'
    )

def _parse_serp_json(raw: str) -> dict[str, str]:
    """Pull {title, description} out of the model's reply, tolerating code fences
    or surrounding prose."""
    s = (raw or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```$", "", s).strip()
    match = re.search(r"\{.*\}", s, re.DOTALL)
    if match:
        s = match.group(0)
    try:
        obj = json.loads(s)
    except Exception:
        return {"title": "", "description": ""}
    return {
        "title": str(obj.get("title", "")).strip(),
        "description": str(obj.get("description", "")).strip(),
    }

_COMPARE_FIELDS: list[tuple[str, str]] = [
    ("status", "Status"),
    ("title", "Title"),
    ("meta_desc", "Meta description"),
    ("canonical", "Canonical"),
    ("indexable", "Indexable"),
    ("word_count", "Word count"),
    ("segment", "Segment"),
]

def _url_diff(rows1: list[URL], rows2: list[URL]) -> dict[str, Any]:
    """SF Compare mode, URL side: what appeared, vanished, or changed between two
    crawls. `previous` = rows1, `latest` = rows2."""
    by1 = {u.address: u for u in rows1}
    by2 = {u.address: u for u in rows2}
    new = sorted(set(by2) - set(by1))
    missing = sorted(set(by1) - set(by2))

    changed: list[dict[str, Any]] = []
    for addr in sorted(set(by1) & set(by2)):
        a, b = by1[addr], by2[addr]
        deltas = []
        for field, label in _COMPARE_FIELDS:
            before, after = getattr(a, field, None), getattr(b, field, None)
            if before != after:
                deltas.append({"field": field, "label": label,
                               "before": before, "after": after})
        if deltas:
            changed.append({"address": addr, "changes": deltas})
    return {
        "new": [{"address": a, "status": by2[a].status} for a in new],
        "missing": [{"address": a, "status": by1[a].status} for a in missing],
        "changed": changed,
        "summary": {
            "previous_urls": len(rows1), "latest_urls": len(rows2),
            "new": len(new), "missing": len(missing), "changed": len(changed),
        },
    }

def _app_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("sentinelseo")
    except PackageNotFoundError:
        return "dev"

def _attachment_header(filename: str) -> str:
    """Content-Disposition for a download. HTTP headers are latin-1, so a Unicode
    name (an IDN host like bücher.de) gets an ASCII fallback plus RFC 5987
    ``filename*`` instead of crashing the response."""
    from urllib.parse import quote

    ascii_name = filename.encode("ascii", "ignore").decode("ascii").replace('"', "") or "download"
    if ascii_name == filename:
        return f'attachment; filename="{filename}"'
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"

def _boot_script() -> str:
    """Globals the UI reads before it starts (which edition is running)."""
    script = f"window.SCRAWLY_EDITION={json.dumps(edition.current())};"
    return script

def _mount_static_ui(app: Any) -> None:

    from fastapi.responses import HTMLResponse
    from fastapi.staticfiles import StaticFiles

    dist = Path(__file__).resolve().parents[3] / "ui" / "dist"
    index = dist / "index.html"
    if not (dist.is_dir() and index.exists()):
        return

    # No Vite in a packaged build, so the boot script is injected into index.html.
    boot = _boot_script()

    def _served_index() -> str:
        return index.read_text(encoding="utf-8").replace(
            "</head>", f"<script>{boot}</script></head>", 1)

    @app.get("/", response_class=HTMLResponse)  # type: ignore[untyped-decorator]
    def _index() -> str:
        return _served_index()


    app.mount("/", StaticFiles(directory=str(dist), html=True), name="ui")


# --- Late-bound wrappers so tests can monkeypatch sentinelseo.web.api --------
async def api_do_audit(*args: Any, **kwargs: Any) -> Any:
    import inspect

    import sentinelseo.web.api as api_mod

    result: Any = api_mod.do_audit(*args, **kwargs)
    if inspect.isawaitable(result):
        return await result
    return result


def api_ai_config() -> dict[str, Any]:
    import sentinelseo.web.api as api_mod
    return api_mod._ai_config()


def api_get_wp_fixer(client_id: int | None = None) -> Any:
    import sentinelseo.web.api as api_mod
    return api_mod._get_wp_fixer(client_id)


__all__ = [
    "Any",
    "CRAWL_CONFIG_DEFAULTS",
    "Client",
    "ConfigProfile",
    "Crawl",
    "CrawlContext",
    "Crawler",
    "DEFAULT_CRAWL_SETTINGS",
    "Fix",
    "HTMLResponse",
    "HTTPException",
    "Issue",
    "PUBLIC_AUDIT_MAX_PAGES_FREE",
    "PUBLIC_CLIENT_NAME",
    "Path",
    "Request",
    "Resource",
    "SERP_DESC_PX",
    "SERP_TITLE_PX",
    "SessionLocal",
    "SiteContext",
    "URL",
    "_AGENT_PLANS",
    "_AI_SYSTEM_PROMPT",
    "_CATEGORY_BY_LETTER",
    "_COMPARE_FIELDS",
    "_ENGINE_WIRED_KEYS",
    "_FIX_PROMPTS",
    "_GOOGLEBOT_MOBILE_UA",
    "_GUIDANCE_PLAN",
    "_PROFILE_PRESETS",
    "_SECRET_KEYS",
    "_SERP_GEN_SYSTEM",
    "_SEVERITY_ORDER",
    "_agent_fix_value",
    "_ai_config",
    "_ai_context_digest",
    "_app_version",
    "_apply_extraction_gates",
    "_apply_meta_fix",
    "_apply_segments",
    "_attachment_header",
    "_boot_script",
    "_category_for",
    "_client_public",
    "_compute_link_graph",
    "_cookie_names",
    "_crawl_health",
    "_crawl_owner",
    "_enrich_site",
    "_extract_page_text",
    "_fix_field_plan",
    "_get_wp_fixer",
    "_issue_spec_title",
    "_load_settings",
    "_mount_static_ui",
    "_normalize_target",
    "_parse_serp_json",
    "_parse_sitemap_xml",
    "_parse_url_list",
    "_preset_for",
    "_profile_public",
    "_prune_public_crawls",
    "_public_client",
    "_purge_crawl",
    "_report_unavailable_page",
    "_require_crawl_authz",
    "_resolve_public_config",
    "_same_host",
    "_seed_profiles",
    "_self_canonical",
    "_serp_gen_prompt",
    "_serp_row",
    "_url_diff",
    "_url_template",
    "_verify_token",
    "active_tasks",
    "cancel_crawl_task",
    "api_ai_config",
    "api_do_audit",
    "api_get_wp_fixer",
    "asyncio",
    "crawl_gate",
    "current_owner",
    "do_audit",
    "edition",
    "get_site_level_checks",
    "httpx",
    "json",
    "load_all_checks",
    "load_dotenv",
    "log",
    "os",
    "re",
    "run_audit",
    "set_current_owner",
    "structlog",
]
