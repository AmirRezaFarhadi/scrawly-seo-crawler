"""Domain H (site level): H11 missing image sitemap entries.

Compares the images found on sitemap-listed pages with the <image:image>
entries in the sitemap. Only runs when the site has a sitemap and pages with
images.
"""
from __future__ import annotations

from typing import Iterable

from sentinelseo.audit.context import SiteContext
from sentinelseo.checks._common import img_nodes, make_finding
from sentinelseo.checks.registry import CheckSpec, Finding
from sentinelseo.checks.site_level.registry import register_site_level


@register_site_level(CheckSpec(
    check_id="H11", domain="Images & media",
    title="Missing image sitemap entries",
    description="Flags sitemap-listed pages that contain images but have no <image:image> entries in the XML sitemap.",
    why_it_matters="Image sitemap entries help search engines discover images that are loaded by JavaScript or not linked directly.",
    default_severity="Low", fix_tier="REVIEW", data_source="C",
))
def check_H11(site: SiteContext) -> Iterable[Finding]:
    if not site.sitemap_files:
        return
    for url, ctx in site.pages.items():
        row = getattr(ctx, "url_row", None)
        if row is None or not getattr(row, "in_sitemap", False):
            continue
        image_count = len(img_nodes(ctx))
        if image_count == 0:
            continue
        if url in site.sitemap_image_pages:
            continue
        yield make_finding(
            "H11", "Low", "REVIEW", url,
            {"images_on_page": image_count, "has_image_sitemap_entry": False},
            "Images on this page are not listed in the image sitemap.",
            "Add <image:image><image:loc>...</image:loc></image:image> entries for the page's images in the sitemap.",
        )
