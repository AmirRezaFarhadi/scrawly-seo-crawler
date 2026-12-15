"""WS7 SEO capability endpoints (all read/preview except approved llms.txt save)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from sentinelseo import edition
from sentinelseo.seo import (
    gsc_depth,
    link_opportunities,
    llms_txt,
    redirect_map,
    schema_tools,
)
from sentinelseo.seo.alerts import send_slack, send_webhook
from sentinelseo.server.alerts import AlertError

router = APIRouter()


@router.post("/api/seo/gsc-depth")
def gsc_depth_endpoint(data: dict[str, Any]) -> dict[str, Any]:
    """Analyze an uploaded Search Console export: striking distance, CTR outliers,
    cannibalization and per-page click decay."""
    return gsc_depth.analyze_gsc(list(data.get("rows") or []))


@router.post("/api/seo/redirects/validate")
def redirects_validate(data: dict[str, Any]) -> dict[str, Any]:
    """Verify old URLs: status, chain length, final target and canonical agreement."""
    return redirect_map.validate_redirect_map(
        [str(u) for u in (data.get("urls") or [])], max_hops=int(data.get("max_hops") or 10)
    )


@router.post("/api/seo/schema/generate")
def schema_generate(data: dict[str, Any]) -> dict[str, Any]:
    kind = str(data.get("kind") or "")
    try:
        node = schema_tools.generate_jsonld(kind, dict(data.get("data") or {}))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"jsonld": node, "validation": schema_tools.validate_jsonld(kind, node)}


@router.post("/api/seo/schema/validate")
def schema_validate(data: dict[str, Any]) -> dict[str, Any]:
    return schema_tools.validate_jsonld(
        str(data.get("kind") or ""), dict(data.get("jsonld") or {})
    )


@router.post("/api/seo/links/suggest")
def links_suggest(data: dict[str, Any]) -> dict[str, Any]:
    return link_opportunities.suggest_internal_links(
        list(data.get("pages") or []), limit=int(data.get("limit") or 30)
    )


@router.post("/api/seo/llms-txt/preview")
def llms_preview(data: dict[str, Any]) -> dict[str, Any]:
    text = llms_txt.generate_llms_txt(
        str(data.get("site_name") or ""), str(data.get("description") or ""),
        [str(u) for u in (data.get("sitemap_urls") or [])],
        list(data.get("top_pages") or []),
    )
    return {
        "preview": text,
        "check": llms_txt.check_llms_txt(str(data.get("base_url") or ""), text),
    }


@router.post("/api/seo/llms-txt/save")
def llms_save(data: dict[str, Any]) -> dict[str, Any]:
    """Write llms.txt only with explicit approval (preview first)."""
    if not data.get("approved"):
        raise HTTPException(status_code=400, detail="approved=True is required; preview first.")
    text = str(data.get("content") or "").strip()
    if not text.startswith("# "):
        raise HTTPException(status_code=400, detail="llms.txt must start with a site name heading.")
    from sentinelseo.desktop import _app_data_dir

    path = _app_data_dir() / "llms.txt"
    path.write_text(text, encoding="utf-8")
    return {"status": "saved", "path": str(path), "edition": edition.current()}


@router.post("/api/seo/alerts/test")
def alert_test(data: dict[str, Any]) -> dict[str, Any]:
    channel = str(data.get("channel") or "")
    try:
        if channel == "slack":
            return send_slack(str(data.get("webhook_url") or ""), str(data.get("message") or ""))
        if channel == "webhook":
            return send_webhook(
                str(data.get("webhook_url") or ""), "test",
                {"message": str(data.get("message") or "")},
            )
    except AlertError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail="channel must be slack or webhook (telegram: /api/alerts/telegram)")
