"""Domain H: images (per-page checks).

H01 missing alt, H02 decorative image without empty alt, H03 alt too long or
stuffed, H04 images over 100 KB, H05 missing width/height, H06 broken image
src, H07 no next-gen format, H08 missing lazy loading, H09 missing
fetchpriority on the LCP image, H10 oversized images. H11 (image sitemap
entries) is site-level.
"""
from __future__ import annotations

import re
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

from sentinelseo.checks._common import image_refs, img_nodes, make_finding
from sentinelseo.checks.registry import CheckSpec, CrawlContext, Finding, register

IMAGE_KB_MAX = 100
ALT_CHAR_MAX = 100
OVERSIZE_RATIO = 2.0
OVERSIZE_MIN_DELTA_PX = 300
LCP_MIN_WIDTH_PX = 200

_WORD_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)
_FILENAME_RE = re.compile(r"[\w-]+\.(jpe?g|png|gif|webp|avif|bmp)\b", re.I)
_LEGACY_EXT = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".tif")


def _int(value: Any) -> Optional[int]:
    try:
        if value is None or value == "":
            return None
        return int(float(str(value).strip().rstrip("px")))
    except (TypeError, ValueError):
        return None


def _is_tracking_pixel(attrs: dict[str, Any]) -> bool:
    w, h = _int(attrs.get("width")), _int(attrs.get("height"))
    return (w == 1 and h == 1) or bool(
        re.search(
            r"(^|[/_.-])(pixel|spacer|blank|tracking)([/_.-]|$)",
            str(attrs.get("src") or ""), re.I,
        )
    )


def _is_decorative(attrs: dict[str, Any]) -> bool:
    role = str(attrs.get("role") or "").strip().lower()
    aria_hidden = str(attrs.get("aria-hidden") or "").strip().lower()
    return role in ("presentation", "none") or aria_hidden == "true"


def _src_abs(ctx: CrawlContext, attrs: dict[str, Any]) -> str:
    return urljoin(ctx.url, str(attrs.get("src") or "").strip()).split("#", 1)[0]


@register(
    CheckSpec(
        check_id="H01",
        domain="Images & media",
        title="Missing alt text (non-decorative)",
        description="Flags <img> elements without an alt attribute, excluding images marked as decorative.",
        why_it_matters="Missing alt text deprives screen readers and image search of any description of the image.",
        default_severity="Medium",
        fix_tier="AUTO",
        data_source="C",
        fix_template=None,
    )
)
def check_H01(ctx: CrawlContext) -> Optional[Finding]:
    missing: list[dict[str, Any]] = []
    for item in img_nodes(ctx):
        attrs = item["attrs"]
        if _is_tracking_pixel(attrs) or _is_decorative(attrs):
            continue
        if "alt" not in attrs or attrs.get("alt") is None:
            missing.append({"src": _src_abs(ctx, attrs), "position": item["index"]})
    if not missing:
        return None
    return make_finding(
        "H01", "Medium", "AUTO", ctx.url,
        {"images_missing_alt": missing[:25], "count": len(missing)},
        "Missing alt text deprives screen readers and image search of a description.",
        'Add a short, descriptive alt attribute to each meaningful image (use alt="" for decorative ones).',
    )


