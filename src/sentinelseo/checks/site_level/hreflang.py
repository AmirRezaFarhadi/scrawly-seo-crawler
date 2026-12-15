"""Domain I: hreflang (site-level checks).

I02 hreflang to a non-canonical or non-200 URL, I03 invalid language/region
codes, I04 missing x-default, I05 hreflang and canonical conflict, I06
duplicate entries for one locale, I07 HTML vs sitemap vs header mismatch,
I08 missing self-reference. I01 (missing return tag) lives in checks.py.
"""
from __future__ import annotations

import re
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

from sentinelseo.audit.context import SiteContext
from sentinelseo.checks._common import hreflang_entries, make_finding
from sentinelseo.checks.registry import CheckSpec, Finding
from sentinelseo.checks.site_level.registry import register_site_level

_ISO_639_1 = set("""
aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co cr cs
cu cv cy da de dv dz ee el en eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha
he hi ho hr ht hu hy hz ia id ie ig ii ik io is it iu ja jv ka kg ki kj kk kl km kn
ko kr ks ku kv kw ky la lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb
nd ne ng nl nn no nr nv ny oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd
se sg si sk sl sm sn so sq sr ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw
ty ug uk ur uz ve vi vo wa wo xh yi yo za zh zu
""".split())

_ISO_3166_1 = set("""
ad ae af ag ai al am ao aq ar as at au aw ax az ba bb bd be bf bg bh bi bj bl bm bn
bo bq br bs bt bv bw by bz ca cc cd cf cg ch ci ck cl cm cn co cr cu cv cw cx cy cz
de dj dk dm do dz ec ee eg eh er es et fi fj fk fm fo fr ga gb gd ge gf gg gh gi gl
gm gn gp gq gr gs gt gu gw gy hk hm hn hr ht hu id ie il im in io iq ir is it je jm
jo jp ke kg kh ki km kn kp kr kw ky kz la lb lc li lk lr ls lt lu lv ly ma mc md me
mf mg mh mk ml mm mn mo mp mq mr ms mt mu mv mw mx my mz na nc ne nf ng ni nl no np
nr nu nz om pa pe pf pg ph pk pl pm pn pr ps pt pw py qa re ro rs ru rw sa sb sc sd
se sg sh si sj sk sl sm sn so sr ss st sv sx sy sz tc td tf tg th tj tk tl tm tn to
tr tt tv tw tz ua ug um us uy uz va vc ve vg vi vn vu wf ws ye yt za zm zw
""".split())

_HEADER_LINK_RE = re.compile(r"<([^>]+)>\s*((?:;\s*[^,;]+)*)")


def is_valid_hreflang(code: str) -> bool:
    """BCP 47 shaped check for hreflang values: lang[-script][-region] or x-default."""
    raw = (code or "").strip()
    if not raw:
        return False
    if raw.lower() == "x-default":
        return True
    if "_" in raw or " " in raw:
        return False
    parts = raw.split("-")
    lang = parts[0].lower()
    if not (lang.isalpha() and (len(lang) == 2 and lang in _ISO_639_1 or len(lang) == 3)):
        return False
    rest = parts[1:]
    i = 0
    if i < len(rest) and len(rest[i]) == 4 and rest[i].isalpha():
        i += 1  # script subtag (Hans, Latn, Arab, ...)
    if i < len(rest):
        region = rest[i]
        if len(region) == 2 and region.isalpha() and region.lower() in _ISO_3166_1:
            i += 1
        elif len(region) == 3 and region.isdigit():
            i += 1
        else:
            return False
    return i == len(rest)


def _resolved_canonical(url: str, ctx: Any) -> str:
    row = getattr(ctx, "url_row", None)
    canonical = getattr(row, "canonical", None) if row is not None else None
    if not canonical:
        return ""
    return urljoin(url, str(canonical)).split("#", 1)[0]


def _header_hreflang(url: str, ctx: Any) -> list[tuple[str, str]]:
    row = getattr(ctx, "url_row", None)
    headers = getattr(row, "headers", None) if row is not None else None
    if not isinstance(headers, dict):
        return []
    out: list[tuple[str, str]] = []
    for key, value in headers.items():
        if str(key).lower() != "link":
            continue
        text = str(value)
        for m in _HEADER_LINK_RE.finditer(text):
            target, params = m.group(1).strip(), m.group(2).lower()
            if "rel=" not in params or "alternate" not in params or "hreflang=" not in params:
                continue
            hm = re.search(r'hreflang\s*=\s*"?([^";,\s]+)"?', params)
            if not hm:
                continue
            out.append((hm.group(1).strip().lower(), urljoin(url, target).split("#", 1)[0]))
    return out


