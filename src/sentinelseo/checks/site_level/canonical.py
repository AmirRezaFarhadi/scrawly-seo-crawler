"""Canonicalization site-level checks.

A12 non-indexable page receiving internal links, C02 non-self-referential
canonical that is clearly unintended (the target is missing, non-200,
non-indexable, or canonicalizes somewhere else).
"""
from __future__ import annotations

from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

from sentinelseo.audit.context import SiteContext
from sentinelseo.checks._common import is_root_url, make_finding
from sentinelseo.checks.registry import CheckSpec, Finding
from sentinelseo.checks.site_level.registry import register_site_level


def _resolved(base: str, raw: str) -> str:
    return urljoin(base, (raw or "").strip()).split("#", 1)[0]


def _same_url(a: str, b: str) -> bool:
    pa, pb = urlparse(a), urlparse(b)
    return (pa.netloc.lower(), pa.path.rstrip("/"), pa.query) == (
        pb.netloc.lower(), pb.path.rstrip("/"), pb.query
    )


@register_site_level(CheckSpec(
    check_id="A12", domain="Crawlability & Indexability",
    title="Non-indexable page receiving internal links",
    description="Flags noindex or otherwise non-indexable pages that other crawled pages link to internally.",
    why_it_matters="Internal links pointing at non-indexable pages leak link equity and waste crawl budget.",
    default_severity="Low", fix_tier="REVIEW", data_source="C",
))
def check_A12(site: SiteContext) -> Iterable[Finding]:
    inlink_sources: dict[str, list[str]] = {}
    for url, ctx in site.pages.items():
        row = getattr(ctx, "url_row", None)
        if row is None:
            continue
        for target in getattr(row, "internal_links", None) or []:
            key = target.split("#", 1)[0]
            inlink_sources.setdefault(key, []).append(url)
    for url, ctx in site.pages.items():
        row = getattr(ctx, "url_row", None)
        if row is None or getattr(row, "status", None) != 200:
            continue
        if bool(getattr(row, "indexable", True)):
            continue
        sources = [s for s in inlink_sources.get(url, []) if s != url]
        inlinks = int(getattr(row, "inlink_count", 0) or 0)
        if not sources and inlinks == 0:
            continue
        yield make_finding(
            "A12", "Low", "REVIEW", url,
            {"inlinks": inlinks or len(sources), "linked_from": sources[:10],
             "reason": getattr(row, "indexability_reason", None)},
            "Internal links point at a non-indexable page, wasting equity and crawl budget.",
            "Remove the internal links, make the page indexable, or add rel=nofollow if it must stay linked.",
        )


@register_site_level(CheckSpec(
    check_id="C02", domain="Canonicalization",
    title="Non-self-referential canonical (unintended)",
    description="Flags pages whose canonical points at another URL on the same host that is missing from the crawl, non-200, non-indexable, or canonicalizes elsewhere.",
    why_it_matters="A canonical pointing at a broken, noindex or chained target drops the page from the index without consolidating anything.",
    default_severity="High", fix_tier="REVIEW", data_source="C",
))
def check_C02(site: SiteContext) -> Iterable[Finding]:
    for url, ctx in site.pages.items():
        row = getattr(ctx, "url_row", None)
        if row is None or getattr(row, "status", None) != 200:
            continue
        canonical = getattr(row, "canonical", None)
        if not canonical:
            continue
        target = _resolved(url, str(canonical))
        if _same_url(target, url):
            continue
        if urlparse(target).netloc.lower() != urlparse(url).netloc.lower():
            continue  # cross-domain canonicals are a separate, intentional decision
        problem: str | None = None
        target_url = target
        target_ctx = None
        for key, candidate in site.pages.items():
            if _same_url(key, target):
                target_ctx, target_url = candidate, key
                break
        if target_ctx is None:
            problem = "target_not_crawled"
        else:
            trow = getattr(target_ctx, "url_row", None)
            tstatus = getattr(trow, "status", None) if trow is not None else None
            tcanon_raw = getattr(trow, "canonical", None) if trow is not None else None
            if tstatus != 200:
                problem = f"target_status_{tstatus}"
            elif not bool(getattr(trow, "indexable", True)):
                problem = "target_non_indexable"
            elif tcanon_raw and not _same_url(_resolved(target_url, str(tcanon_raw)), target_url):
                problem = "target_canonicalizes_elsewhere"
        if problem:
            evidence: dict[str, Any] = {
                "canonical": canonical, "resolved": target, "problem": problem,
            }
            if problem == "target_not_crawled" and is_root_url(target):
                evidence["note"] = "canonical points at the homepage"
            yield make_finding(
                "C02", "High", "REVIEW", url, evidence,
                "The canonical target is missing, non-200, non-indexable or canonicalizes elsewhere.",
                "Point the canonical at the page itself, or at a live, indexable, self-canonical URL.",
            )
