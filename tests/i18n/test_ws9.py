"""WS9: Persian text, RTL UI, i18n API, URL checks and Persian reports."""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sentinelseo.checks.domain_c.checks import (
    check_C12,
    check_C13,
    check_C14,
    check_C15,
)
from sentinelseo.checks.domain_e.checks import check_E04
from sentinelseo.checks.registry import CrawlContext
from sentinelseo.crawl.parser import parse_html
from sentinelseo.db.models import URL, Crawl, Issue
from sentinelseo.db.session import SessionLocal
from sentinelseo.i18n import catalogue, persian
from sentinelseo.net import httpx_kwargs, offline_mode, proxy_environ
from sentinelseo.report.generator import ReportGenerator
from sentinelseo.web.api import app

ROOT = Path(__file__).resolve().parents[2]


def test_persian_normalizer_unifies_letters_digits_zwnj() -> None:
    a = "میشود ١٢۳ کانال"
    b = "می‌شود ۱۲۳ كانال"
    assert persian.normalize_persian(a) == persian.normalize_persian(b)
    assert persian.normalize_persian("abcd 给我们的")  # non-Persian text passes through
    assert persian.is_persian("این یک صفحه فارسی است") is True
    assert persian.is_persian("This is English") is False
    assert persian.persian_content_word_count("این متن آزمایشی است") < persian.persian_word_count(
        "این متن آزمایشی است"
    )
    score = persian.persian_readability("جمله کوتاه است. متن دیگری هم اینجاست.")
    assert score is not None and 0 <= score <= 100
    assert persian.persian_digits(123) == "۱۲۳"


def test_persian_url_normalization_and_checks() -> None:
    a = "https://example.com/فارسی/۱۲۳?x=کتاب"
    b = "https://example.com/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C/123?x=%DA%A9%D8%AA%D8%A7%D8%A8"
    assert persian.normalize_persian_url(a) == persian.normalize_persian_url(b)

    def ctx_for(url: str, canonical: str | None = None) -> CrawlContext:
        html = (
            "<html><head><title>تست</title>"
            + (f'<link rel="canonical" href="{canonical}">' if canonical else "")
            + "</head><body><h1>تست</h1><p>متن</p></body></html>"
        )
        row, _imgs, _sd = parse_html(url, html)
        return CrawlContext(url=url, title=row.title, url_row=row, raw_html=html)

    mixed = ctx_for("https://fa.example/فارسی%20متن")
    assert check_C12(mixed) is not None
    encoded = ctx_for(
        "https://fa.example/%D9%81%D8%A7%D8%B1%D8%B3%DB%8C",
        canonical="https://fa.example/فارسی",
    )
    assert check_C13(encoded) is not None
    ya = ctx_for("https://fa.example/كتاب")
    assert check_C14(ya) is not None
    digits = ctx_for("https://fa.example/صفحه/۱۲۳")
    assert check_C15(digits) is not None
    assert check_C15(encoded) is None


def test_persian_duplicate_and_thin_content_use_normalized_text() -> None:
    body1 = "این متن آزمایشی برای بررسی تکرار است. "
    body2 = "اين متن آزمايشى براى بررسى تكرار است. "  # Arabic ya/kaf, differently encoded
    html1 = f"<html><head><title>صفحه</title></head><body><h1>صفحه</h1><p>{body1 * 5}</p></body></html>"
    html2 = f"<html><head><title>صفحه</title></head><body><h1>صفحه</h1><p>{body2 * 5}</p></body></html>"
    row1, _, _ = parse_html("https://fa.example/a", html1)
    row2, _, _ = parse_html("https://fa.example/b", html2)
    assert row1.content_hash == row2.content_hash
    assert row1.near_dup_cluster == row2.near_dup_cluster

    thin_html = "<html><head><title>کوتاه</title></head><body><h1>کوتاه</h1><p>متن خیلی کوتاه</p></body></html>"
    thin_row, _, _ = parse_html("https://fa.example/thin", thin_html)
    assert thin_row.readability is not None  # Persian approximation, not Flesch
    ctx = CrawlContext(url="https://fa.example/thin", title="کوتاه", url_row=thin_row,
                       raw_html=thin_html)
    finding = check_E04(ctx)
    assert finding is not None and finding.check_id == "E04"


