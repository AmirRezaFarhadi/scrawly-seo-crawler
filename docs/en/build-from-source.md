# Build from source

Python 3.11+ and Node 20 are required.

```bash
git clone https://github.com/AmirRezaFarhadi/scrawly-seo-crawler.git
cd scrawly-seo-crawler
python -m venv .venv
.venv/bin/pip install -e ".[dev,desktop]"
npm --prefix ui ci && npm --prefix ui run build
scrawly
```

Quality gate:

```bash
ruff check src tests scripts
mypy src tests --exclude '\.venv' --follow-imports=skip
pytest tests/
python scripts/check_ui_design.py
python scripts/security_scan.py
```
