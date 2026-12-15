"""Settings API routes (moved from api.py, WS2)."""
import tempfile
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import APIRouter, HTTPException

from sentinelseo import edition
from sentinelseo.db.models import (
    URL,
    Crawl,
)
from sentinelseo.db.session import (
    SessionLocal,
)
from sentinelseo.web.core import (
    _SECRET_KEYS,
    _SERP_GEN_SYSTEM,
    DEFAULT_CRAWL_SETTINGS,
    _app_version,
    _extract_page_text,
    _load_settings,
    _normalize_target,
    _parse_serp_json,
    _same_host,
    _serp_gen_prompt,
    _serp_row,
    api_ai_config,
    log,
)

router = APIRouter()


@router.get("/api/settings")
def get_settings() -> dict[str, Any]:
    s = _load_settings()
    # Never echo secrets back; expose only whether each is set.
    for k in _SECRET_KEYS:
        s[f"{k}_set"] = bool(s.get(k))
        s[k] = ""
    # AI may be configured via env (SCRAWLY_AI_*) even when not saved in the UI.
    s["ai_api_key_set"] = bool(api_ai_config().get("api_key"))
    return s


@router.get("/api/i18n")
def get_i18n() -> dict[str, Any]:
    """Resolved display language, RTL flag, display options and string catalogue."""
    from sentinelseo.i18n.catalogue import catalogue, is_rtl, resolve_language

    settings = _load_settings()
    preference = str(settings.get("language") or "auto")
    language = resolve_language(preference)
    return {
        "preference": preference,
        "language": language,
        "rtl": is_rtl(language),
        "persian_digits": bool(settings.get("persian_digits")),
        "jalali_dates": bool(settings.get("jalali_dates")),
        "offline_mode": bool(settings.get("offline_mode")),
        "proxy_url": str(settings.get("proxy_url") or ""),
        "catalogue": catalogue(language),
    }


@router.put("/api/i18n")
def put_i18n(data: dict[str, Any]) -> dict[str, Any]:
    """Persist language and display preferences (auto follows the OS locale)."""
    from sentinelseo.db.models import AppSettings
    from sentinelseo.i18n.catalogue import SUPPORTED

    allowed = ("language", "persian_digits", "jalali_dates", "offline_mode", "proxy_url")
    updates = {k: data[k] for k in allowed if k in data}
    if "language" in updates:
        value = str(updates["language"] or "auto").strip().lower()
        if value not in (*SUPPORTED, "auto"):
            raise HTTPException(status_code=400, detail="Unsupported language")
        updates["language"] = value
    db = SessionLocal()
    try:
        row = db.query(AppSettings).filter(AppSettings.id == 1).first()
        merged = {**DEFAULT_CRAWL_SETTINGS, **(dict(row.data) if row and row.data else {}), **updates}
        if row is None:
            db.add(AppSettings(id=1, data=merged))
        else:
            row.data = merged
        db.commit()
    finally:
        db.close()
    result: dict[str, Any] = get_i18n()
    return result


@router.put("/api/settings")
def put_settings(data: dict[str, Any]) -> dict[str, Any]:
    from sentinelseo.db.models import AppSettings
    db = SessionLocal()
    row = db.query(AppSettings).filter(AppSettings.id == 1).first()
    existing = dict(row.data) if row and row.data else {}
    # Blank secret in the payload means "keep the stored one" (masked round-trip).
    data = dict(data)
    for k in _SECRET_KEYS:
        if k in data and not (data[k] or "").strip():
            data.pop(k)
    # A stored AI key belongs to its provider: if the provider's address moves to
    # another host without a new key, drop the old key instead of sending it there.
    new_base = data.get("ai_base_url")
    if (new_base is not None and "ai_api_key" not in data
            and not _same_host(str(new_base), str(existing.get("ai_base_url") or ""))):
        existing.pop("ai_api_key", None)
    # Merge over defaults + existing so partial updates never clobber other keys.
    merged = {**DEFAULT_CRAWL_SETTINGS, **existing, **data}
    if row is None:
        db.add(AppSettings(id=1, data=merged))
    else:
        row.data = merged
    db.commit()
    db.close()
    out = dict(merged)
    for k in _SECRET_KEYS:
        out[f"{k}_set"] = bool(out.get(k))
        out[k] = ""
    return out


@router.get("/api/embeddings/status")
def embeddings_status() -> dict[str, Any]:
    """Is an embeddings provider configured? (Never returns the key.)"""
    from sentinelseo.ai.embeddings import embed_config, is_configured

    cfg = embed_config(_load_settings())
    return {
        "configured": is_configured(cfg),
        "base_url": cfg.get("base_url", ""),
        "model": cfg.get("model", ""),
        "api_key_set": bool(cfg.get("api_key")),
    }


