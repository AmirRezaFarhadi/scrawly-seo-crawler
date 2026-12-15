"""Reports API routes (moved from api.py, WS2)."""
from dotenv import load_dotenv

load_dotenv()  # pick up .env (PSI key, GSC creds, WP fix credentials)
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, Response

from sentinelseo.db.models import (
    Client,
    Crawl,
)
from sentinelseo.db.session import (
    SessionLocal,
)
from sentinelseo.web.core import (
    _attachment_header,
    _report_unavailable_page,
    log,
)

router = APIRouter()


@router.get("/api/report/{crawl_id}", response_class=HTMLResponse)
def get_report(crawl_id: int) -> HTMLResponse:
    from sentinelseo.report.generator import ReportGenerator
    db = SessionLocal()
    exists = db.query(Crawl).filter(Crawl.id == crawl_id).first() is not None
    db.close()
    if not exists:
        return _report_unavailable_page()
    try:
        generator = ReportGenerator()
        return generator.generate_html(crawl_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/api/report/{crawl_id}/pdf")
async def get_report_pdf(crawl_id: int) -> Response:
    """The same audit report as a downloadable PDF. Rendered from the report HTML
    with the crawler's own Chromium (already installed), so it looks identical to
    the on-screen report. The desktop app saves this via a native file dialog; a
    browser downloads it directly."""
    from urllib.parse import urlparse

    from sentinelseo.report.generator import ReportGenerator
    db = SessionLocal()
    crawl = db.query(Crawl).filter(Crawl.id == crawl_id).first()
    host = ""
    if crawl:
        client = db.query(Client).filter(Client.id == crawl.client_id).first()
        target = crawl.target_url or (client.base_url if client else "") or ""
        try:
            host = (urlparse(target).hostname or "").replace("www.", "")
        except Exception:
            host = ""
    db.close()
    if not crawl:
        raise HTTPException(status_code=404, detail=f"Crawl {crawl_id} not found.")
    try:
        html = ReportGenerator().generate_html(crawl_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    try:
        from sentinelseo.report.pdf import html_to_pdf

        pdf = await html_to_pdf(html)
    except Exception as e:  # noqa: BLE001
        log.warning("report.pdf_failed", crawl_id=crawl_id, error=str(e)[:500])
        raise HTTPException(
            status_code=500,
            detail="Could not create the PDF right now. Check your internet connection "
                   "(the first PDF may need to download a component) and try again.") from e
    fname = f"scrawly-report-{host or crawl_id}.pdf"
    return Response(
        content=pdf, media_type="application/pdf",
        headers={"Content-Disposition": _attachment_header(fname)})
