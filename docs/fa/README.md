# اسکراولی شخصی: راهنمای فارسی

اسکراولی شخصی یک خزنده و بررسیکننده فنی سئو و GEO است که کاملاً روی رایانه شما اجرا
میشود. نیازی به حساب کاربری یا ثبتنام نیست و هیچ داده بررسیشده به سرور دیگری ارسال
نمیشود.

## نصب

ویندوز: فایل `install.ps1` را در PowerShell اجرا کنید:

```powershell
.\install.ps1
```

macOS و Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/AmirRezaFarhadi/scrawly-seo-crawler/main/install.sh | bash
```

ساخت از منبع (Python 3.11 یا بالاتر، Node 20):

```bash
git clone https://github.com/AmirRezaFarhadi/scrawly-seo-crawler.git
cd scrawly-seo-crawler
python -m venv .venv
.venv/bin/pip install -e ".[dev,desktop]"
npm --prefix ui ci && npm --prefix ui run build
scrawly
```

در ویندوز از `.venv\Scripts\pip.exe` و `.venv\Scripts\scrawly.exe` استفاده کنید.

## اولین بررسی

1. `scrawly` را اجرا کنید تا موتور محلی و پنجره برنامه باز شود.
2. یک سایت اضافه کنید. اتصال `url_only` برای بررسی فقطخواندنی کافی است.
3. بررسی را شروع کنید. داشبورد نمره سلامت و مهمترین مسائل را نشان میدهد.
4. روی یک مسئله کلیک کنید تا دلیل اهمیت و راهکار آن را ببینید. گزارشها به HTML یا PDF
   قابل خروجیگرفتناند.

## زبان و نمایش

در **تنظیمات → زبان و نمایش** زبان را `فارسی`، `English` یا `خودکار` انتخاب کنید یا
دکمهٔ کره در نوار کنار صفحه را بزنید تا با یک کلیک جابه‌جا شوید. در حالت فارسی چیدمان
راست‌به‌چپ است و قلم Estedad (با پشتوانه Vazirmatn، هر دو داخل برنامه و آفلاین) به کار
می‌رود. اعداد
فارسی، تاریخ جلالی و حالت آفلاین در همان قسمتاند. متنهای فارسی یکسانسازی میشوند
(ی و ک عربی، سه نوع رقم، نیمفاصله و کشیده) تا صفحات تکراری بهدرستی تشخیص داده شوند.
خوانایی فارسی **تقریبی** است و از فرمول انگلیسی Flesch استفاده نمیکند. بررسی املای
آنلاین برای فارسی خاموش است، چون پشتیبانی LanguageTool کافی نیست.

## رابط خط فرمان و CI

دستورهای `scrawly-cli crawl`، `audit-dir`، `audit-wp`، `report`، `diff` و `serve` و
همچنین خروجی SARIF/JUnit و GitHub Action در [`docs/CLI.md`](../CLI.md) توضیح داده
شدهاند.

## دستیارهای هوش مصنوعی (MCP)

تنظیمات Claude Desktop، Claude Code، Cursor و حالت streamable HTTP در
[`docs/MCP.md`](../MCP.md) است. کلید ارائهدهنده هوش مصنوعی هرگز در لاگها یا پاسخ
API نمایش داده نمیشود.

## حالت سرور

برای استفاده از راه دور، [`docs/SERVER.md`](../SERVER.md) را ببینید: ورود با رمز
Argon2، توکنهای bearer، محدودیت نرخ، صف کارها، PostgreSQL و محافظ SSRF. قبل از
انتشار برنامه اندروید حتماً حالت سرور را ایمن کنید.

## بستهها

- ویندوز: [`docs/WINDOWS_BUILD.md`](../WINDOWS_BUILD.md)
- اندروید: [`docs/ANDROID.md`](../ANDROID.md): موتور بررسی روی تلفن اجرا نمیشود؛
  برنامه فقط یک کلاینت برای سرور است.

## ساخت و آزمون

```bash
ruff check src tests scripts
mypy src tests --exclude '\.venv' --follow-imports=skip
pytest tests/ -q
npm --prefix ui run build
python scripts/check_ui_design.py
python scripts/security_scan.py
```
