"""JSON-LD schema generator and validator (WS7 P1)."""
from __future__ import annotations

from typing import Any

REQUIRED: dict[str, tuple[str, ...]] = {
    "Article": ("headline", "author", "datePublished", "mainEntityOfPage"),
    "Product": ("name", "image", "offers", "sku"),
    "FAQPage": ("mainEntity",),
    "LocalBusiness": ("name", "address", "telephone"),
    "BreadcrumbList": ("itemListElement",),
}


def generate_jsonld(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    """Build a minimal valid JSON-LD node for a supported schema type."""
    key = kind.strip()
    if key not in REQUIRED:
        raise ValueError(f"Unsupported schema type: {kind}")
    node: dict[str, Any] = {"@context": "https://schema.org", "@type": key}
    for prop in REQUIRED[key]:
        if prop in data and data[prop] not in (None, "", []):
            node[prop] = data[prop]
    if key == "Product" and isinstance(node.get("offers"), dict):
        node["offers"] = {"@type": "Offer", **node["offers"]}
    if key == "FAQPage" and isinstance(node.get("mainEntity"), list):
        node["mainEntity"] = [
            {"@type": "Question", **q} if isinstance(q, dict) else q
            for q in node["mainEntity"]
        ]
    return node


def validate_jsonld(kind: str, node: dict[str, Any]) -> dict[str, Any]:
    """Report required properties missing from a JSON-LD node."""
    required = REQUIRED.get(kind.strip(), ())
    if not required:
        return {"valid": False, "errors": [f"Unsupported schema type: {kind}"]}
    missing = [p for p in required if p not in node or node[p] in (None, "", [])]
    offers = node.get("offers")
    if kind == "Product" and not missing and isinstance(offers, dict):
        offer_missing = [p for p in ("price", "priceCurrency", "availability") if not offers.get(p)]
        if offer_missing:
            missing.extend("offers." + p for p in offer_missing)
    return {
        "valid": not missing,
        "missing": missing,
        "errors": [f"Missing required property: {p}" for p in missing],
    }