def _same_url(a: str, b: str) -> bool:
    pa, pb = urlparse(a), urlparse(b)
    return (pa.netloc.lower(), pa.path.rstrip("/"), pa.query) == (
        pb.netloc.lower(), pb.path.rstrip("/"), pb.query
    )


def _cluster_pages(site: SiteContext) -> list[tuple[str, list[tuple[str, str]]]]:
    out: list[tuple[str, list[tuple[str, str]]]] = []
    for url, ctx in site.pages.items():
        entries = hreflang_entries(ctx)
        if entries:
            out.append((url, entries))
    return out


@register_site_level(CheckSpec(
    check_id="I02", domain="Internationalization",
    title="hreflang to non-canonical / non-200 URL",
    description="Flags hreflang annotations whose target URL returns a non-200 status or canonicalizes to a different URL.",
    why_it_matters="Google ignores hreflang annotations that point at redirects, errors, or non-canonical URLs, breaking the language cluster.",
    default_severity="High", fix_tier="REVIEW", data_source="crawl",
))
def check_I02(site: SiteContext) -> Iterable[Finding]:
    for url, entries in _cluster_pages(site):
        bad: list[dict[str, Any]] = []
        for lang, target in entries:
            ctx = site.pages.get(target)
            if ctx is None:
                for key, candidate in site.pages.items():
                    if _same_url(key, target):
                        ctx = candidate
                        break
            if ctx is None:
                continue
            row = getattr(ctx, "url_row", None)
            status = getattr(row, "status", None) if row is not None else None
            canonical = _resolved_canonical(target, ctx)
            if status is not None and status != 200:
                bad.append({"hreflang": lang, "target": target, "reason": f"status_{status}"})
            elif canonical and not _same_url(canonical, target):
                bad.append({"hreflang": lang, "target": target, "reason": "non_canonical",
                            "canonical": canonical})
        if bad:
            yield make_finding(
                "I02", "High", "REVIEW", url,
                {"bad_hreflang_targets": bad[:15], "count": len(bad)},
                "hreflang pointing at non-200 or non-canonical URLs is ignored.",
                "Point every hreflang at the canonical, 200-OK URL of that language version.",
            )


@register_site_level(CheckSpec(
    check_id="I03", domain="Internationalization",
    title="Invalid language/region codes",
    description="Validates hreflang values against ISO 639-1 language codes, ISO 3166-1 regions and script subtags.",
    why_it_matters="Invalid hreflang codes are ignored, so the intended language version is never linked.",
    default_severity="Medium", fix_tier="REVIEW", data_source="crawl",
))
def check_I03(site: SiteContext) -> Iterable[Finding]:
    for url, entries in _cluster_pages(site):
        invalid = sorted({code for code, _ in entries if not is_valid_hreflang(code)})
        if invalid:
            yield make_finding(
                "I03", "Medium", "REVIEW", url,
                {"invalid_codes": invalid[:15]},
                "Invalid hreflang codes are ignored by search engines.",
                "Use valid BCP 47 codes such as en, en-US, fa-IR, zh-Hans or x-default.",
            )


@register_site_level(CheckSpec(
    check_id="I04", domain="Internationalization",
    title="Missing `x-default`",
    description="Flags hreflang clusters that do not declare an x-default fallback page.",
    why_it_matters="Without x-default, search engines must guess which page to show users whose language is not in the cluster.",
    default_severity="Low", fix_tier="REVIEW", data_source="crawl",
))
def check_I04(site: SiteContext) -> Iterable[Finding]:
    for url, entries in _cluster_pages(site):
        if not any(lang == "x-default" for lang, _ in entries):
            yield make_finding(
                "I04", "Low", "REVIEW", url,
                {"languages": sorted({lang for lang, _ in entries})[:20]},
                "No x-default page is declared for this hreflang cluster.",
                'Add <link rel="alternate" hreflang="x-default" href="..."> pointing at the fallback page.',
            )


