"""Domain G: external / outbound links (per-page checks).

G01 broken outbound links, G03 links to HTTP resources, G04 missing rel on
sponsored/UGC links, G05 outbound links to malware/spam domains (optional
blocklist), G06 target=_blank without rel=noopener. G02 (outbound links that
redirect) lives at site level because the redirect map is site-wide.
"""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import parse_qsl, urlparse

from sentinelseo.checks._common import anchors, make_finding
from sentinelseo.checks.registry import CheckSpec, CrawlContext, Finding, register

_SPONSORED_PARAM = re.compile(
    r"^(aff|aff_id|affid|affiliate|affiliate_id|ref|ref_id|refid|referrer|partner|"
    r"partner_id|sponsored|ad_id|cpc|click_id|gclid|fbclid|irclickid)$",
    re.I,
)
_SPONSORED_UTM = re.compile(r"(affiliate|sponsored|paid|cpc|partner|ads?)", re.I)
_SPONSORED_TEXT = re.compile(
    r"(sponsored|advertisement|\bad\b|affiliate|paid partnership|رپورتاژ|تبلیغات|تبلیغ)",
    re.I,
)
_AFFILIATE_HOST = re.compile(r"^(affiliate|aff|partners?|go|track|clicks?|links?)\.", re.I)


@register(
    CheckSpec(
        check_id="G01",
        domain="External / outbound links",
        title="Broken outbound links (4xx/5xx)",
        description="Flags external links whose HTTP status is 4xx/5xx or unreachable, using the crawler's outbound-link probe.",
        why_it_matters="Broken outbound links hurt trust and user experience; a dead reference looks careless to readers and to search quality raters.",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_G01(ctx: CrawlContext) -> Optional[Finding]:
    status_map = getattr(ctx, "external_status", None) or {}
    if not status_map:
        return None
    broken: list[dict[str, object]] = []
    seen: set[str] = set()
    for link in anchors(ctx):
        if not link["external"] or link["url"] in seen:
            continue
        seen.add(link["url"])
        status = status_map.get(link["url"])
        if status is not None and (status >= 400 or status == 0):
            broken.append({"url": link["url"], "status": status, "anchor": link["text"]})
    if not broken:
        return None
    return make_finding(
        "G01", "Medium", "REVIEW", ctx.url,
        {"broken_outbound": broken[:25], "count": len(broken)},
        "Broken outbound links hurt trust and user experience.",
        "Update or remove the links that return 4xx/5xx, or replace them with a working source.",
    )


@register(
    CheckSpec(
        check_id="G03",
        domain="External / outbound links",
        title="Links to non-secure (HTTP) external resources",
        description="Flags outbound links that point to http:// (and http:// links on an https page, which browsers treat as mixed content).",
        why_it_matters="Insecure links leak referrer data, can be tampered with in transit, and on HTTPS pages trigger mixed-content warnings.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_G03(ctx: CrawlContext) -> Optional[Finding]:
    page_https = urlparse(ctx.url).scheme.lower() == "https"
    insecure: list[dict[str, str]] = []
    seen: set[str] = set()
    for link in anchors(ctx):
        if not link["url"].lower().startswith("http://"):
            continue
        if not link["external"] and not page_https:
            continue
        if link["url"] in seen:
            continue
        seen.add(link["url"])
        insecure.append({
            "url": link["url"],
            "anchor": link["text"],
            "scope": "external" if link["external"] else "internal-mixed-content",
        })
    if not insecure:
        return None
    return make_finding(
        "G03", "Low", "REVIEW", ctx.url,
        {"insecure_links": insecure[:25], "count": len(insecure)},
        "Links to HTTP resources are insecure and can trigger mixed-content warnings.",
        "Change the links to https:// where the destination supports it.",
    )


@register(
    CheckSpec(
        check_id="G04",
        domain="External / outbound links",
        title="Missing `rel` on sponsored/UGC links",
        description="Flags links that look paid or affiliate (affiliate/partner/referral parameters or hosts) without rel=sponsored or rel=nofollow.",
        why_it_matters="Google's link spam guidelines require qualifying paid and affiliate links; unqualified links can trigger a manual action.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_G04(ctx: CrawlContext) -> Optional[Finding]:
    flagged: list[dict[str, str]] = []
    seen: set[str] = set()
    for link in anchors(ctx):
        if link["url"] in seen:
            continue
        if link["rel"] & {"sponsored", "nofollow"}:
            continue
        parsed = urlparse(link["url"])
        params = {k.lower(): v for k, v in parse_qsl(parsed.query)}
        is_sponsored = any(_SPONSORED_PARAM.match(k) for k in params)
        is_sponsored = is_sponsored or any(
            _SPONSORED_UTM.search(v) for k, v in params.items() if k.startswith("utm_")
        )
        is_sponsored = is_sponsored or bool(_AFFILIATE_HOST.match(parsed.hostname or ""))
        is_sponsored = is_sponsored or bool(
            link["external"] and _SPONSORED_TEXT.search(link["text"] or "")
        )
        if not is_sponsored:
            continue
        seen.add(link["url"])
        flagged.append({"url": link["url"], "anchor": link["text"], "rel": " ".join(sorted(link["rel"]))})
    if not flagged:
        return None
    return make_finding(
        "G04", "Low", "REVIEW", ctx.url,
        {"unqualified_links": flagged[:25], "count": len(flagged)},
        "Paid and affiliate links must be qualified so search engines don't count them as endorsements.",
        'Add rel="sponsored" (or rel="nofollow") to these links.',
    )


@register(
    CheckSpec(
        check_id="G05",
        domain="External / outbound links",
        title="Outbound links to malware/spam domains (optional API)",
        description="Checks outbound links against a spam/malware domain blocklist. Off unless a blocklist is configured (profile option 'spam_domains' or the spam_domains field).",
        why_it_matters="Linking to known spam or malware domains can drag down site reputation and expose visitors to harm.",
        default_severity="Medium",
        fix_tier="FLAG",
        data_source="X",
        fix_template=None,
    )
)
def check_G05(ctx: CrawlContext) -> Optional[Finding]:
    blocklist = {str(d).strip().lower().lstrip(".") for d in (getattr(ctx, "spam_domains", None) or set()) if d}
    if not blocklist:
        return None
    hits: list[dict[str, str]] = []
    seen: set[str] = set()
    for link in anchors(ctx):
        if link["url"] in seen:
            continue
        host = (link["host"] or "").split(":")[0].lower()
        if not host:
            continue
        parts = host.split(".")
        candidates = {".".join(parts[i:]) for i in range(len(parts))}
        matched = sorted(candidates & blocklist)
        if not matched:
            continue
        seen.add(link["url"])
        hits.append({"url": link["url"], "domain": matched[0], "anchor": link["text"]})
    if not hits:
        return None
    return make_finding(
        "G05", "Medium", "FLAG", ctx.url,
        {"blocklisted_links": hits[:25], "count": len(hits)},
        "Links to known spam or malware domains can damage reputation and expose visitors.",
        "Remove the links and review how they were added to the page.",
    )


@register(
    CheckSpec(
        check_id="G06",
        domain="External / outbound links",
        title="`target=_blank` without `rel=noopener`",
        description="Flags links that open in a new tab without rel=noopener or rel=noreferrer.",
        why_it_matters="Without noopener the opened page can access window.opener (tabnabbing), and older browsers do not add it automatically.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_G06(ctx: CrawlContext) -> Optional[Finding]:
    unsafe: list[dict[str, str]] = []
    seen: set[str] = set()
    for link in anchors(ctx):
        if link["target"] != "_blank":
            continue
        if link["rel"] & {"noopener", "noreferrer"}:
            continue
        if link["url"] in seen:
            continue
        seen.add(link["url"])
        unsafe.append({"url": link["url"], "anchor": link["text"]})
    if not unsafe:
        return None
    return make_finding(
        "G06", "Low", "REVIEW", ctx.url,
        {"target_blank_without_noopener": unsafe[:25], "count": len(unsafe)},
        "Links opening a new tab without noopener allow tabnabbing.",
        'Add rel="noopener" (or rel="noopener noreferrer") to these links.',
    )
