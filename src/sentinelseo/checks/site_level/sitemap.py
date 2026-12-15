"""Domain K (site level): sitemap quality checks.

K07 invalid XML / malformed sitemap, K08 lastmod missing or inaccurate,
K09 orphan sitemap URLs, K10 sitemap not updating. K01-K06 live in checks.py.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Iterable, Optional

from sentinelseo.audit.context import SiteContext
from sentinelseo.checks._common import is_root_url, make_finding
from sentinelseo.checks.registry import CheckSpec, Finding
from sentinelseo.checks.site_level.registry import register_site_level

STALE_DAYS = 180
_MAX_DATED_FINDINGS = 25


def _parse_lastmod(value: str) -> Optional[datetime]:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _header_last_modified(row: Any) -> Optional[datetime]:
    headers = getattr(row, "headers", None) or {}
    if not isinstance(headers, dict):
        return None
    for key, value in headers.items():
        if str(key).lower() == "last-modified":
            return _parse_lastmod(str(value))
    return None


@register_site_level(CheckSpec(
    check_id="K07", domain="Sitemap",
    title="Invalid XML / malformed sitemap",
    description="Flags sitemap files that could not be parsed as XML or do not follow the sitemap schema.",
    why_it_matters="Search engines cannot read a malformed sitemap, so none of its URLs are discovered through it.",
    default_severity="High", fix_tier="FLAG", data_source="C",
))
def check_K07(site: SiteContext) -> Iterable[Finding]:
    for err in site.sitemap_errors:
        url = str(err.get("url") or site.base_url)
        yield make_finding(
            "K07", "High", "FLAG", url,
            {"sitemap": url, "error": str(err.get("error") or "")[:300]},
            "A malformed sitemap cannot be read by search engines.",
            "Validate the sitemap with an XML validator, fix the markup, and resubmit it.",
        )


@register_site_level(CheckSpec(
    check_id="K08", domain="Sitemap",
    title="`<lastmod>` missing or clearly inaccurate",
    description="Flags sitemap URLs without <lastmod>, with unparseable or future dates, or with a date older than the page's own Last-Modified header.",
    why_it_matters="Accurate lastmod values tell search engines which pages changed, so they recrawl the right pages first.",
    default_severity="Low", fix_tier="REVIEW", data_source="C",
))
def check_K08(site: SiteContext) -> Iterable[Finding]:
    if not site.sitemap_files:
        return
    now = datetime.now(timezone.utc)
    missing: list[str] = []
    inaccurate: list[dict[str, Any]] = []
    for url, row in ((u, getattr(c, "url_row", None)) for u, c in site.pages.items()):
        if row is None or not getattr(row, "in_sitemap", False):
            continue
        lastmod_raw = site.sitemap_lastmods.get(url)
        if not lastmod_raw:
            missing.append(url)
            continue
        parsed = _parse_lastmod(lastmod_raw)
        if parsed is None:
            inaccurate.append({"url": url, "lastmod": lastmod_raw, "reason": "unparseable"})
            continue
        if parsed > now + timedelta(days=1):
            inaccurate.append({"url": url, "lastmod": lastmod_raw, "reason": "future_date"})
            continue
        header_dt = _header_last_modified(row)
        if header_dt and parsed < header_dt - timedelta(days=1):
            inaccurate.append({
                "url": url, "lastmod": lastmod_raw,
                "last_modified": header_dt.isoformat(), "reason": "older_than_page",
            })
    if missing:
        yield make_finding(
            "K08", "Low", "REVIEW", site.base_url,
            {"missing_lastmod": missing[:20], "count": len(missing)},
            "Sitemap URLs without <lastmod> give search engines no freshness signal.",
            "Add an accurate <lastmod> (W3C datetime) for every sitemap URL.",
        )
    for item in inaccurate[:_MAX_DATED_FINDINGS]:
        yield make_finding(
            "K08", "Low", "REVIEW", str(item["url"]),
            item,
            "An inaccurate <lastmod> makes search engines distrust the sitemap's freshness data.",
            "Set <lastmod> to the date the page actually last changed.",
        )


@register_site_level(CheckSpec(
    check_id="K09", domain="Sitemap",
    title="Orphan sitemap URLs (in sitemap, no inlinks)",
    description="Flags URLs that appear in the XML sitemap but receive no internal links from the crawled pages.",
    why_it_matters="Sitemap-only orphan pages are weakly connected to the site and may be crawled rarely or ranked poorly.",
    default_severity="Low", fix_tier="REVIEW", data_source="C",
))
def check_K09(site: SiteContext) -> Iterable[Finding]:
    for url, ctx in site.pages.items():
        row = getattr(ctx, "url_row", None)
        if row is None or not getattr(row, "in_sitemap", False) or is_root_url(url):
            continue
        inlinks = int(getattr(row, "inlink_count", 0) or 0)
        if inlinks == 0:
            yield make_finding(
                "K09", "Low", "REVIEW", url,
                {"in_sitemap": True, "inlink_count": 0},
                "This sitemap URL has no internal links pointing at it.",
                "Link to the page from relevant pages, or remove it from the sitemap if it is not meant to be found.",
            )


@register_site_level(CheckSpec(
    check_id="K10", domain="Sitemap",
    title="Sitemap not auto-updating (stale vs new content)",
    description="Flags sitemaps whose lastmod values lag behind the pages' Last-Modified headers, or that have gone stale while content changed.",
    why_it_matters="A sitemap that stops updating slows down discovery of new or changed pages.",
    default_severity="Low", fix_tier="FLAG", data_source="C",
))
def check_K10(site: SiteContext) -> Iterable[Finding]:
    if not site.sitemap_files or not site.sitemap_lastmods:
        return
    now = datetime.now(timezone.utc)
    parsed_mods: dict[str, datetime] = {}
    for url, raw in site.sitemap_lastmods.items():
        dt = _parse_lastmod(raw)
        if dt is not None and dt <= now + timedelta(days=1):
            parsed_mods[url] = dt
    if not parsed_mods:
        return
    lagging: list[dict[str, Any]] = []
    for url, sm_dt in parsed_mods.items():
        ctx = site.pages.get(url)
        row = getattr(ctx, "url_row", None) if ctx is not None else None
        header_dt = _header_last_modified(row)
        if header_dt and header_dt > sm_dt + timedelta(days=1):
            lagging.append({
                "url": url, "sitemap_lastmod": sm_dt.isoformat(),
                "page_last_modified": header_dt.isoformat(),
            })
    newest = max(parsed_mods.values())
    stale_site = newest < now - timedelta(days=STALE_DAYS)
    if lagging or stale_site:
        yield make_finding(
            "K10", "Low", "FLAG", site.base_url,
            {
                "lagging_urls": lagging[:20],
                "lagging_count": len(lagging),
                "newest_lastmod": newest.isoformat(),
                "stale_days_threshold": STALE_DAYS,
            },
            "The sitemap's lastmod values are not keeping up with page changes.",
            "Generate the sitemap automatically on publish so lastmod always reflects the current content.",
        )
