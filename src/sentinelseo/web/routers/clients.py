"""Clients API routes (moved from api.py, WS2)."""
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from sentinelseo.db.models import (
    URL,
    Client,
    ConfigProfile,
    Crawl,
    Fix,
    Issue,
    Resource,
)
from sentinelseo.db.session import (
    SessionLocal,
)
from sentinelseo.web.core import (
    CRAWL_CONFIG_DEFAULTS,
    _client_public,
    _normalize_target,
    _preset_for,
    _profile_public,
    _same_host,
    _verify_token,
)

router = APIRouter()


@router.get("/api/clients")
def get_clients() -> list[dict[str, Any]]:
    db = SessionLocal()
    # The hidden bucket that owns anonymous public-window audits never appears
    # in the agency client list.
    clients = db.query(Client).filter(Client.is_public.isnot(True)).all()
    res = [_client_public(c) for c in clients]
    db.close()
    return res


@router.get("/api/clients/{client_id}")
def get_client(client_id: int) -> dict[str, Any]:
    db = SessionLocal()
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        db.close()
        raise HTTPException(status_code=404, detail="Client not found")
    res = _client_public(client)
    db.close()
    return res


@router.post("/api/clients")
def add_client(data: dict[str, str]) -> dict[str, Any]:
    db = SessionLocal()
    client = Client(
        name=data["name"],
        base_url=data["base_url"],
        wp_url=(data.get("wp_url") or data.get("base_url") or "").strip() or None,
        wp_connection_key=(data.get("wp_connection_key") or "").strip() or None,
        # Every client reaches its site through some method; URL-only (read-only
        # crawl) is the universal default and works for any tech stack.
        connection_method=(data.get("connection_method") or "url_only").strip(),
    )
    db.add(client)
    db.commit()
    db.refresh(client)
    res = _client_public(client)
    db.close()
    return res


@router.put("/api/clients/{client_id}")
def update_client(client_id: int, data: dict[str, Any]) -> dict[str, Any]:
    db = SessionLocal()
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        db.close()
        raise HTTPException(status_code=404, detail="Client not found")
    if "name" in data and data["name"]:
        client.name = data["name"]
    if "base_url" in data and data["base_url"]:
        client.base_url = data["base_url"]
    if "wp_url" in data:
        client.wp_url = (str(data.get("wp_url") or "")).strip() or None
    # Only overwrite the key when a non-empty value is supplied (blank keeps it).
    if data.get("wp_connection_key"):
        client.wp_connection_key = str(data["wp_connection_key"]).strip()
    if data.get("connection_method"):
        client.connection_method = str(data["connection_method"]).strip()
    if "detected_stack" in data:
        client.detected_stack = data["detected_stack"] or None
    db.commit()
    db.refresh(client)
    res = _client_public(client)
    db.close()
    return res


@router.delete("/api/clients/{client_id}")
def delete_client(client_id: int) -> dict[str, Any]:
    """Remove a client and everything under it (crawls → issues/urls/fixes)."""
    db = SessionLocal()
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        db.close()
        raise HTTPException(status_code=404, detail="Client not found")
    crawl_ids = [c.id for c in db.query(Crawl).filter(Crawl.client_id == client_id)]
    if crawl_ids:
        issue_ids = [
            i.id for i in db.query(Issue).filter(Issue.crawl_id.in_(crawl_ids))
        ]
        if issue_ids:
            db.query(Fix).filter(Fix.issue_id.in_(issue_ids)).delete(
                synchronize_session=False
            )
        db.query(Issue).filter(Issue.crawl_id.in_(crawl_ids)).delete(
            synchronize_session=False
        )
        db.query(Resource).filter(Resource.crawl_id.in_(crawl_ids)).delete(
            synchronize_session=False
        )
        db.query(URL).filter(URL.crawl_id.in_(crawl_ids)).delete(
            synchronize_session=False
        )
        db.query(Crawl).filter(Crawl.id.in_(crawl_ids)).delete(
            synchronize_session=False
        )
    db.delete(client)
    db.commit()
    db.close()
    return {"deleted": client_id, "crawls_removed": len(crawl_ids)}


