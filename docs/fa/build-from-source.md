# ساخت از منبع

Python 3.11 یا بالاتر و Node 20 لازماند.

```bash
git clone https://github.com/AmirRezaFarhadi/scrawly-seo-crawler.git
cd scrawly-seo-crawler
python -m venv .venv
.venv/bin/pip install -e ".[dev,desktop]"
npm --prefix ui ci && npm --prefix ui run build
scrawly
```

در ویندوز از `.venv\Scripts\pip.exe` و `.venv\Scripts\scrawly.exe` استفاده کنید.

درگاه کیفیت:

```bash
ruff check src tests scripts
mypy src tests --exclude '\.venv' --follow-imports=skip
pytest tests/
python scripts/check_ui_design.py
python scripts/security_scan.py
```
