# مشارکت

پیش از ارسال تغییر، لطفاً موارد زیر را رعایت کنید:

- یک مسئله کوچک را انتخاب کنید و آن را شرح دهید.
- کد، آزمون و مستندات انگلیسی و فارسی را همراستا نگه دارید.
- هیچ کلید، نشانه دسترسی یا فایل باینری را به مخزن اضافه نکنید.
- بررسیها خالصاند و نباید شبکه، دیسک یا پایگاه داده را تغییر دهند.

درگاه کیفیت:

```bash
ruff check src tests scripts
mypy src tests --exclude '\.venv' --follow-imports=skip
pytest tests/
npm --prefix ui run build
python scripts/check_ui_design.py
python scripts/security_scan.py
```