@router.post("/api/clients/{client_id}/wp-test")
def test_client_connection(client_id: int, data: dict[str, str]) -> dict[str, Any]:
    """Live handshake with a client's Scrawly Connector plugin.

    Tests the values in the request body if provided (so the wizard can verify
    before saving), otherwise the stored connection.
    """
    db = SessionLocal()
    client = db.query(Client).filter(Client.id == client_id).first()
    db.close()
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    stored_url = (client.wp_url or client.base_url or "").strip()
    wp_url = (data.get("wp_url") or stored_url).strip()
    key = (data.get("wp_connection_key") or "").strip()
    # A stored key is only ever sent to the site it was saved for: testing another
    # address needs that site's own key.
    if not key and _same_host(wp_url, stored_url):
        key = (client.wp_connection_key or "").strip()
    if not (wp_url and key):
        return {"connected": False, "detail": "Enter a Site URL and Connection Key."}
    try:
        from sentinelseo.wp.connector import ScrawlyConnectorClient

        conn = ScrawlyConnectorClient(wp_url, key)
        status = conn.status()
        conn.close()
        return {"connected": True, **status}
    except Exception as e:  # noqa: BLE001
        return {"connected": False, "detail": str(e)[:200]}


@router.post("/api/clients/{client_id}/detect")
async def detect_client_stack(client_id: int) -> dict[str, Any]:
    """Fingerprint a client's site and persist the detected stack. The wizard
    calls this on connect so the matching crawl preset is applied automatically."""
    from sentinelseo.detect import detect_stack

    db = SessionLocal()
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        db.close()
        raise HTTPException(status_code=404, detail="Client not found")
    target = _normalize_target(client.wp_url or client.base_url)
    det = await detect_stack(target)
    preset = _preset_for(det.stack, det.subcategory)
    client.detected_stack = det.to_dict()
    db.commit()
    db.close()
    return {"detection": det.to_dict(), "preset": preset}


@router.get("/api/clients/{client_id}/verify-token")
def get_verify_token(client_id: int) -> dict[str, str]:
    """Return the ownership token + the file the user should place at site root."""
    token = _verify_token(client_id)
    return {"token": token, "filename": f"{token}.txt", "path": f"/.well-known/{token}.txt"}


@router.post("/api/clients/{client_id}/verify-file")
async def verify_client_file(client_id: int) -> dict[str, Any]:
    """Confirm site ownership by fetching the token file the user placed at root
    (or a <meta name="scrawly-verify"> tag). Universal — works on any stack.
    On success, marks the client connected via the drop-in file method."""
    db = SessionLocal()
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        db.close()
        raise HTTPException(status_code=404, detail="Client not found")
    base = _normalize_target(client.base_url).rstrip("/")
    token = _verify_token(client_id)
    candidates = [
        f"{base}/.well-known/{token}.txt",
        f"{base}/{token}.txt",
    ]
    found = False
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=12.0) as hc:
            for url in candidates:
                try:
                    r = await hc.get(url)
                    if r.status_code == 200 and token in r.text:
                        found = True
                        break
                except Exception:  # noqa: BLE001 - try the next candidate
                    continue
            if not found:  # fall back to a homepage <meta> tag
                r = await hc.get(base)
                if r.status_code == 200 and token in r.text:
                    found = True
    except Exception as e:  # noqa: BLE001
        db.close()
        return {"verified": False, "detail": str(e)[:200]}

    if found:
        client.connection_method = "connector_file"
        db.commit()
    db.close()
    return {
        "verified": found,
        "detail": "" if found else "Token not found yet. Place the file and retry.",
    }


@router.get("/api/connector/download")
def download_connector() -> Response:
    """Serve the Scrawly Connector plugin zip so users can install it in one click."""

    zip_path = (
        Path(__file__).resolve().parents[1]
        / "wp"
        / "companion_plugin"
        / "dist"
        / "scrawly-connector.zip"
    )
    if not zip_path.exists():
        raise HTTPException(status_code=404, detail="Plugin package not found.")
    return Response(
        content=zip_path.read_bytes(),
        media_type="application/zip",
        headers={
            "Content-Disposition": "attachment; filename=scrawly-connector.zip"
        },
    )