def test_catalogue_and_i18n_api(monkeypatch: pytest.MonkeyPatch) -> None:
    assert catalogue.t("issues.title", "en") == "Issues"
    assert catalogue.t("issues.title", "fa") == "مسائل"
    assert catalogue.resolve_language("fa") == "fa"
    monkeypatch.setenv("LANG", "fa_IR.UTF-8")
    assert catalogue.resolve_language("auto") == "fa"
    assert catalogue.is_rtl("fa") is True
    assert "۱۲۳" in catalogue.format_number(123, "fa", True)
    assert catalogue.network_error_message("auth", "fa") != catalogue.network_error_message("dns", "fa")

    client = TestClient(app)
    try:
        r = client.get("/api/i18n")
        assert r.status_code == 200
        assert set(r.json()) >= {"language", "rtl", "catalogue"}
        r = client.put("/api/i18n", json={"language": "fa", "persian_digits": True,
                                          "jalali_dates": True, "offline_mode": False})
        assert r.status_code == 200
        data = r.json()
        assert data["language"] == "fa" and data["rtl"] is True
        assert data["catalogue"]["settings.language"] == "زبان"
        assert client.put("/api/i18n", json={"language": "xx"}).status_code == 400
    finally:
        client.put("/api/i18n", json={"language": "auto", "persian_digits": False,
                                      "jalali_dates": False})


def _matching_chromium_available() -> bool:
    import json

    import playwright

    descriptor = Path(playwright.__file__).parent / "driver" / "package" / "browsers.json"
    if not descriptor.is_file():
        return False
    try:
        browsers = json.loads(descriptor.read_text(encoding="utf-8"))["browsers"]
        revision = next(str(b["revision"]) for b in browsers if b.get("name") == "chromium")
    except (KeyError, StopIteration, ValueError):
        return False
    roots = [
        Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or Path.home() / ".cache" / "ms-playwright"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright",
    ]
    return any((root / f"chromium-{revision}").is_dir() for root in roots if str(root))


def test_persian_report_html_and_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAWLY_OFFLINE", raising=False)
    db = SessionLocal()
    crawl = Crawl(client_id=1, target_url="https://fa.example/", config={}, url_count=1)
    db.add(crawl)
    db.commit()
    db.refresh(crawl)
    cid = int(crawl.id)
    db.add(URL(crawl_id=cid, address="https://fa.example/", status=200,
               indexable=True, depth=0, word_count=800))
    db.add(Issue(crawl_id=cid, check_id="D01", severity="High", tier="AUTO",
                 affected_url_ids=[], evidence={}, why_it_matters="نداشتن عنوان",
                 recommended_fix="یک عنوان مناسب اضافه کنید."))
    db.commit()
    db.close()
    try:
        html = ReportGenerator().generate_html(cid, language="fa")
        assert '<html lang="fa" dir="rtl">' in html
        assert "گزارش بررسی فنی سئو" in html
        assert "Estedad" in html and "Vazirmatn" in html
        assert "Technical SEO Audit" not in html
        from sentinelseo.report.pdf import html_to_pdf_sync

        if not _matching_chromium_available():
            pytest.skip("matching Playwright Chromium build is not installed locally")
        pdf = html_to_pdf_sync(html)
        assert pdf[:5] == b"%PDF-"
    finally:
        db = SessionLocal()
        db.query(Issue).filter(Issue.crawl_id == cid).delete()
        db.query(URL).filter(URL.crawl_id == cid).delete()
        db.query(Crawl).filter(Crawl.id == cid).delete()
        db.commit()
        db.close()


