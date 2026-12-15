#!/usr/bin/env python3
"""Capture real UI screenshots in both themes and both languages (WS-UI).

Starts the local engine with a seeded audit, then drives the built interface in
headless Edge (or Chrome). No images are generated or edited by hand.
"""
from __future__ import annotations

import os
import socket
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
BROWSERS = [
    Path(os.environ.get("SCRAWLY_SCREENSHOT_BROWSER", ""))
    if os.environ.get("SCRAWLY_SCREENSHOT_BROWSER") else None,
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _seed(db_path: Path) -> None:
    from sentinelseo.db.migrate import run_migrations
    from sentinelseo.db.models import URL, Client, Crawl, Issue
    from sentinelseo.db.session import engine

    run_migrations(engine)
    from sqlalchemy.orm import Session

    with Session(engine) as db:
        client = Client(name="Example Shop", base_url="https://example.test",
                        connection_method="url_only")
        db.add(client)
        db.flush()
        crawl = Crawl(client_id=client.id, target_url="https://example.test/",
                      config={"max_pages": 50}, url_count=4)
        db.add(crawl)
        db.flush()
        pages = [
            ("https://example.test/", 200, 0, 820, True),
            ("https://example.test/about", 200, 1, 95, True),
            ("https://example.test/products/red-chair?variant=2", 200, 1, 410, True),
            ("https://example.test/missing", 404, 1, 0, False),
        ]
        ids = {}
        for address, status, depth, words, indexable in pages:
            row = URL(crawl_id=crawl.id, address=address, status=status, depth=depth,
                      word_count=words, indexable=indexable, title="Example page")
            db.add(row)
            db.flush()
            ids[address] = row.id
        findings = [
            ("D01", "High", "AUTO", "Add a descriptive title tag.",
             ["https://example.test/about"]),
            ("X01", "High", "AUTO", "Add the missing Product/Offer properties.", []),
            ("C13", "Medium", "AUTO", "Make the canonical byte-for-byte identical.", []),
            ("X08", "High", "FLAG", "Remove the markup or show real reviews.", []),
            ("E04", "Medium", "REVIEW", "Expand the main content.", []),
        ]
        for check, sev, tier, fix, urls in findings:
            db.add(Issue(
                crawl_id=crawl.id, check_id=check, severity=sev, tier=tier,
                affected_url_ids=[ids[u] for u in urls if u in ids], evidence={},
                why_it_matters="This affects how the page is understood.",
                recommended_fix=fix,
            ))
        db.commit()


def _set_language(base: str, language: str) -> None:
    req = urllib.request.Request(
        base + "/api/i18n", method="PUT",
        headers={"Content-Type": "application/json"},
        data=("{\"language\": \"" + language + "\"}").encode(),
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        resp.read()


def _wait_for(base: str) -> None:
    for _ in range(100):
        try:
            with urllib.request.urlopen(base + "/api/edition", timeout=2) as resp:
                if resp.status == 200:
                    return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError("local engine did not start")


def capture() -> list[str]:
    from playwright.sync_api import sync_playwright

    browser_path = next((p for p in BROWSERS if p and p.is_file()), None)
    if browser_path is None:
        raise RuntimeError("No Edge or Chrome executable found for screenshots")

    tmp = Path(tempfile.mkdtemp(prefix="scrawly-shots-"))
    os.environ["SCRAWLY_DB_PATH"] = str(tmp / "shots.db")
    os.environ["SCRAWLY_DATA_DIR"] = str(tmp)
    os.environ["SCRAWLY_AUTO_UPDATE"] = "0"
    _seed(tmp / "shots.db")

    import uvicorn

    from sentinelseo.web.api import app

    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    _wait_for(base)

    shots: list[str] = []
    screens = [
        ("dashboard", '[data-target="view-dashboard"]'),
        ("issues", '[data-target="view-issues"]'),
        ("explorer", '[data-target="view-explorer"]'),
        ("settings", "#nav-btn-settings"),
        ("reports", '[data-target="view-reports"]'),
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=str(browser_path), headless=True)
            for lang in ("en", "fa"):
                _set_language(base, lang)
                print(f"language={lang}", flush=True)
                for theme in ("light", "dark"):
                    print(f"  theme={theme}", flush=True)
                    context = browser.new_context(viewport={"width": 1280, "height": 900},
                                                  device_scale_factor=1,
                                                  color_scheme=theme)
                    context.add_init_script(
                        "localStorage.setItem('scrawly-theme', '" + theme + "');"
                    )
                    page = context.new_page()
                    page.goto(base, wait_until="load", timeout=15000)
                    page.evaluate(
                        "(t) => { localStorage.setItem('scrawly-theme', t);"
                        " document.documentElement.setAttribute('data-theme', t); }",
                        theme,
                    )
                    page.reload(wait_until="load", timeout=15000)
                    page.wait_for_timeout(400)
                    print("    theme state:", page.evaluate(
                        "() => [document.documentElement.getAttribute('data-theme'),"
                        " getComputedStyle(document.body).backgroundColor,"
                        " localStorage.getItem('scrawly-theme')]"
                    ), flush=True)
                    opened = False
                    for label in ("Open Project", "باز کردن پروژه"):
                        try:
                            page.get_by_text(label, exact=True).first.click(timeout=2000)
                            opened = True
                            break
                        except Exception:
                            continue
                    page.wait_for_timeout(500)
                    print(f"    project opened: {opened}", flush=True)
                    for name, selector in screens:
                        print(f"    {name}", flush=True)
                        try:
                            page.locator(selector).first.click(timeout=3000)
                            page.wait_for_timeout(350)
                        except Exception as exc:
                            print(f"      click skipped: {type(exc).__name__}", flush=True)
                        target = OUT / lang / theme / f"{name}.png"
                        target.parent.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(target), full_page=False, timeout=10000)
                        shots.append(str(target.relative_to(ROOT)))
                    context.close()
            browser.close()
    finally:
        server.should_exit = True
    return shots


def main() -> int:
    shots = capture()
    print(f"Captured {len(shots)} screenshots")
    for shot in shots:
        print(shot)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