@router.post("/api/embeddings/test")
def embeddings_test() -> dict[str, Any]:
    """Live probe of the configured embeddings endpoint."""
    from sentinelseo.ai.embeddings import embed_config, test_connection

    return test_connection(embed_config(_load_settings()))


@router.get("/api/embeddings/report/{crawl_id}")
def embeddings_report(crawl_id: int) -> dict[str, Any]:
    """Semantically-similar pairs + low-relevance pages from a crawl's embeddings
    pass (Pattern J). Empty unless the crawl ran with embeddings enabled."""
    db = SessionLocal()
    crawl = db.query(Crawl).filter(Crawl.id == crawl_id).first()
    db.close()
    rep = (crawl.embeddings_report if crawl else None) or {}
    return {
        "similar": rep.get("similar", []),
        "low_relevance": rep.get("low_relevance", []),
        "summary": {
            "similar_pairs": len(rep.get("similar", [])),
            "low_relevance": len(rep.get("low_relevance", [])),
            "ran": bool(rep),
        },
    }


@router.get("/api/kb")
def kb_list(limit: int = 200) -> dict[str, Any]:
    """Inspect the prompt knowledge base (generated + hand-authored guidance)."""
    from sentinelseo.prompts import kb

    return {"entries": kb.entries(limit), "stats": kb.stats()}


@router.post("/api/kb")
def kb_upsert(data: dict[str, Any]) -> dict[str, Any]:
    """Hand-author or correct guidance for a (check, stack) pair.

    Stored with source='manual', which always wins over generated rows — so a
    bad generation is one edit away from being permanently overridden.
    """
    from sentinelseo.prompts import kb

    check_id = str(data.get("check_id") or "").strip()
    stack = str(data.get("stack") or "").strip()
    guidance = str(data.get("guidance") or "").strip()
    if not (check_id and stack and guidance):
        raise HTTPException(status_code=400, detail="check_id, stack and guidance required")
    if not kb.store(check_id, stack, guidance, source="manual"):
        raise HTTPException(
            status_code=400,
            detail="Guidance rejected (too short/long, or contains an unsafe command)",
        )
    return {"ok": True}


@router.delete("/api/kb/{entry_id}")
def kb_delete(entry_id: int) -> dict[str, Any]:
    from sentinelseo.prompts import kb

    if not kb.delete(entry_id):
        raise HTTPException(status_code=404, detail="Entry not found")
    return {"ok": True}


@router.get("/api/auth/form/status")
def form_auth_status() -> dict[str, Any]:
    """Whether web-form login credentials are present in the environment.
    Reports that they exist — never their values."""
    from sentinelseo.crawl.form_auth import status

    return status()


@router.get("/api/spelling/status")
def spelling_status(probe: bool = False) -> dict[str, Any]:
    """Which spelling backend is usable. `?probe=true` actually calls it, so the
    UI can show a rate-limited public API honestly instead of a dead toggle."""
    from sentinelseo.enrichment.spelling import backend_available

    return backend_available(probe=probe)


@router.get("/api/backlinks/status")
def backlinks_status() -> dict[str, Any]:
    """Backlink providers, and whether the operator has connected one.

    Scrawly ships no backlink credential: every provider (Majestic / Ahrefs /
    Moz) requires the user's own paid subscription. This reports what's wired so
    the UI can offer a bring-your-own connection instead of a dead toggle.
    """
    from sentinelseo.enrichment.backlinks import providers_status

    return providers_status(_load_settings())


@router.post("/api/backlinks/test")
def backlinks_test(data: dict[str, Any]) -> dict[str, Any]:
    """Verify a user-supplied backlink credential against the live provider."""
    from sentinelseo.enrichment.backlinks import test_provider

    provider = str(data.get("provider", "")).strip().lower()
    return test_provider(provider, _load_settings())


@router.post("/api/serp/preview")
def serp_preview(data: dict[str, Any]) -> dict[str, Any]:
    """Measure title and description text for pixel width and truncation, and flag
    descriptions that are too thin for AI context. No crawl runs here. Accepts
    explicit rows, or a `crawl_id` to pull the snippets from a finished audit."""
    rows_in = data.get("rows")
    if not rows_in and data.get("crawl_id"):
        db = SessionLocal()
        urls = db.query(URL).filter(URL.crawl_id == int(data["crawl_id"])).all()
        db.close()
        rows_in = [
            {"url": u.address, "title": u.title or "", "description": u.meta_desc or ""}
            for u in urls
        ]
    rows = [
        _serp_row(str(r.get("url", "")), str(r.get("title", "")), str(r.get("description", "")))
        for r in (rows_in or [])
    ]
    return {
        "rows": rows,
        "summary": {
            "total": len(rows),
            "title_truncated": sum(1 for r in rows if r["title_truncated"]),
            "desc_truncated": sum(1 for r in rows if r["desc_truncated"]),
            "desc_ai_thin": sum(1 for r in rows if r["desc_ai_thin"]),
        },
    }