def test_network_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCRAWLY_OFFLINE", raising=False)
    monkeypatch.delenv("SCRAWLY_PROXY_URL", raising=False)
    assert offline_mode({"offline_mode": False}) is False
    assert offline_mode({"offline_mode": True}) is True
    monkeypatch.setenv("SCRAWLY_OFFLINE", "1")
    assert offline_mode({}) is True
    monkeypatch.delenv("SCRAWLY_OFFLINE", raising=False)
    monkeypatch.setenv("SCRAWLY_PROXY_URL", "http://proxy.test:8080")
    assert httpx_kwargs()["proxy"] == "http://proxy.test:8080"
    assert proxy_environ()["HTTPS_PROXY"] == "http://proxy.test:8080"
    monkeypatch.delenv("SCRAWLY_PROXY_URL", raising=False)


def test_ui_has_rtl_scaffolding() -> None:
    index = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    assert 'dir="ltr"' in index and "scrawly-lang" in index
    assert "data-i18n" in index and "set-language" in index
    assert "/styles/rtl.css" in index
    rtl = (ROOT / "ui" / "styles" / "rtl.css").read_text(encoding="utf-8")
    assert "margin-inline" in rtl and "inset-inline" in rtl and "scaleX(-1)" in rtl
    i18n = (ROOT / "ui" / "src" / "i18n.js").read_text(encoding="utf-8")
    assert "fa:" in i18n and "settings.language" in i18n
    package = (ROOT / "ui" / "package.json").read_text(encoding="utf-8")
    assert "@fontsource-variable/vazirmatn" in package


def test_rtl_does_not_double_reverse_flex_rows() -> None:
    """`direction: rtl` already reverses a flex row.

    Adding `flex-direction: row-reverse` on top of it reverses the order a
    second time, which cancels out and leaves the icon rail on the left in a
    Persian build. The RTL sheet must therefore keep `row` for the horizontal
    rows it mirrors, and must not reintroduce `row-reverse`.
    """
    rtl = (ROOT / "ui" / "styles" / "rtl.css").read_text(encoding="utf-8")
    # Strip block comments first, so the explanatory text is not matched.
    body = re.sub(r"/\*.*?\*/", "", rtl, flags=re.DOTALL)
    assert "row-reverse" not in body, (
        "rtl.css reintroduced flex-direction: row-reverse; the inherited "
        "direction: rtl already reverses these rows"
    )
    assert "[dir=\"rtl\"] .app-container" in rtl


def test_persian_font_is_estedad_first() -> None:
    """Estedad leads the Persian stack; Vazirmatn stays as the fallback."""
    tokens = (ROOT / "ui" / "styles" / "tokens.css").read_text(encoding="utf-8")
    assert "--font-fa:" in tokens
    fa_stack = tokens.split("--font-fa:")[1].split(";")[0]
    assert fa_stack.index("Estedad") < fa_stack.index("Vazirmatn")

    rtl = (ROOT / "ui" / "styles" / "rtl.css").read_text(encoding="utf-8")
    assert "--font-sans: var(--font-fa)" in rtl

    package = (ROOT / "ui" / "package.json").read_text(encoding="utf-8")
    assert "@fontsource-variable/estedad" in package

    main_js = (ROOT / "ui" / "main.js").read_text(encoding="utf-8")
    assert "@fontsource-variable/estedad" in main_js


def test_language_toggle_is_visible_in_the_nav_rail() -> None:
    """Persian must be reachable in one click, not only through Settings."""
    i18n = (ROOT / "ui" / "src" / "i18n.js").read_text(encoding="utf-8")
    assert "export function createLanguageToggle" in i18n

    main_js = (ROOT / "ui" / "main.js").read_text(encoding="utf-8")
    assert "createLanguageToggle" in main_js
    assert ".global-nav" in main_js


def test_persian_catalogue_covers_the_settings_screens() -> None:
    """The settings screens used to render long English paragraphs in Persian."""
    i18n = (ROOT / "ui" / "src" / "i18n.js").read_text(encoding="utf-8")
    for key in ("settings.sub", "settings.ai.hint", "settings.branding.hint",
                "settings.wordpress.hint"):
        assert key in i18n, f"missing Persian catalogue key: {key}"
        # The key must exist in both the English and the Persian catalogue.
        assert i18n.count(f"'{key}'") >= 2, f"{key} is not translated in both catalogues"
