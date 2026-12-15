"""Integrations API routes (moved from api.py, WS2)."""
import html
from typing import Any

from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

router = APIRouter()


@router.get("/api/oauth/google/start")
def oauth_google_start() -> dict[str, Any]:
    """Return the Google consent URL (GSC + GA4 in one grant)."""
    from sentinelseo.enrichment import google_oauth

    if not google_oauth.client_configured():
        raise HTTPException(
            status_code=400,
            detail="No Google OAuth client configured. Place the Cloud Console client "
                   "JSON at secrets/google_oauth_client.json (or set "
                   "SCRAWLY_GOOGLE_OAUTH_CLIENT).",
        )
    try:
        return {"auth_url": google_oauth.auth_url(), "redirect_uri": google_oauth.redirect_uri()}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"OAuth start failed: {str(e)[:200]}") from e


@router.get("/api/oauth/google/callback")
def oauth_google_callback(code: str = "", state: str = "", error: str = "") -> HTMLResponse:
    """Google redirects here. Exchange the code, then tell the user to go back."""
    from sentinelseo.enrichment import google_oauth

    def _page(title: str, msg: str, ok: bool) -> HTMLResponse:
        # `title` is always a static literal; `msg` may contain HTML we build, but
        # any value derived from query params is html.escape()d at the call site.
        # A strict CSP is the belt-and-braces guard: no scripts can run here.
        body = f"""<!doctype html><meta charset="utf-8"><title>{title}</title>
        <body style="font:15px system-ui;background:#0b1220;color:#e5e7eb;display:grid;
                     place-items:center;min-height:100vh;margin:0">
          <div style="max-width:560px;padding:28px;background:#111827;
                      border:1px solid #1f2937;border-radius:14px">
            <div style="font-size:40px;text-align:center">{'✅' if ok else '⚠️'}</div>
            <h2 style="margin:10px 0 6px;text-align:center">{title}</h2>
            <div style="color:#9ca3af;line-height:1.6">{msg}</div>
            <p style="color:#6b7280;font-size:13px;text-align:center;margin-top:18px">
              You can close this tab and return to Scrawly.</p>
          </div></body>"""
        return HTMLResponse(body, headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
            "X-Content-Type-Options": "nosniff",
        })

    if error:
        # access_denied on an unverified app almost always means the consent
        # screen is in Testing mode and this Google account isn't a test user —
        # a Cloud Console setting, not a broken integration. Say so.
        if "access_denied" in error:
            return _page("Google blocked the connection", """
              <p><b>Error 403: access_denied</b> — your OAuth consent screen is in
              <b>Testing</b> mode and this Google account isn't an approved tester.
              Nothing is wrong with Scrawly; this is a Cloud Console setting.</p>
              <p style="margin-top:12px"><b>Fix it one of two ways:</b></p>
              <ol style="margin:8px 0 0 18px;padding:0">
                <li style="margin-bottom:10px"><b>Add yourself as a tester</b> —
                  APIs &amp; Services → OAuth consent screen → <b>Test users</b> →
                  <b>+ ADD USERS</b> → your email → Save.
                  <br><span style="color:#f59e0b">Note: in Testing mode Google expires
                  refresh tokens after 7 days, so you'll reconnect weekly.</span></li>
                <li><b>Publish the app</b> (recommended for self-hosting) —
                  OAuth consent screen → <b>Publishing status</b> → <b>PUBLISH APP</b>.
                  You'll see a one-time "Google hasn't verified this app" warning
                  (Advanced → Go to Scrawly); tokens then don't expire. These scopes
                  are read-only and don't require Google's verification review.</li>
              </ol>""", False)
        # error/code/state are attacker-controllable query params reflected into
        # HTML — escape every dynamic value to prevent reflected XSS.
        return _page("Connection cancelled", f"Google returned: <code>{html.escape(error)}</code>", False)
    if not code:
        return _page("Missing code", "Google didn't return an authorization code.", False)
    try:
        google_oauth.exchange_code(code, state)
        return _page("Google connected", "Search Console and Analytics are now available in Scrawly.", True)
    except Exception as e:  # noqa: BLE001
        return _page("Connection failed", html.escape(str(e)[:300]), False)


@router.get("/api/oauth/google/status")
def oauth_google_status() -> dict[str, Any]:
    from sentinelseo.enrichment import google_oauth

    return google_oauth.status()


@router.post("/api/oauth/google/disconnect")
def oauth_google_disconnect() -> dict[str, Any]:
    from sentinelseo.enrichment import google_oauth

    return google_oauth.disconnect()


@router.get("/api/google/properties")
def google_properties() -> dict[str, Any]:
    """GSC sites + GA4 properties the connected Google account can read."""
    from sentinelseo.enrichment import google_oauth

    return {
        "gsc_sites": google_oauth.list_gsc_sites(),
        "ga4_properties": google_oauth.list_ga4_properties(),
    }