@router.post("/api/serp/generate")
def serp_generate(data: dict[str, Any]) -> dict[str, Any]:
    """Read a page and write an SEO- and AI-friendly title + description for it.
    Fetches the URL, extracts its content, and asks the configured AI provider for
    an optimized title and an entity-rich description, then measures the result."""
    from sentinelseo.ai.provider import ai_complete, is_configured

    cfg = api_ai_config()
    if not is_configured(cfg):
        raise HTTPException(status_code=400, detail={
            "code": "ai_unconfigured",
            "message": "Add your AI provider key in Settings to write titles and "
                       "descriptions with AI."})
    url = _normalize_target(str(data.get("url", "")))
    if not url:
        raise HTTPException(status_code=400, detail="A web address is required.")
    try:
        resp = httpx.get(url, timeout=20.0, follow_redirects=True,
                         headers={"User-Agent": "ScrawlyBot/1.0 (+https://scrawly.app)"})
        page = _extract_page_text(resp.text)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(
            status_code=502,
            detail=f"Could not open that page ({type(e).__name__}).") from e
    try:
        raw = ai_complete(cfg, _SERP_GEN_SYSTEM, _serp_gen_prompt(url, page), max_tokens=600)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"AI request failed: {str(e)[:200]}") from e
    parsed = _parse_serp_json(raw)
    if not parsed["title"] and not parsed["description"]:
        raise HTTPException(status_code=502,
                            detail="The AI reply could not be read. Please try again.")
    row = _serp_row(url, parsed["title"], parsed["description"])
    row["ai_generated"] = True
    return row


@router.get("/api/edition")
def get_edition() -> dict[str, Any]:
    """Which edition this app runs as, plus the version for the About screen."""
    return {"edition": edition.current(), "version": _app_version()}


@router.get("/api/update/check")
def check_for_update() -> dict[str, Any]:
    """Ask GitHub Releases whether a newer version exists. Read-only: nothing
    is downloaded until the user confirms through /api/update/download."""
    from sentinelseo import updater

    info = updater.check_for_update()
    if info:
        updater.remember_available(info)
    return {
        "current": updater.current_version(),
        "auto_update": updater.auto_update_enabled(),
        "repo": updater.update_repo(),
        "update": info,
        "pending": updater.available_update() if not info else None,
    }


@router.post("/api/update/download")
def download_update(data: dict[str, Any]) -> dict[str, Any]:
    """Download the release asset for the pending update after explicit confirmation."""
    from sentinelseo import updater

    if not data.get("confirm"):
        raise HTTPException(status_code=400, detail={
            "code": "confirm_required",
            "message": "Confirm the download before fetching an update."})
    info = updater.available_update() or updater.check_for_update()
    if not info:
        raise HTTPException(status_code=404, detail={
            "code": "up_to_date", "message": "You are already on the latest version."})
    try:
        path = updater.download_release_asset(
            info, Path(tempfile.gettempdir()) / "scrawly-updates",
            str(data.get("asset") or "") or None,
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=502, detail={
            "code": "download_failed", "message": str(exc)}) from None
    return {"ok": True, "path": str(path), "version": info.get("version")}


@router.post("/api/feedback")
async def send_feedback(data: dict[str, Any]) -> dict[str, Any]:
    """Forward an in-app improvement note to the maintainer. Relayed server-side so
    the UI never needs cross-origin access, and nothing is sent unless the user
    clicks Send."""
    message = str(data.get("message", "")).strip()[:4000]
    email = str(data.get("email", "")).strip()[:200]
    if not message:
        raise HTTPException(status_code=400, detail={
            "code": "empty", "message": "Please write a note first."})
    payload = {"message": message, "email": email,
               "edition": edition.current(), "version": _app_version()}
    endpoint = edition.feedback_url()
    if not endpoint:
        raise HTTPException(status_code=503, detail={
            "code": "disabled",
            "message": "Feedback is turned off in this build. Set SCRAWLY_FEEDBACK_URL to send notes to your own endpoint."})
    unreachable = HTTPException(status_code=503, detail={
        "code": "unreachable",
        "message": "Could not reach the feedback service. You can email your note instead."})
    try:
        # Long enough for the receiving service to wake from idle, short enough
        # that people get the email / GitHub fallback quickly if it's down.
        async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=15.0)) as client:
            resp = await client.post(endpoint, json=payload)
    except httpx.HTTPError:
        log.warning("feedback.unreachable", url=endpoint)
        raise unreachable from None
    if resp.status_code == 429:
        raise HTTPException(status_code=429, detail={
            "code": "rate", "message": "Thanks! Please wait a little before sending more."})
    if resp.status_code >= 400:
        log.warning("feedback.rejected", status=resp.status_code)
        raise unreachable
    return {"ok": True, "message": "Thanks, your note was sent. We read every one."}
