"""E-commerce checks X01-X10 (WS8): schema, stock, variants, facets, feeds."""
from __future__ import annotations

import json
import re
from typing import Any, Optional
from urllib.parse import urlparse

from sentinelseo.checks.registry import CheckSpec, CrawlContext, Finding, register


def _finding(check_id: str, severity: str, tier: str, ctx: CrawlContext,
             evidence: dict[str, Any], why: str, fix: str) -> Finding:
    return Finding(
        check_id=check_id, severity=severity, tier=tier,
        affected_urls=[ctx.url], wp_object_map={}, evidence=evidence,
        why_it_matters=why, recommended_fix=fix,
    )


def _schema_nodes(ctx: CrawlContext) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    for item in (getattr(ctx, "structured_data", None) or []):
        if isinstance(item, dict):
            nodes.append(item)
    if not nodes:
        for match in re.findall(
            r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',
            ctx.raw_html or "", re.I | re.S,
        ):
            try:
                data = json.loads(match)
            except ValueError:
                continue
            for item in (data.get("@graph", []) if isinstance(data, dict) and "@graph" in data else [data]):
                if isinstance(item, dict):
                    nodes.append(item)
    return nodes


def _of_type(nodes: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    out = []
    for node in nodes:
        types = node.get("@type")
        if isinstance(types, str):
            types = [types]
        if kind in (types or []):
            out.append(node)
    return out


def _visible_text(ctx: CrawlContext) -> str:
    # Script/style bodies are markup, not what a shopper sees on the page.
    without_scripts = re.sub(
        r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", ctx.raw_html or ""
    )
    return re.sub(r"<[^>]+>", " ", without_scripts).lower()


_PRODUCT_REQUIRED = ("name", "image", "offers", "sku")


@register(CheckSpec(
    check_id="X01", domain="E-commerce", title="Product schema is incomplete",
    description="Product JSON-LD misses name, image, price, currency, availability or identifier.",
    why_it_matters="Rich results and merchant feeds need complete product data.",
    default_severity="High", fix_tier="AUTO", data_source="C", fix_template=None,
))
def check_X01(ctx: CrawlContext) -> Optional[Finding]:
    products = _of_type(_schema_nodes(ctx), "Product")
    for product in products:
        missing = [k for k in _PRODUCT_REQUIRED if not product.get(k)]
        offers = product.get("offers")
        offer = offers[0] if isinstance(offers, list) and offers else (offers if isinstance(offers, dict) else {})
        for key in ("price", "priceCurrency", "availability"):
            if not offer.get(key):
                missing.append("offers." + key)
        if missing:
            return _finding("X01", "High", "AUTO", ctx, {"missing": sorted(set(missing))},
                            "Incomplete Product markup loses rich results.",
                            "Add the missing Product/Offer properties from the visible page data.")
    return None


@register(CheckSpec(
    check_id="X02", domain="E-commerce", title="Schema price or availability differs from the page",
    description="Product Offer price/availability does not match the visible value.",
    why_it_matters="Wrong price markup is a policy violation and erodes trust.",
    default_severity="Critical", fix_tier="FLAG", data_source="C", fix_template=None,
))
def check_X02(ctx: CrawlContext) -> Optional[Finding]:
    products = _of_type(_schema_nodes(ctx), "Product")
    text = _visible_text(ctx)
    for product in products:
        offers = product.get("offers")
        offer = offers[0] if isinstance(offers, list) and offers else (offers if isinstance(offers, dict) else {})
        price = str(offer.get("price") or "")
        availability = str(offer.get("availability") or "").lower()
        mismatches = []
        if price and price not in text and price.replace(".", ",") not in text:
            mismatches.append("price")
        if availability and any(
            marker in text for marker in ("out of stock", "ناموجود")
        ) and "outofstock" not in availability:
            mismatches.append("availability")
        if mismatches:
            return _finding("X02", "Critical", "FLAG", ctx,
                            {"mismatches": mismatches, "schema_price": price},
                            "Schema and visible commercial facts must agree.",
                            "Correct the template that emits Offer.price/availability; verify before publishing.")
    return None


@register(CheckSpec(
    check_id="X03", domain="E-commerce", title="Inconsistent out-of-stock handling",
    description="Out-of-stock products remain indexable or keep a live canonical instead of being consolidated.",
    why_it_matters="Thin, unavailable pages waste crawl budget and mislead shoppers.",
    default_severity="Medium", fix_tier="REVIEW", data_source="C", fix_template=None,
))
def check_X03(ctx: CrawlContext) -> Optional[Finding]:
    text = _visible_text(ctx)
    if not any(m in text for m in ("out of stock", "ناموجود")):
        return None
    row = ctx.url_row
    robots = str(getattr(row, "meta_robots", "") or "").lower()
    canonical = getattr(row, "canonical", None)
    issues = []
    if "noindex" not in robots:
        issues.append("noindex")
        if canonical and canonical == ctx.url:
            issues.append("self-canonical")
    if issues:
        return _finding("X03", "Medium", "REVIEW", ctx, {"keep_or_redirect": issues},
                        "Out-of-stock pages should be consolidated consistently.",
                        "Choose and apply one policy: keep with noindex, or redirect to the parent category.")
    return None


@register(CheckSpec(
    check_id="X04", domain="E-commerce", title="Variation URL canonical is inconsistent",
    description="Product variant query parameters canonicalise to themselves instead of the parent product.",
    why_it_matters="Variants multiply duplicate product URLs.",
    default_severity="Medium", fix_tier="AUTO", data_source="C", fix_template=None,
))
def check_X04(ctx: CrawlContext) -> Optional[Finding]:
    query = urlparse(ctx.url).query
    if not re.search(r"(variant|attribute|color|size)=", query, re.I):
        return None
    canonical = getattr(ctx.url_row, "canonical", None) if ctx.url_row else None
    if canonical and urlparse(canonical).query:
        return _finding("X04", "Medium", "AUTO", ctx, {"canonical": canonical},
                        "Variant URLs split ranking signals.",
                        "Point every variant canonical at the clean parent product URL.")
    return None


@register(CheckSpec(
    check_id="X05", domain="E-commerce", title="Faceted navigation parameter explosion",
    description="Many faceted parameters on one URL create near-infinite crawlable combinations.",
    why_it_matters="Crawl budget is consumed by filter permutations.",
    default_severity="High", fix_tier="REVIEW", data_source="C", fix_template=None,
))
def check_X05(ctx: CrawlContext) -> Optional[Finding]:
    params = re.findall(r"(?:^|&)([^=&]+)=", urlparse(ctx.url).query)
    facets = [p for p in params if re.match(r"(filter|attr|pa_|woocommerce|min_|max_|sort|rating)", p, re.I)]
    if len(facets) >= 2:
        return _finding("X05", "High", "REVIEW", ctx, {"facets": facets},
                        "Combinable filters generate duplicate category pages.",
                        "Exclude facet parameters from crawling or noindex them and keep canonical to the base category.")
    return None


@register(CheckSpec(
    check_id="X06", domain="E-commerce", title="Category pagination canonical is wrong",
    description="Paginated category pages canonicalise to page 1 or to themselves.",
    why_it_matters="Google needs each paginated page to be its own canonical.",
    default_severity="Medium", fix_tier="REVIEW", data_source="C", fix_template=None,
))
def check_X06(ctx: CrawlContext) -> Optional[Finding]:
    if not re.search(r"[?&](paged|page)=\d+", ctx.url):
        return None
    canonical = getattr(ctx.url_row, "canonical", None) if ctx.url_row else None
    if canonical and (not re.search(r"[?&](paged|page)=\d+", canonical) or canonical == ctx.url):
        return _finding("X06", "Medium", "REVIEW", ctx, {"canonical": canonical},
                        "Pagination canonicals can hide deeper products.",
                        "Use a self-referential canonical on each paginated category page.")
    return None


@register(CheckSpec(
    check_id="X07", domain="E-commerce", title="Breadcrumb markup disagrees with the page",
    description="BreadcrumbList JSON-LD is missing or does not match visible breadcrumbs.",
    why_it_matters="Inconsistent breadcrumbs confuse users and rich results.",
    default_severity="Low", fix_tier="REVIEW", data_source="C", fix_template=None,
))
def check_X07(ctx: CrawlContext) -> Optional[Finding]:
    crumbs = _of_type(_schema_nodes(ctx), "BreadcrumbList")
    if not crumbs:
        return None
    text = _visible_text(ctx)
    items = crumbs[0].get("itemListElement") or []
    names = []
    for item in items if isinstance(items, list) else []:
        obj = item.get("item") or item.get("name") if isinstance(item, dict) else None
        if isinstance(obj, dict):
            obj = obj.get("name")
        if obj:
            names.append(str(obj).lower())
    missing = [n for n in names if n and n not in text]
    if missing:
        return _finding("X07", "Low", "REVIEW", ctx, {"markup_only": missing[:10]},
                        "Markup-only breadcrumbs are misleading.",
                        "Render the same breadcrumb trail visibly and keep JSON-LD in sync.")
    return None


@register(CheckSpec(
    check_id="X08", domain="E-commerce", title="Review markup without visible reviews",
    description="AggregateRating or Review markup exists but no review text/rating is visible.",
    why_it_matters="Fake or hidden review markup violates search guidelines.",
    default_severity="High", fix_tier="FLAG", data_source="C", fix_template=None,
))
def check_X08(ctx: CrawlContext) -> Optional[Finding]:
    nodes = _schema_nodes(ctx)
    ratings = _of_type(nodes, "AggregateRating") + _of_type(nodes, "Review")
    if not ratings:
        return None
    text = _visible_text(ctx)
    if not re.search(r"\b(review|rating|امتیاز|بررسی)\b", text):
        return _finding("X08", "High", "FLAG", ctx,
                        {"types": [n.get("@type") for n in ratings[:5]]},
                        "Review markup must reflect visible reviews.",
                        "Remove the markup or show genuine reviews and ratings on the page.")
    return None


@register(CheckSpec(
    check_id="X09", domain="E-commerce", title="Product feed entry is incomplete",
    description="A product feed URL is missing required merchant fields.",
    why_it_matters="Invalid feed items are rejected by shopping channels.",
    default_severity="Medium", fix_tier="REVIEW", data_source="C", fix_template=None,
))
def check_X09(ctx: CrawlContext) -> Optional[Finding]:
    if not re.search(r"(feed|products?)\.xml$", urlparse(ctx.url).path, re.I):
        return None
    text = ctx.raw_html or ""
    required = ("<title>", "<link>", "<price>", "<image_link>", "<availability>")
    missing = [tag for tag in required if tag not in text.lower()]
    if missing:
        return _finding("X09", "Medium", "REVIEW", ctx, {"missing": missing},
                        "Shopping feeds reject incomplete items.",
                        "Add the missing required feed fields with currency and availability.")
    return None


@register(CheckSpec(
    check_id="X10", domain="E-commerce", title="WooCommerce safe-fix tier available",
    description="WooCommerce markers found; only connector-safe fields can be auto-fixed.",
    why_it_matters="Tells editors which product fields a guarded fix may change.",
    default_severity="Info", fix_tier="FLAG", data_source="C", fix_template=None,
))
def check_X10(ctx: CrawlContext) -> Optional[Finding]:
    html = (ctx.raw_html or "").lower()
    if not any(marker in html for marker in ("woocommerce", "wp-block-woocommerce", "wc-ajax")):
        return None
    return _finding("X10", "Info", "FLAG", ctx,
                    {"safe_fields": ["title", "meta description", "canonical"]},
                    "WooCommerce product pages need guarded edits.",
                    "Use the Scrawly Connector's safe fields only; never edit price or stock automatically.")