@router.get("/api/profiles")
def get_profiles() -> list[dict[str, Any]]:
    db = SessionLocal()
    rows = db.query(ConfigProfile).order_by(ConfigProfile.id).all()
    res = [_profile_public(p) for p in rows]
    db.close()
    return res


@router.get("/api/presets")
def list_presets() -> dict[str, Any]:
    """Tech-stack preset catalogue (labels + sub-categories) for the config UI."""
    from sentinelseo.crawl.presets import get_presets

    return get_presets()


@router.get("/api/presets/{tech}")
def resolve_preset(tech: str, subcategory: str = "") -> dict[str, Any]:
    """Resolve a (tech, subcategory) choice into crawl-config deltas."""
    from sentinelseo.crawl.presets import resolve

    return resolve(tech, subcategory)


@router.get("/api/detect")
async def detect_endpoint(url: str) -> dict[str, Any]:
    """Fingerprint a URL's tech stack and return the preset Scrawly would apply.
    Read-only reconnaissance used by both the connect wizard and public window."""
    from sentinelseo.detect import detect_stack

    target = _normalize_target(url)
    det = await detect_stack(target)
    preset = _preset_for(det.stack, det.subcategory)
    return {"url": target, "detection": det.to_dict(), "preset": preset}


@router.post("/api/profiles")
def create_profile(data: dict[str, Any]) -> dict[str, Any]:
    name = (data.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Profile name is required.")
    db = SessionLocal()
    prof = ConfigProfile(
        name=name,
        data={**CRAWL_CONFIG_DEFAULTS, **(data.get("data") or {})},
        is_default=False,
        is_preset=False,
    )
    db.add(prof)
    db.commit()
    db.refresh(prof)
    res = _profile_public(prof)
    db.close()
    return res


@router.put("/api/profiles/{profile_id}")
def update_profile(profile_id: int, data: dict[str, Any]) -> dict[str, Any]:
    db = SessionLocal()
    prof = db.query(ConfigProfile).filter(ConfigProfile.id == profile_id).first()
    if not prof:
        db.close()
        raise HTTPException(status_code=404, detail="Profile not found")
    if data.get("name"):
        prof.name = data["name"].strip()
    if isinstance(data.get("data"), dict):
        prof.data = {**CRAWL_CONFIG_DEFAULTS, **prof.data, **data["data"]}
    db.commit()
    db.refresh(prof)
    res = _profile_public(prof)
    db.close()
    return res


@router.post("/api/profiles/{profile_id}/default")
def set_default_profile(profile_id: int) -> dict[str, Any]:
    db = SessionLocal()
    prof = db.query(ConfigProfile).filter(ConfigProfile.id == profile_id).first()
    if not prof:
        db.close()
        raise HTTPException(status_code=404, detail="Profile not found")
    db.query(ConfigProfile).update({ConfigProfile.is_default: False})
    prof.is_default = True
    db.commit()
    db.close()
    return {"id": profile_id, "is_default": True}


@router.delete("/api/profiles/{profile_id}")
def delete_profile(profile_id: int) -> dict[str, Any]:
    db = SessionLocal()
    prof = db.query(ConfigProfile).filter(ConfigProfile.id == profile_id).first()
    if not prof:
        db.close()
        raise HTTPException(status_code=404, detail="Profile not found")
    if prof.is_preset:
        db.close()
        raise HTTPException(status_code=400, detail="Built-in presets cannot be deleted.")
    was_default = prof.is_default
    db.delete(prof)
    # If we removed the default, promote the first remaining profile.
    if was_default:
        nxt = db.query(ConfigProfile).order_by(ConfigProfile.id).first()
        if nxt:
            nxt.is_default = True
    db.commit()
    db.close()
    return {"deleted": profile_id}