@register(
    CheckSpec(
        check_id="H02",
        domain="Images & media",
        title="Decorative image missing empty `alt=\"\"`",
        description="Flags images marked decorative (role=presentation or aria-hidden=true) that lack an empty alt attribute.",
        why_it_matters="A decorative image without alt=\"\" is still announced by screen readers or flagged as missing alt.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_H02(ctx: CrawlContext) -> Optional[Finding]:
    flagged: list[dict[str, Any]] = []
    for item in img_nodes(ctx):
        attrs = item["attrs"]
        if not _is_decorative(attrs):
            continue
        if attrs.get("alt") != "":
            flagged.append({
                "src": _src_abs(ctx, attrs), "alt": attrs.get("alt"),
                "position": item["index"],
            })
    if not flagged:
        return None
    return make_finding(
        "H02", "Low", "REVIEW", ctx.url,
        {"decorative_without_empty_alt": flagged[:25], "count": len(flagged)},
        "Decorative images should carry alt=\"\" so assistive technology skips them.",
        'Add alt="" to decorative images and keep role="presentation" or aria-hidden="true" if already present.',
    )


def _alt_is_stuffed(alt: str) -> Optional[str]:
    if len(alt) > ALT_CHAR_MAX:
        return "too_long"
    words = [w.lower() for w in _WORD_RE.findall(alt)]
    if _FILENAME_RE.search(alt):
        return "filename"
    if len(words) >= 6:
        counts: dict[str, int] = {}
        for w in words:
            counts[w] = counts.get(w, 0) + 1
        if max(counts.values()) >= 3:
            return "repeated_keyword"
    if "|" in alt or (alt.count(",") >= 4 and len(words) >= 8):
        return "keyword_list"
    if len(words) >= 8 and len(set(words)) / len(words) < 0.55:
        return "low_variety"
    return None


@register(
    CheckSpec(
        check_id="H03",
        domain="Images & media",
        title="Alt text too long / keyword-stuffed",
        description="Flags alt attributes over 100 characters, keyword lists, repeated keywords, or filename-style alt text.",
        why_it_matters="Stuffed alt text reads as spam and is ignored by search engines; it also hurts screen-reader users.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_H03(ctx: CrawlContext) -> Optional[Finding]:
    flagged: list[dict[str, Any]] = []
    for item in img_nodes(ctx):
        attrs = item["attrs"]
        alt = attrs.get("alt")
        if not isinstance(alt, str) or not alt.strip():
            continue
        reason = _alt_is_stuffed(alt.strip())
        if reason:
            flagged.append({
                "src": _src_abs(ctx, attrs), "alt": alt[:160],
                "length": len(alt), "reason": reason,
            })
    if not flagged:
        return None
    return make_finding(
        "H03", "Low", "REVIEW", ctx.url,
        {"stuffed_alt": flagged[:25], "count": len(flagged)},
        "Stuffed or over-long alt text reads as spam and is ignored by search engines.",
        "Rewrite the alt text as one short, natural description of the image.",
    )


@register(
    CheckSpec(
        check_id="H04",
        domain="Images & media",
        title="Images >100KB (unoptimized)",
        description="Flags images whose downloaded size exceeds 100 KB, using the crawler's image size probe.",
        why_it_matters="Heavy images slow down page load and hurt LCP, especially on mobile connections.",
        default_severity="Medium",
        fix_tier="AUTO",
        data_source="C",
        fix_template=None,
    )
)
def check_H04(ctx: CrawlContext) -> Optional[Finding]:
    heavy: list[dict[str, Any]] = []
    for ref in image_refs(ctx):
        size = ref.get("bytes")
        if size is None:
            continue
        try:
            kb = round(float(size) / 1024.0, 1)
        except (TypeError, ValueError):
            continue
        if kb > IMAGE_KB_MAX:
            heavy.append({"src": ref.get("src"), "kb": kb})
    if not heavy:
        return None
    return make_finding(
        "H04", "Medium", "AUTO", ctx.url,
        {"heavy_images": heavy[:25], "count": len(heavy), "threshold_kb": IMAGE_KB_MAX},
        "Heavy images slow down page load and hurt LCP.",
        "Compress these images, resize them to the rendered dimensions and serve WebP or AVIF.",
    )


@register(
    CheckSpec(
        check_id="H05",
        domain="Images & media",
        title="Images missing width/height (CLS risk)",
        description="Flags <img> elements without explicit width and height attributes.",
        why_it_matters="Without width and height the browser reserves no space, so the layout shifts as images load (CLS).",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_H05(ctx: CrawlContext) -> Optional[Finding]:
    missing: list[dict[str, Any]] = []
    for item in img_nodes(ctx):
        attrs = item["attrs"]
        if _is_tracking_pixel(attrs):
            continue
        w, h = _int(attrs.get("width")), _int(attrs.get("height"))
        if not w or not h:
            missing.append({
                "src": _src_abs(ctx, attrs), "width": attrs.get("width"),
                "height": attrs.get("height"), "position": item["index"],
            })
    if not missing:
        return None
    return make_finding(
        "H05", "Medium", "REVIEW", ctx.url,
        {"images_missing_dimensions": missing[:25], "count": len(missing)},
        "Images without width and height cause layout shifts (CLS) while loading.",
        "Add the intrinsic width and height attributes (and height: auto in CSS) to every image.",
    )


@register(
    CheckSpec(
        check_id="H06",
        domain="Images & media",
        title="Broken image src (4xx)",
        description="Flags images whose URL returns 4xx/5xx or cannot be fetched, using the crawler's image probe.",
        why_it_matters="Broken images leave empty boxes, hurt trust and waste crawl budget.",
        default_severity="Medium",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_H06(ctx: CrawlContext) -> Optional[Finding]:
    broken: list[dict[str, Any]] = []
    for ref in image_refs(ctx):
        status = ref.get("status")
        if status is None:
            continue
        if status >= 400 or status == 0:
            broken.append({"src": ref.get("src"), "status": status})
    if not broken:
        return None
    return make_finding(
        "H06", "Medium", "REVIEW", ctx.url,
        {"broken_images": broken[:25], "count": len(broken)},
        "Broken images leave empty boxes and hurt trust.",
        "Fix the image URL, restore the file, or remove the <img> tag.",
    )


@register(
    CheckSpec(
        check_id="H07",
        domain="Images & media",
        title="Next-gen format not used (no WebP/AVIF)",
        description="Flags raster images served as JPEG/PNG/GIF instead of WebP or AVIF (images inside <picture> are treated as handled).",
        why_it_matters="WebP and AVIF files are typically 25 to 50 percent smaller than JPEG or PNG at the same quality.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_H07(ctx: CrawlContext) -> Optional[Finding]:
    legacy: list[dict[str, Any]] = []
    for item in img_nodes(ctx):
        attrs = item["attrs"]
        src = str(attrs.get("src") or "").strip()
        if not src or src.startswith("data:") or item["in_picture"]:
            continue
        path = urlparse(_src_abs(ctx, attrs)).path.lower()
        if path.endswith(_LEGACY_EXT):
            legacy.append({"src": _src_abs(ctx, attrs), "format": path.rsplit(".", 1)[-1]})
    if not legacy:
        return None
    return make_finding(
        "H07", "Low", "REVIEW", ctx.url,
        {"legacy_format_images": legacy[:25], "count": len(legacy)},
        "JPEG/PNG images are usually much larger than WebP or AVIF.",
        "Serve these images as WebP or AVIF, using <picture> with a fallback for old browsers.",
    )


@register(
    CheckSpec(
        check_id="H08",
        domain="Images & media",
        title="Missing lazy-loading below the fold",
        description="Flags images after the first meaningful image that do not use loading=lazy (the first image is treated as the LCP candidate).",
        why_it_matters="Eagerly loading every image competes with the LCP image for bandwidth and delays the metrics that matter.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="C",
        fix_template=None,
    )
)
def check_H08(ctx: CrawlContext) -> Optional[Finding]:
    missing: list[dict[str, Any]] = []
    seen_first_meaningful = False
    for item in img_nodes(ctx):
        attrs = item["attrs"]
        if _is_tracking_pixel(attrs):
            continue
        w, h = _int(attrs.get("width")) or 0, _int(attrs.get("height")) or 0
        if not seen_first_meaningful:
            # The first image is usually the logo or the LCP image; leave it eager.
            if w >= LCP_MIN_WIDTH_PX or h >= LCP_MIN_WIDTH_PX or "width" not in attrs:
                seen_first_meaningful = True
            continue
        loading = str(attrs.get("loading") or "").strip().lower()
        fetchpriority = str(attrs.get("fetchpriority") or "").strip().lower()
        if loading == "lazy" or fetchpriority == "high":
            continue
        missing.append({
            "src": _src_abs(ctx, attrs), "loading": loading or None,
            "position": item["index"],
        })
    if not missing:
        return None
    return make_finding(
        "H08", "Low", "REVIEW", ctx.url,
        {"not_lazy_loaded": missing[:25], "count": len(missing)},
        "Images below the fold should load lazily so they don't compete with the LCP image.",
        'Add loading="lazy" to images below the fold (keep the LCP image eager).',
    )


def _lcp_candidate(ctx: CrawlContext, rendered: bool) -> Optional[dict[str, Any]]:
    for item in img_nodes(ctx, rendered):
        attrs = item["attrs"]
        if _is_tracking_pixel(attrs):
            continue
        w = _int(attrs.get("width")) or 0
        if w >= LCP_MIN_WIDTH_PX or "width" not in attrs:
            return item
    return None


@register(
    CheckSpec(
        check_id="H09",
        domain="Images & media",
        title="Missing `fetchpriority` on LCP image",
        description="Flags pages whose likely LCP image (the first meaningful image) does not set fetchpriority=high.",
        why_it_matters="Telling the browser which image is the LCP element with fetchpriority=high improves LCP, a Core Web Vital.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="R",
        fix_template=None,
    )
)
def check_H09(ctx: CrawlContext) -> Optional[Finding]:
    rendered = bool(getattr(ctx, "rendered_html", None))
    candidate = _lcp_candidate(ctx, rendered)
    if candidate is None:
        return None
    attrs = candidate["attrs"]
    if str(attrs.get("fetchpriority") or "").strip().lower() == "high":
        return None
    if any(
        str(item["attrs"].get("fetchpriority") or "").strip().lower() == "high"
        for item in img_nodes(ctx, rendered)
    ):
        return None
    return make_finding(
        "H09", "Low", "REVIEW", ctx.url,
        {"lcp_image": _src_abs(ctx, attrs), "position": candidate["index"], "rendered": rendered},
        "The LCP image loads at normal priority, which delays the largest paint.",
        'Add fetchpriority="high" (and avoid loading="lazy") on the LCP image.',
    )


@register(
    CheckSpec(
        check_id="H10",
        domain="Images & media",
        title="Oversized images (rendered << natural dimensions)",
        description="Flags images whose natural width is at least twice the rendered width (and 300 px wider), using the crawler's image probe.",
        why_it_matters="Serving images much larger than their display size wastes bandwidth and slows LCP, especially on mobile.",
        default_severity="Low",
        fix_tier="REVIEW",
        data_source="R",
        fix_template=None,
    )
)
def check_H10(ctx: CrawlContext) -> Optional[Finding]:
    oversized: list[dict[str, Any]] = []
    for ref in image_refs(ctx):
        nw, rw = ref.get("natural_w"), ref.get("rendered_w")
        if not nw or not rw or rw <= 0:
            continue
        if nw >= rw * OVERSIZE_RATIO and (nw - rw) >= OVERSIZE_MIN_DELTA_PX:
            oversized.append({"src": ref.get("src"), "natural_w": nw, "rendered_w": rw})
    if not oversized:
        return None
    return make_finding(
        "H10", "Low", "REVIEW", ctx.url,
        {"oversized_images": oversized[:25], "count": len(oversized)},
        "Images much larger than their display size waste bandwidth and slow LCP.",
        "Resize the image files to at most twice the rendered width (or use srcset).",
    )