@register_site_level(CheckSpec(
    check_id="I05", domain="Internationalization",
    title="hreflang + canonical conflict",
    description="Flags pages that declare hreflang annotations while their canonical points to a different URL in the cluster (typically another language).",
    why_it_matters="Conflicting canonical and hreflang signals make search engines drop the page from its language cluster.",
    default_severity="High", fix_tier="REVIEW", data_source="crawl",
))
def check_I05(site: SiteContext) -> Iterable[Finding]:
    for url, entries in _cluster_pages(site):
        ctx = site.pages[url]
        canonical = _resolved_canonical(url, ctx)
        if not canonical or _same_url(canonical, url):
            continue
        targets = {target: lang for lang, target in entries}
        self_langs = [lang for lang, target in entries if _same_url(target, url)]
        canon_lang = next((lang for target, lang in targets.items() if _same_url(target, canonical)), None)
        conflict = False
        if self_langs:
            conflict = True  # page says "this URL is the en page" yet canonicalizes away
        elif canon_lang is not None:
            conflict = True
        if conflict:
            yield make_finding(
                "I05", "High", "REVIEW", url,
                {"canonical": canonical, "canonical_hreflang": canon_lang,
                 "self_hreflang": self_langs, "cluster_size": len(entries)},
                "The canonical points to another URL while hreflang declares this page as a language version.",
                "Make the canonical self-referential for each language version, or remove the self hreflang entry.",
            )


@register_site_level(CheckSpec(
    check_id="I06", domain="Internationalization",
    title="Multiple/duplicate hreflang entries for same locale",
    description="Flags repeated hreflang values on one page, including the same locale pointing at different URLs.",
    why_it_matters="Duplicate entries for one locale make the annotation ambiguous and search engines may ignore the whole set.",
    default_severity="Medium", fix_tier="REVIEW", data_source="crawl",
))
def check_I06(site: SiteContext) -> Iterable[Finding]:
    for url, entries in _cluster_pages(site):
        seen: dict[str, list[str]] = {}
        for lang, target in entries:
            seen.setdefault(lang, []).append(target)
        dups = {lang: urls for lang, urls in seen.items() if len(urls) > 1}
        if dups:
            yield make_finding(
                "I06", "Medium", "REVIEW", url,
                {"duplicate_locales": {k: v[:5] for k, v in list(dups.items())[:10]}},
                "Duplicate hreflang entries for one locale make the annotation ambiguous.",
                "Keep exactly one URL per hreflang value on each page.",
            )


@register_site_level(CheckSpec(
    check_id="I07", domain="Internationalization",
    title="hreflang in HTML vs sitemap vs header inconsistency",
    description="Compares hreflang annotations in the HTML <link> tags with the HTTP Link header and sitemap <xhtml:link> alternates when those sources exist.",
    why_it_matters="Contradictory hreflang declarations across HTML, headers and sitemaps confuse search engines and can void the whole cluster.",
    default_severity="Medium", fix_tier="REVIEW", data_source="crawl",
))
def check_I07(site: SiteContext) -> Iterable[Finding]:
    for url, entries in _cluster_pages(site):
        ctx = site.pages[url]
        html_set = {(lang, target.rstrip("/")) for lang, target in entries}
        sources: dict[str, set[tuple[str, str]]] = {}
        header = _header_hreflang(url, ctx)
        if header:
            sources["header"] = {(lang, target.rstrip("/")) for lang, target in header}
        sm = site.sitemap_hreflang.get(url) or []
        if sm:
            sources["sitemap"] = {(lang, urljoin(url, target).split("#", 1)[0].rstrip("/")) for lang, target in sm}
        diffs: dict[str, Any] = {}
        for name, other in sources.items():
            if other != html_set:
                diffs[name] = {
                    "only_in_html": sorted(f"{lg} {u}" for lg, u in html_set - other)[:10],
                    "only_in_" + name: sorted(f"{lg} {u}" for lg, u in other - html_set)[:10],
                }
        if diffs:
            yield make_finding(
                "I07", "Medium", "REVIEW", url,
                {"mismatches": diffs},
                "hreflang declarations disagree between HTML, HTTP headers and the sitemap.",
                "Use one source of truth for hreflang and make every source declare the same set.",
            )


@register_site_level(CheckSpec(
    check_id="I08", domain="Internationalization",
    title="Self-referential hreflang missing",
    description="Flags pages that declare hreflang annotations but do not include themselves in the cluster.",
    why_it_matters="Google recommends every language version include a self-referencing hreflang so the cluster is unambiguous.",
    default_severity="Medium", fix_tier="REVIEW", data_source="crawl",
))
def check_I08(site: SiteContext) -> Iterable[Finding]:
    for url, entries in _cluster_pages(site):
        if not any(_same_url(target, url) for _, target in entries):
            yield make_finding(
                "I08", "Medium", "REVIEW", url,
                {"declared": [f"{lang} {target}" for lang, target in entries][:10]},
                "The page declares hreflang entries but not itself.",
                "Add a self-referencing hreflang entry for this page's own language.",
            )
