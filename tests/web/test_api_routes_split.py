"""WS2 guard: the api.py split kept every existing route identical and api.py
stays small."""
import json
from pathlib import Path

from sentinelseo.web.api import app

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "tests" / "fixtures" / "openapi_baseline.json"


def test_api_py_under_400_lines() -> None:
    api_file = ROOT / "src" / "sentinelseo" / "web" / "api.py"
    assert len(api_file.read_text(encoding="utf-8").splitlines()) < 400


def test_baseline_routes_unchanged() -> None:
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    current = app.openapi()
    for path, item in baseline["paths"].items():
        assert path in current["paths"], f"route path disappeared: {path}"
        assert current["paths"][path] == item, f"route changed: {path}"


def test_routers_package_has_expected_modules() -> None:
    routers = ROOT / "src" / "sentinelseo" / "web" / "routers"
    expected = {
        "clients", "crawls", "settings", "ai", "reports",
        "integrations", "wordpress", "public", "agentic",
    }
    assert {p.stem for p in routers.glob("*.py")} >= expected
