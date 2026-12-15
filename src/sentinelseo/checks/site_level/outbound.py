"""Domain G (site level): G02 outbound links that redirect.

Redirect detection comes from the crawler's outbound-link probe, which records
every external link whose response history contained a redirect.
"""
from __future__ import annotations

from typing import Iterable

from sentinelseo.audit.context import SiteContext
from sentinelseo.checks._common import anchors, make_finding
from sentinelseo.checks.registry import CheckSpec, Finding
from sentinelseo.checks.site_level.registry import register_site_level


@register_site_level(CheckSpec(
    check_id="G02", domain="External / outbound links",
    title="Outbound links to redirecting URLs",
    description="Flags external links that redirect to another URL, using the crawler's outbound-link probe.",
    why_it_matters="Linking to a redirect adds an extra round trip for visitors and can point to a destination that changed meaning.",
    default_severity="Low", fix_tier="REVIEW", data_source="C",
))
def check_G02(site: SiteContext) -> Iterable[Finding]:
    redirects = site.external_redirects or {}
    if not redirects and not site.external_status:
        return
    for url, ctx in site.pages.items():
        hits: list[dict[str, str]] = []
        seen: set[str] = set()
        for link in anchors(ctx):
            if not link["external"] or link["url"] in seen:
                continue
            destination = redirects.get(link["url"])
            if destination is None:
                status = site.external_status.get(link["url"])
                if status is not None and 300 <= status < 400:
                    destination = ""
            if destination is None:
                continue
            seen.add(link["url"])
            hits.append({"url": link["url"], "redirects_to": destination, "anchor": link["text"]})
        if hits:
            yield make_finding(
                "G02", "Low", "REVIEW", url,
                {"redirecting_outbound": hits[:25], "count": len(hits)},
                "Outbound links that redirect add a hop and may point to stale destinations.",
                "Update the link to the final destination URL.",
            )
