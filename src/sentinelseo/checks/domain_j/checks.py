"""Domain J: structured data / schema (per-page checks).

J01 missing required property, J02 missing recommended property, J03 invalid
JSON-LD syntax, J04 legacy Microdata/RDFa where JSON-LD is expected, J05
schema type mismatch with page content, J06 duplicate/conflicting @id, J07
missing Organization/LocalBusiness/WebSite, J08 missing Breadcrumb, J09
missing Article/author/date, J10 missing FAQ/HowTo/Product/Review where
applicable, J11 NAP mismatch, J12 fabricated or self-serving ratings, J13
schema differs between response and render. J14 (incomplete schema) and J15
(Microdata/RDFa without JSON-LD) keep their original implementations.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from sentinelseo.checks._common import (
    flatten_jsonld,
    is_root_url,
    jsonld_nodes,
    make_finding,
    norm_text,
    page_dom,
    row_get,
    types_of,
    visible_text,
)
from sentinelseo.checks.registry import CheckSpec, CrawlContext, Finding, register

# Recommended properties for common schema.org types (Google rich-result
# requirements, simplified). Missing ones weaken rich-result eligibility.
_SCHEMA_RECOMMENDED: Dict[str, List[str]] = {
    "Article": ["headline", "image", "datePublished", "author"],
    "BlogPosting": ["headline", "image", "datePublished", "author"],
    "NewsArticle": ["headline", "image", "datePublished", "author"],
    "Product": ["name", "image", "offers"],
    "Offer": ["price", "priceCurrency"],
    "LocalBusiness": ["name", "address", "telephone"],
    "Organization": ["name", "url", "logo"],
    "FAQPage": ["mainEntity"],
    "Recipe": ["name", "image", "recipeIngredient"],
    "Event": ["name", "startDate", "location"],
    "BreadcrumbList": ["itemListElement"],
}

# Required and recommended properties per schema.org type, from Google's
# structured-data documentation. AggregateRating requires ratingValue and one
# of reviewCount / ratingCount.
_REQUIRED: Dict[str, List[str]] = {
    "Article": ["headline", "author", "datePublished", "image"],
    "NewsArticle": ["headline", "author", "datePublished", "image"],
    "BlogPosting": ["headline", "author", "datePublished", "image"],
    "TechArticle": ["headline", "author", "datePublished"],
    "Product": ["name", "image", "offers"],
    "Organization": ["name", "url"],
    "LocalBusiness": ["name", "address", "telephone"],
    "WebSite": ["name", "url"],
    "WebPage": ["name", "url"],
    "BreadcrumbList": ["itemListElement"],
    "FAQPage": ["mainEntity"],
    "HowTo": ["name", "step"],
    "Review": ["itemReviewed", "reviewRating", "author"],
    "Event": ["name", "startDate", "location"],
    "Recipe": ["name", "image", "recipeInstructions"],
    "VideoObject": ["name", "description", "thumbnailUrl", "uploadDate"],
    "Person": ["name"],
    "Offer": ["price", "priceCurrency"],
    "ItemList": ["itemListElement"],
    "Course": ["name", "description"],
    "JobPosting": ["title", "description", "datePosted", "hiringOrganization"],
}

_RECOMMENDED: Dict[str, List[str]] = {
    "Article": ["dateModified", "publisher", "mainEntityOfPage"],
    "NewsArticle": ["dateModified", "publisher", "mainEntityOfPage"],
    "BlogPosting": ["dateModified", "publisher", "mainEntityOfPage"],
    "Product": ["description", "sku", "brand", "review", "aggregateRating"],
    "Organization": ["logo", "sameAs", "contactPoint"],
    "LocalBusiness": ["openingHours", "geo", "url", "priceRange"],
    "WebSite": ["potentialAction"],
    "WebPage": ["description"],
    "BreadcrumbList": ["numberOfItems"],
    "HowTo": ["image", "totalTime"],
    "Review": ["datePublished", "reviewBody"],
    "Event": ["endDate", "offers", "performer"],
    "Recipe": ["recipeIngredient", "author", "datePublished"],
    "VideoObject": ["duration", "contentUrl"],
    "Person": ["url", "sameAs"],
    "Offer": ["availability", "url"],
    "FAQPage": ["url"],
}

_ARTICLE_TYPES = {"Article", "NewsArticle", "BlogPosting", "TechArticle", "Report",
                  "ScholarlyArticle", "LiveBlogPosting"}
_ORG_TYPES = {"Organization", "LocalBusiness", "Corporation", "Store", "Restaurant",
              "OnlineStore", "OnlineBusiness", "NewsMediaOrganization",
              "EducationalOrganization", "GovernmentOrganization", "NGO",
              "MedicalOrganization", "SportsOrganization", "WebSite"}
_LOCAL_TYPES = {"LocalBusiness", "Store", "Restaurant", "OnlineStore", "OnlineBusiness",
                "MedicalBusiness", "FoodEstablishment", "AutoRepair", "RealEstateAgent"}
_FAQ_TYPES = {"FAQPage", "QAPage"}
_PRODUCT_TYPES = {"Product", "ProductGroup", "IndividualProduct", "ProductModel"}
_REVIEW_TYPES = {"Review", "AggregateRating", "UserReview"}
_ARTICLE_PATH_RE = re.compile(r"/(blog|news|article|articles|post|posts|magazine|guides?)/", re.I)
_PRICE_RE = re.compile(
    r"(\$\s?\d|\d[\d,.]*\s?(تومان|ریال|دلار|یورو|ت\b)|€\s?\d|£\s?\d|\b(irr|usd|eur|gbp)\b\s?\d|\d[\d,.]*\s?(usd|eur|gbp|irr)\b)",
    re.I,
)
_FAQ_HEADING_RE = re.compile(r"(\?|؟|faq|frequently asked|سوالات متداول|پرسش(‌| )?های متداول|سوال(ات)?)", re.I)
_HOWTO_HEADING_RE = re.compile(r"(how to|how do|steps to|guide to|چگونه|نحوه|راهنمای|مراحل)", re.I)
_QUESTION_RE = re.compile(r"(\?|؟)\s*$")
_REVIEW_WORD_RE = re.compile(r"(review|rating|امتیاز|نظرات|دیدگاه|بررسی)", re.I)
_RATING_RE = re.compile(r"(\d([.,]\d)?\s*(/\s*5|از\s*5|out of 5|★|stars?))", re.I)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _flatten_blocks(blocks: Optional[List[Any]]) -> List[Dict[str, Any]]:
    """Flatten JSON-LD, unwrapping `@graph` (WordPress/Yoast wrap everything in it)."""
    out: List[Dict[str, Any]] = []
    for b in blocks or []:
        if not isinstance(b, dict):
            continue
        graph = b.get("@graph")
        if isinstance(graph, list):
            out.extend(x for x in graph if isinstance(x, dict))
        else:
            out.append(b)
    return out


def schema_recommended_gaps(
    blocks: Optional[List[Any]],
) -> List[Tuple[str, List[str]]]:
    """For each JSON-LD block of a known type, list missing recommended props."""
    gaps: List[Tuple[str, List[str]]] = []
    for b in _flatten_blocks(blocks):
        raw = b.get("@type")
        types = raw if isinstance(raw, list) else [raw]
        for ty in types:
            props = _SCHEMA_RECOMMENDED.get(str(ty))
            if not props:
                continue
            missing = [
                p for p in props if b.get(p) in (None, "", [], {})
            ]
            if missing:
                gaps.append((str(ty), missing))
    return gaps


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict)):
        return len(value) > 0
    return True


def _page_nodes(ctx: CrawlContext) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    """Typed JSON-LD nodes and parse errors, from the DOM first then the context."""
    dom_nodes, errors = jsonld_nodes(ctx)
    nodes = flatten_jsonld(dom_nodes)
    if not nodes and not errors:
        extra = [b for b in (getattr(ctx, "structured_data", None) or []) if isinstance(b, dict)]
        nodes = flatten_jsonld(extra)
    if not nodes and not errors:
        row_nodes = row_get(ctx, "jsonld", None)
        if isinstance(row_nodes, list):
            nodes = flatten_jsonld([b for b in row_nodes if isinstance(b, dict)])
    return nodes, errors


def _types(nodes: List[Dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for n in nodes:
        out.update(types_of(n))
    return out


def _all_objects(value: Any) -> List[Dict[str, Any]]:
    """Every dict nested anywhere inside a JSON-LD value."""
    found: List[Dict[str, Any]] = []
    stack = [value]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            found.append(cur)
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return found


def _nested_types(nodes: List[Dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for n in nodes:
        for obj in _all_objects(n):
            out.update(types_of(obj))
    return out


# ---------------------------------------------------------------------------
# J01 - J13
# ---------------------------------------------------------------------------

@register(
    CheckSpec(
        check_id="J01",
        domain="Structured data / schema",
        title="Missing required property (per type)",
        description="Checks each JSON-LD node of a known type for properties Google requires for rich results.",
        why_it_matters="A schema node missing a required property is ineligible for rich results and is reported as an error in Search Console.",
        default_severity="High",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J01(ctx: CrawlContext) -> Optional[Finding]:
    nodes, _errors = _page_nodes(ctx)
    missing: List[Dict[str, Any]] = []
    for node in nodes:
        for ty in types_of(node):
            if ty == "AggregateRating":
                gaps = [p for p in ("ratingValue",) if not _present(node.get(p))]
                if not (_present(node.get("reviewCount")) or _present(node.get("ratingCount"))):
                    gaps.append("reviewCount|ratingCount")
                if gaps:
                    missing.append({"type": ty, "missing": gaps})
                continue
            required = _REQUIRED.get(ty)
            if not required:
                continue
            gaps = [p for p in required if not _present(node.get(p))]
            if gaps:
                missing.append({"type": ty, "missing": gaps})
    if not missing:
        return None
    return make_finding(
        "J01", "High", "REVIEW", ctx.url,
        {"missing_required": missing[:15]},
        "Schema nodes missing required properties cannot produce rich results.",
        "Add the missing required properties listed in the evidence.",
    )


@register(
    CheckSpec(
        check_id="J02",
        domain="Structured data / schema",
        title="Missing recommended property",
        description="Flags known JSON-LD types that omit properties Google recommends beyond the required set.",
        why_it_matters="Recommended properties unlock richer result features and give search engines and AI systems more entity context.",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J02(ctx: CrawlContext) -> Optional[Finding]:
    nodes, _errors = _page_nodes(ctx)
    gaps: List[Dict[str, Any]] = []
    for node in nodes:
        for ty in types_of(node):
            rec = _RECOMMENDED.get(ty)
            if not rec:
                continue
            missing = [p for p in rec if not _present(node.get(p))]
            if missing:
                gaps.append({"type": ty, "missing": missing})
    if not gaps:
        return None
    return make_finding(
        "J02", "Medium", "REVIEW", ctx.url,
        {"missing_recommended": gaps[:15]},
        "Recommended schema properties are missing, limiting rich-result features.",
        "Add the recommended properties where they truthfully apply to the page.",
    )


@register(
    CheckSpec(
        check_id="J03",
        domain="Structured data / schema",
        title="Invalid JSON-LD syntax",
        description="Flags JSON-LD script blocks that fail to parse as JSON, are not objects or arrays, or have no @type.",
        why_it_matters="A JSON-LD block with a syntax error is ignored completely, so none of the page's structured data is read.",
        default_severity="High",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J03(ctx: CrawlContext) -> Optional[Finding]:
    _nodes, errors = jsonld_nodes(ctx)
    issues = list(errors)
    if not issues:
        nodes, _ = _page_nodes(ctx)
        for node in nodes:
            if not types_of(node) and "@graph" not in node:
                issues.append({"error": "JSON-LD node has no @type", "snippet": json.dumps(node, ensure_ascii=False)[:160]})
    if not issues:
        return None
    return make_finding(
        "J03", "High", "REVIEW", ctx.url,
        {"jsonld_errors": issues[:10], "count": len(issues)},
        "Invalid JSON-LD is ignored completely by search engines.",
        "Validate the JSON-LD (no trailing commas, proper quoting) and give every node a @type.",
    )


@register(
    CheckSpec(
        check_id="J04",
        domain="Structured data / schema",
        title="Legacy Microdata/RDFa where JSON-LD expected",
        description="Flags pages that rely on Microdata or RDFa markup for structured data when JSON-LD is expected.",
        why_it_matters="Google recommends JSON-LD; inline Microdata and RDFa are harder to maintain and more prone to parse errors.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J04(ctx: CrawlContext) -> Optional[Finding]:
    micro = list(row_get(ctx, "microdata_types", None) or [])
    rdfa = list(row_get(ctx, "rdfa_types", None) or [])
    dom = page_dom(ctx)
    if not micro and not rdfa:
        for node in dom.css("[itemscope]"):
            itemtype = (node.attributes.get("itemtype") or "").strip()
            if itemtype:
                micro.append(itemtype.split("/")[-1] or itemtype)
            if len(micro) >= 10:
                break
        for node in dom.css("[typeof]"):
            val = (node.attributes.get("typeof") or "").strip()
            if val:
                rdfa.append(val.split(":")[-1] or val)
            if len(rdfa) >= 10:
                break
    if not micro and not rdfa:
        return None
    nodes, _errors = _page_nodes(ctx)
    if nodes:
        return None
    return make_finding(
        "J04", "Low", "REVIEW", ctx.url,
        {"microdata": micro[:10], "rdfa": rdfa[:10]},
        "Structured data is expressed as Microdata/RDFa instead of JSON-LD.",
        "Move the structured data into a JSON-LD script block.",
    )


@register(
    CheckSpec(
        check_id="J05",
        domain="Structured data / schema",
        title="Schema type mismatch with page content",
        description="Flags schema types that the visible page content does not support (for example Product markup without a price, FAQPage without questions, or Event markup without a date).",
        why_it_matters="Markup that does not match visible content violates Google's structured-data policies and can trigger a manual action.",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J05(ctx: CrawlContext) -> Optional[Finding]:
    nodes, _errors = _page_nodes(ctx)
    if not nodes:
        return None
    text = visible_text(ctx)
    low = norm_text(text)
    words = len(re.findall(r"[\w\u0600-\u06FF]+", text))
    mismatches: List[Dict[str, str]] = []
    for node in nodes:
        for ty in types_of(node):
            reason = ""
            if ty in _PRODUCT_TYPES:
                has_offer = _present(node.get("offers")) or any(
                    "Offer" in types_of(o) for o in _all_objects(node.get("offers"))
                )
                if not has_offer and not _PRICE_RE.search(text):
                    reason = "product_without_price"
            elif ty in _FAQ_TYPES:
                entities = node.get("mainEntity")
                questions = [o for o in _all_objects(entities) if "Question" in types_of(o)]
                if not questions and not _FAQ_HEADING_RE.search(text):
                    reason = "faq_without_questions"
            elif ty == "Recipe":
                if not re.search(r"(ingredient|recipe|دستور|مواد لازم|پخت)", low):
                    reason = "recipe_without_recipe_content"
            elif ty == "Event":
                if not re.search(r"(20\d{2}|january|february|march|april|may|june|july|august|september|october|november|december|ژانویه|فوریه|مارس|آوریل|مه|ژوئن|ژوئیه|اوت|سپتامبر|اکتبر|نوامبر|دسامبر|فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند)", low):
                    reason = "event_without_date"
            elif ty == "VideoObject":
                has_video = bool(page_dom(ctx).css("video, iframe")) or "video" in low or "ویدیو" in low
                if not has_video:
                    reason = "video_schema_without_video"
            elif ty in _ARTICLE_TYPES:
                if words < 80 and not page_dom(ctx).css("article"):
                    reason = "article_schema_on_thin_page"
            elif ty in _LOCAL_TYPES:
                if not _present(node.get("address")) and not _present(node.get("telephone")):
                    reason = "local_business_without_address_or_phone"
            if reason:
                mismatches.append({"type": ty, "reason": reason})
    if not mismatches:
        return None
    return make_finding(
        "J05", "Medium", "REVIEW", ctx.url,
        {"mismatches": mismatches[:10]},
        "The markup declares a type the visible page does not support.",
        "Remove the markup or add the matching content; structured data must describe what users see on the page.",
    )


@register(
    CheckSpec(
        check_id="J06",
        domain="Structured data / schema",
        title="Duplicate/conflicting `@id` references",
        description="Flags JSON-LD nodes that reuse the same @id with different types or conflicting content.",
        why_it_matters="Conflicting @id definitions make the entity graph ambiguous, so search engines may merge or drop nodes unpredictably.",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J06(ctx: CrawlContext) -> Optional[Finding]:
    nodes, _errors = _page_nodes(ctx)
    seen: Dict[str, List[Dict[str, Any]]] = {}
    for node in nodes:
        node_id = node.get("@id")
        if isinstance(node_id, str) and node_id.strip():
            seen.setdefault(node_id.strip(), []).append(node)
    conflicts: List[Dict[str, Any]] = []
    for node_id, group in seen.items():
        if len(group) < 2:
            continue
        types = {tuple(sorted(types_of(g))) for g in group}
        bodies = {json.dumps({k: v for k, v in g.items() if k != "@id"}, sort_keys=True, ensure_ascii=False) for g in group}
        if len(types) > 1 or len(bodies) > 1:
            conflicts.append({
                "@id": node_id, "count": len(group),
                "types": [list(t) for t in types],
                "reason": "conflicting_type" if len(types) > 1 else "conflicting_content",
            })
    if not conflicts:
        return None
    return make_finding(
        "J06", "Medium", "REVIEW", ctx.url,
        {"conflicts": conflicts[:10]},
        "The same @id is defined more than once with different data.",
        "Give each entity a single definition, or reference it elsewhere with @id only.",
    )


@register(
    CheckSpec(
        check_id="J07",
        domain="Structured data / schema",
        title="Missing Organization / LocalBusiness / Website schema",
        description="Flags homepages that do not declare Organization, LocalBusiness or WebSite structured data.",
        why_it_matters="Organization and WebSite markup establish the site's entity and name for search engines and AI answer engines.",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J07(ctx: CrawlContext) -> Optional[Finding]:
    if not is_root_url(ctx.url):
        return None
    row = getattr(ctx, "url_row", None)
    if row is not None and getattr(row, "status", None) not in (None, 200):
        return None
    nodes, _errors = _page_nodes(ctx)
    present = _nested_types(nodes)
    if present & _ORG_TYPES:
        return None
    return make_finding(
        "J07", "Medium", "REVIEW", ctx.url,
        {"declared_types": sorted(present)[:15]},
        "The homepage does not declare Organization, LocalBusiness or WebSite schema.",
        "Add JSON-LD for Organization (or LocalBusiness) and WebSite on the homepage.",
    )


@register(
    CheckSpec(
        check_id="J08",
        domain="Structured data / schema",
        title="Missing Breadcrumb schema",
        description="Flags non-homepage HTML pages that do not include BreadcrumbList structured data.",
        why_it_matters="Breadcrumb markup shows the page's position in the site hierarchy in search results and helps users and crawlers understand structure.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J08(ctx: CrawlContext) -> Optional[Finding]:
    if is_root_url(ctx.url):
        return None
    path = (ctx.url or "").split("?", 1)[0].lower()
    if re.search(r"\.(pdf|xml|json|txt|jpg|jpeg|png|gif|webp|svg|css|js|zip)$", path):
        return None
    row = getattr(ctx, "url_row", None)
    if row is not None and getattr(row, "status", None) not in (None, 200):
        return None
    nodes, _errors = _page_nodes(ctx)
    if "BreadcrumbList" in _nested_types(nodes):
        return None
    return make_finding(
        "J08", "Low", "REVIEW", ctx.url,
        {"has_breadcrumb_schema": False},
        "No BreadcrumbList schema on a page below the homepage.",
        "Add BreadcrumbList JSON-LD that matches the visible breadcrumb trail.",
    )


@register(
    CheckSpec(
        check_id="J09",
        domain="Structured data / schema",
        title="Missing Article/author/date schema (E-E-A-T, GEO)",
        description="Flags article-like pages (article tag, og:type=article, long-form content, or an article URL path) that lack Article schema with author and datePublished.",
        why_it_matters="Article markup with an author and dates gives search engines and AI systems the E-E-A-T signals they use to judge trust.",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J09(ctx: CrawlContext) -> Optional[Finding]:
    dom = page_dom(ctx)
    og_type = ""
    og = row_get(ctx, "og", None)
    if isinstance(og, dict):
        og_type = str(og.get("type") or "").lower()
    if not og_type:
        meta = dom.css_first('meta[property="og:type"]')
        og_type = (meta.attributes.get("content") or "").lower() if meta else ""
    words = int(row_get(ctx, "word_count", 0) or 0)
    has_article_tag = bool(dom.css("article"))
    path = (ctx.url or "").lower()
    article_like = (
        og_type == "article"
        or bool(_ARTICLE_PATH_RE.search(path))
        or (has_article_tag and words >= 150)
        or (words >= 400 and bool(row_get(ctx, "h1", None)))
    )
    if not article_like:
        return None
    nodes, _errors = _page_nodes(ctx)
    articles = [n for n in nodes if set(types_of(n)) & _ARTICLE_TYPES]
    if not articles:
        return make_finding(
            "J09", "Medium", "REVIEW", ctx.url,
            {"reason": "missing_article_schema", "word_count": words, "og_type": og_type},
            "An article-like page has no Article schema with author and date.",
            "Add Article or BlogPosting JSON-LD with headline, author, datePublished and image.",
        )
    incomplete: List[str] = []
    if not any(_present(a.get("author")) for a in articles):
        incomplete.append("author")
    if not any(_present(a.get("datePublished")) for a in articles):
        incomplete.append("datePublished")
    if incomplete:
        return make_finding(
            "J09", "Medium", "REVIEW", ctx.url,
            {"reason": "missing_article_fields", "missing": incomplete},
            "Article schema lacks the author or date that E-E-A-T signals depend on.",
            "Add author (with a Person name/url) and datePublished to the Article JSON-LD.",
        )
    return None


@register(
    CheckSpec(
        check_id="J10",
        domain="Structured data / schema",
        title="Missing FAQ/HowTo/Product/Review schema where applicable",
        description="Detects FAQ, HowTo, Product and Review content on the page that has no matching structured data.",
        why_it_matters="Pages with clear FAQ, how-to, product or review content miss the rich results and AI citations that matching schema enables.",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J10(ctx: CrawlContext) -> Optional[Finding]:
    dom = page_dom(ctx)
    text = visible_text(ctx)
    nodes, _errors = _page_nodes(ctx)
    present = _nested_types(nodes)
    missing: List[str] = []
    headings = [
        (h.text(strip=True) or "")
        for h in dom.css("h2, h3")
    ]
    faq_headings = [h for h in headings if _FAQ_HEADING_RE.search(h)]
    details = len(dom.css("details"))
    if (len(faq_headings) >= 2 or details >= 2 or any(re.search(r"faq|سوالات متداول", h, re.I) for h in headings)):
        if not (present & _FAQ_TYPES) and "Question" not in present:
            missing.append("FAQPage")
    howto_heading = any(_HOWTO_HEADING_RE.search(h) for h in headings)
    if howto_heading and dom.css("ol li"):
        if "HowTo" not in present:
            missing.append("HowTo")
    if _PRICE_RE.search(text) or re.search(r"(add to cart|افزودن به سبد|خرید|buy now|جمع کل)", text, re.I):
        if not (present & _PRODUCT_TYPES):
            missing.append("Product")
    if _REVIEW_WORD_RE.search(text) and _RATING_RE.search(text):
        if not (present & _REVIEW_TYPES):
            missing.append("Review")
    if not missing:
        return None
    return make_finding(
        "J10", "Medium", "REVIEW", ctx.url,
        {"applicable_missing_schema": missing},
        "The page contains content types that have no matching structured data.",
        "Add the matching JSON-LD (FAQPage, HowTo, Product or Review) for the content visible on the page.",
    )


def _digits(text: str) -> str:
    trans = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return re.sub(r"\D", "", (text or "").translate(trans))


@register(
    CheckSpec(
        check_id="J11",
        domain="Structured data / schema",
        title="NAP in schema inconsistent with GBP/site (local)",
        description="Flags LocalBusiness schema whose name, telephone or address does not appear in the page's visible content.",
        why_it_matters="Name, address and phone that disagree between markup and page content send conflicting local signals to search engines.",
        default_severity="High",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J11(ctx: CrawlContext) -> Optional[Finding]:
    nodes, _errors = _page_nodes(ctx)
    locals_ = [n for n in nodes if set(types_of(n)) & _LOCAL_TYPES]
    if not locals_:
        return None
    text = visible_text(ctx)
    if not text.strip():
        return None
    low = norm_text(text)
    digits_text = _digits(text)
    mismatches: List[Dict[str, Any]] = []
    for node in locals_:
        problems: List[str] = []
        name = node.get("name")
        if isinstance(name, str) and name.strip() and norm_text(name) not in low:
            problems.append("name")
        phone = node.get("telephone")
        if isinstance(phone, str) and phone.strip():
            phone_digits = _digits(phone)
            if len(phone_digits) >= 7 and phone_digits not in digits_text:
                problems.append("telephone")
        address = node.get("address")
        if isinstance(address, str) and address.strip():
            if norm_text(address) not in low:
                problems.append("address")
        elif isinstance(address, dict):
            street = address.get("streetAddress")
            if isinstance(street, str) and street.strip() and norm_text(street) not in low:
                problems.append("streetAddress")
            locality = address.get("addressLocality")
            if isinstance(locality, str) and locality.strip() and norm_text(locality) not in low:
                problems.append("addressLocality")
        if problems:
            mismatches.append({"type": types_of(node)[0] if types_of(node) else "LocalBusiness", "mismatched": problems})
    if not mismatches:
        return None
    return make_finding(
        "J11", "High", "REVIEW", ctx.url,
        {"nap_mismatches": mismatches[:10]},
        "LocalBusiness schema data does not match the visible page content.",
        "Make the name, phone and address in the schema identical to the visible page (NAP consistency).",
    )


@register(
    CheckSpec(
        check_id="J12",
        domain="Structured data / schema",
        title="ratingValue/reviewCount fabricated or self-serving",
        description="Flags out-of-range rating values, zero review counts, self-serving Organization/LocalBusiness ratings, and reviews without author or date.",
        why_it_matters="Self-serving or unsupported review markup violates Google's review-snippet policies and can trigger a manual action.",
        default_severity="High",
        fix_tier="FLAG",
        data_source="C",
        fix_template=None,
    )
)
def check_J12(ctx: CrawlContext) -> Optional[Finding]:
    nodes, _errors = _page_nodes(ctx)
    if not nodes:
        return None
    text = visible_text(ctx)
    issues: List[Dict[str, Any]] = []
    org_ids = {
        str(n.get("@id")) for n in nodes
        if set(types_of(n)) & (_ORG_TYPES | _LOCAL_TYPES) and n.get("@id")
    }
    for node in nodes:
        ntypes = set(types_of(node))
        for obj in _all_objects(node):
            otypes = set(types_of(obj))
            if "AggregateRating" in otypes:
                rv = obj.get("ratingValue")
                try:
                    val = float(str(rv).replace(",", "."))
                except (TypeError, ValueError):
                    val = None
                if val is None:
                    issues.append({"issue": "aggregate_without_rating_value"})
                else:
                    best = 5.0
                    try:
                        best = float(str(obj.get("bestRating", 5)))
                    except (TypeError, ValueError):
                        pass
                    if val < 0 or val > best:
                        issues.append({"issue": "rating_out_of_range", "ratingValue": rv, "bestRating": best})
                count = obj.get("reviewCount", obj.get("ratingCount"))
                if count is not None:
                    try:
                        if float(str(count)) <= 0:
                            issues.append({"issue": "zero_review_count"})
                    except (TypeError, ValueError):
                        pass
                if ntypes & (_ORG_TYPES | _LOCAL_TYPES):
                    issues.append({"issue": "self_serving_organization_rating", "type": sorted(ntypes)[0]})
                if not _REVIEW_WORD_RE.search(text):
                    issues.append({"issue": "aggregate_rating_without_visible_reviews"})
            if "Review" in otypes:
                if not _present(obj.get("author")):
                    issues.append({"issue": "review_without_author"})
                if not _present(obj.get("datePublished")):
                    issues.append({"issue": "review_without_date"})
                item = obj.get("itemReviewed")
                if isinstance(item, dict) and item.get("@id") and str(item.get("@id")) in org_ids:
                    issues.append({"issue": "self_serving_review"})
                if isinstance(item, dict) and (set(types_of(item)) & (_ORG_TYPES | _LOCAL_TYPES)) and not item.get("@id"):
                    issues.append({"issue": "self_serving_review"})
    if not issues:
        return None
    # De-duplicate identical issue records.
    uniq: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for item in issues:
        key = json.dumps(item, sort_keys=True, ensure_ascii=False)
        if key not in seen:
            seen.add(key)
            uniq.append(item)
    return make_finding(
        "J12", "High", "FLAG", ctx.url,
        {"rating_issues": uniq[:15], "visible_text_mentions_reviews": bool(_REVIEW_WORD_RE.search(text))},
        "Review markup looks unsupported, out of range or self-serving.",
        "Remove fabricated or self-serving ratings; keep only genuine reviews with author and date that are visible on the page.",
    )


def _schema_signature(nodes: List[Dict[str, Any]]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for node in nodes:
        for ty in types_of(node) or ["Unknown"]:
            body = {k: v for k, v in node.items() if k not in ("@context",)}
            out.setdefault(ty, "")
            out[ty] += json.dumps(body, sort_keys=True, ensure_ascii=False)
    return out


@register(
    CheckSpec(
        check_id="J13",
        domain="Structured data / schema",
        title="Schema present in response vs render mismatch",
        description="Compares JSON-LD in the raw HTML response with JSON-LD in the JavaScript-rendered DOM and flags differences.",
        why_it_matters="Schema that only appears after JavaScript runs may be missed by crawlers that do not render, and schema removed by scripts disappears entirely.",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="R",
        fix_template=None,
    )
)
def check_J13(ctx: CrawlContext) -> Optional[Finding]:
    if not getattr(ctx, "rendered_html", None):
        return None
    raw_nodes, raw_errors = jsonld_nodes(ctx, rendered=False)
    ren_nodes, ren_errors = jsonld_nodes(ctx, rendered=True)
    raw_sig = _schema_signature(flatten_jsonld(raw_nodes))
    ren_sig = _schema_signature(flatten_jsonld(ren_nodes))
    if raw_sig == ren_sig and len(raw_errors) == len(ren_errors):
        return None
    added = sorted(set(ren_sig) - set(raw_sig))
    removed = sorted(set(raw_sig) - set(ren_sig))
    changed = sorted(t for t in set(raw_sig) & set(ren_sig) if raw_sig[t] != ren_sig[t])
    if not (added or removed or changed):
        return None
    return make_finding(
        "J13", "Medium", "REVIEW", ctx.url,
        {"added_in_render": added, "removed_in_render": removed, "changed_in_render": changed},
        "Structured data differs between the raw HTML response and the rendered DOM.",
        "Emit the same JSON-LD in the server response so crawlers that do not render still see it.",
    )


# ---------------------------------------------------------------------------
# J14 - J15 (existing checks, kept with their original behaviour)
# ---------------------------------------------------------------------------

@register(
    CheckSpec(
        check_id="J14",
        domain="Structured data / schema",
        title="Incomplete schema (missing recommended properties)",
        description="Detects: a known schema.org type missing Google-recommended properties",
        why_it_matters="Missing recommended properties reduce rich-result eligibility and AI answer citation.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J14(ctx: CrawlContext) -> Optional[Finding]:
    gaps = schema_recommended_gaps(ctx.structured_data)
    if gaps:
        return Finding(
            check_id="J14",
            severity="Low",
            tier="REVIEW",
            affected_urls=[ctx.url],
            wp_object_map={},
            evidence={"missing": dict(gaps)},
            why_it_matters="Missing recommended schema properties reduce rich-result eligibility.",
            recommended_fix="Add the missing properties to the structured-data block(s).",
        )
    return None


@register(
    CheckSpec(
        check_id="J15",
        domain="Structured data / schema",
        title="Microdata/RDFa used without JSON-LD",
        description="Detects: structured data expressed as Microdata/RDFa but not JSON-LD",
        why_it_matters="Google recommends JSON-LD; inline Microdata/RDFa is harder to maintain and parse.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_J15(ctx: CrawlContext) -> Optional[Finding]:
    row = ctx.url_row
    if not row:
        return None
    micro = getattr(row, "microdata_types", None) or []
    rdfa = getattr(row, "rdfa_types", None) or []
    has_jsonld = bool(getattr(row, "jsonld", None) or ctx.structured_data)
    if (micro or rdfa) and not has_jsonld:
        return Finding(
            check_id="J15",
            severity="Low",
            tier="REVIEW",
            affected_urls=[ctx.url],
            wp_object_map={},
            evidence={"microdata": micro, "rdfa": rdfa},
            why_it_matters="JSON-LD is Google's recommended structured-data format.",
            recommended_fix="Re-express the Microdata/RDFa markup as JSON-LD.",
        )
    return None
