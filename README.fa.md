<div dir="rtl" align="right">

<p align="center">
  <img src="assets/icons/scrawly.png" width="112" height="112" alt="لوگوی اسکراولی شخصی">
</p>

<h1 align="center">اسکراولی شخصی: خزنده و ابزار بررسی فنی سئو، رایگان و متن‌باز</h1>

<p align="center">
  <a href="README.md"><b>English</b></a> · <a href="docs/INSTALL.md">نصب</a> · <a href="#مستندات">مستندات</a>
</p>

[English](README.md) · **فارسی**

**اسکراولی شخصی** یک خزنده و ابزار بررسی فنی سئو است که رایگان و متن‌باز است. روی رایانه
شما اجرا می‌شود، به حساب کاربری نیاز ندارد و هر صفحه را برای ۲۶۴ مورد فنی سئو، GEO
(بهینه‌سازی برای موتورهای مولد) و وب عامل‌محور بررسی می‌کند. رابط کاربری دو زبانه است:
انگلیسی و فارسی، با چیدمان راست‌به‌چپ، ارقام فارسی، تاریخ جلالی و یکسان‌سازی متن فارسی.
برای سایت‌های وردپرسی می‌تواند اصلاح‌های امن و برگشت‌پذیر هم اعمال کند.

اسکراولی شخصی یک انشعاب شخصی از [Scrawly](https://github.com/IliasSami/scrawly-seo-crawler)
ساخته [Ilias Sami](https://github.com/IliasSami) است که توسط امیررضا فرهادی نگهداری می‌شود
و با مجوز MIT منتشر شده است. تغییرات این انشعاب در [UPSTREAM.md](UPSTREAM.md) آمده است.

> **در یک جمله:** یک برنامه رومیزی رایگان که هر سایتی را برای مشکلات فنی مؤثر بر رتبه
> گوگل و دیده‌شدن در جست‌وجوی هوش مصنوعی بررسی می‌کند، بدون حساب کاربری و بدون سقف صفحه.

<p align="center">
  <img src="site/images/scrawly-free-seo-crawler-built-for-google-and-ai-search-hero.png" width="900" alt="اسکراولی شخصی">
</p>

<!--
## دانلود

فایلی را انتخاب کنید که به رایانه شما می‌خورد. همه فایل‌ها در
[آخرین Release](https://github.com/AmirRezaFarhadi/scrawly-seo-crawler/releases/latest) هستند.

| فایل | برای چه کسی | توضیح |
|---|---|---|
| `Scrawly-Personal-Setup-1.1.0.exe` | کاربران ویندوز که نصب معمولی می‌خواهند | میان‌بر منوی شروع و دسکتاپ می‌سازد. امضا نشده است، پس SmartScreen ممکن است هشدار دهد. |
| `Scrawly-Personal-1.1.0-windows-portable.zip` | کاربران ویندوز که نصب نمی‌خواهند | از حالت فشرده خارج کنید و `Scrawly.exe` را اجرا کنید. مناسب فلش یا رایانه محدود. |
| `Scrawly-Personal-1.1.0.apk` | کاربران اندروید | فقط یک کلاینت است. به سروری وصل می‌شود که اسکراولی را در حالت سرور اجرا می‌کند؛ موتور بررسی روی تلفن اجرا نمی‌شود. |

هر Release فایل `SHA256SUMS.txt` را هم دارد. پیش از اجرا هش را بررسی کنید:
`Get-FileHash .\Scrawly-Personal-Setup-1.1.0.exe -Algorithm SHA256` در ویندوز، یا
`sha256sum` در لینوکس و مک.

> برنامه اندروید فقط یک کلاینت است. وارد سروری می‌شود که اسکراولی را در حالت سرور اجرا
> می‌کند، بررسی را در صف می‌گذارد و نمره سلامت و مسائل را نشان می‌دهد. روی تلفن خزش
> نمی‌کند. پیش از نصب [docs/fa/server-android.md](docs/fa/server-android.md) را بخوانید.

اگر مرحله ساخت یا کلید امضا موجود نبود، در یادداشت‌های Release گفته می‌شود. APK امضاشده با
کلید debug امضای رسمی ندارد.
-->

## وضعیت نصب

فایل نصب ویندوز، نسخه قابل حمل و APK اندروید تا زمان بررسی دسترسی GitHub Actions موقتاً
نمایش داده نمی‌شوند. در حال حاضر هیچ build رسمی برای دانلود منتشر نشده است.

راهنمای فعلی نصب و ساخت از سورس در [docs/INSTALL.md](docs/INSTALL.md) قرار دارد.

## اسکراولی شخصی چه چیزهایی را بررسی می‌کند

اسکراولی شخصی **۲۶۴ بررسی** را در ۲۳ دسته اجرا می‌کند و هر کدام روی داده واقعی صفحه یا
سایت پیاده‌سازی شده است. هر یافته می‌گوید چرا مهم است، چطور رفع می‌شود و کدام صفحات را
تحت تأثیر قرار می‌دهد.

| دسته | نمونه‌ها |
|---|---|
| **خزش‌پذیری و ایندکس‌پذیری** | قوانین robots.txt، متای robots و `X-Robots-Tag`، تعارض noindex، صفحات یتیم، عمق خزش |
| **کدهای پاسخ و ریدایرکت** | صفحات 4xx و 5xx، زنجیره و حلقه ریدایرکت، ریدایرکت موقت و دائمی |
| **عنوان، متا و سرتیترها** | عنوان گم‌شده، تکراری، بلند یا کوتاه؛ برش بر اساس عرض پیکسل؛ توضیح متای کم‌محتوا برای هوش مصنوعی؛ H1 و ترتیب سرتیترها |
| **canonical** | canonical گم‌شده، متعارض، بین‌دامنه یا غیرقابل‌ایندکس |
| **کیفیت محتوا** | محتوای کم‌حجم و تکراری، نزدیک‌به‌تکراری، خوانایی |
| **داده ساخت‌یافته** | JSON-LD، Microdata و RDFa، با اعتبارسنجی schema و بررسی ویژگی‌های نتیجه غنی |
| **لینک‌های داخلی و معماری** | گراف لینک، PageRank داخلی («اعتبار»)، لینک‌های شکسته، انکرهای عمومی |
| **لینک‌های خارجی** | لینک خارجی شکسته، ریدایرکت‌شونده، ناامن، تشخیص تبلیغ و همکاری، لیست سیاه اختیاری دامنه‌های اسپم |
| **تصاویر و رسانه** | alt گم‌شده، تصویر بیش از حد بزرگ یا کوچک، تصویر شکسته، نبود تصویر در sitemap |
| **عملکرد و Core Web Vitals** | داده آزمایشگاهی و میدانی PageSpeed Insights (CrUX)، TTFB، وزن صفحه |
| **آمادگی برای جست‌وجوی هوش مصنوعی (GEO)** | کدام خزنده‌های هوش مصنوعی را مجاز یا مسدود می‌کنید، `llms.txt`، آمادگی برای استناد |
| **وب عامل‌محور** | چقدر عامل‌های هوش مصنوعی می‌توانند سایت شما را بخوانند و استفاده کنند |
| **فروشگاهی** | schema محصول، قیمت و موجودی، breadcrumb، نشانه‌گذاری بررسی، تنوع‌ها |
| **و بیشتر** | hreflang، sitemap XML، امنیت و TLS، موبایل، رندر جاوااسکریپت، صفحه‌بندی، وردپرس |

فهرست کامل با شدت و سطح اصلاح هر بررسی در [docs/CHECK_MANIFEST.yaml](docs/CHECK_MANIFEST.yaml)
است (۲۶۴ بررسی، هیچ موردی به تعویق نیفتاده است).

## زبان‌ها و تم‌ها

رابط کاربری دو زبانه است. در **تنظیمات، زبان و نمایش** زبان را انگلیسی یا فارسی انتخاب
کنید. فارسی کل چیدمان را راست‌به‌چپ می‌کند، در صورت فعال بودن ارقام فارسی و تاریخ جلالی
را به کار می‌برد و متن فارسی را یکسان‌سازی می‌کند (ی و ک عربی، سه نوع رقم، نیم‌فاصله،
کشیده) تا صفحات تکراری درست تشخیص داده شوند. تصاویر همان صفحه‌ها در هر دو زبان و هر دو
تم در `docs/screenshots/<زبان>/<تم>/` است.

## تصاویر

تصاویر واقعی برنامه در حال اجرا، با Playwright در تم روشن و تیره گرفته شده‌اند.

### فارسی، تم روشن

| داشبورد | مسائل | کاوشگر | گزارش‌ها | تنظیمات |
|---|---|---|---|---|
| ![داشبورد](docs/screenshots/fa/light/dashboard.png) | ![مسائل](docs/screenshots/fa/light/issues.png) | ![کاوشگر](docs/screenshots/fa/light/explorer.png) | ![گزارش‌ها](docs/screenshots/fa/light/reports.png) | ![تنظیمات](docs/screenshots/fa/light/settings.png) |

### فارسی، تم تیره

| داشبورد | مسائل | کاوشگر | گزارش‌ها | تنظیمات |
|---|---|---|---|---|
| ![داشبورد](docs/screenshots/fa/dark/dashboard.png) | ![مسائل](docs/screenshots/fa/dark/issues.png) | ![کاوشگر](docs/screenshots/fa/dark/explorer.png) | ![گزارش‌ها](docs/screenshots/fa/dark/reports.png) | ![تنظیمات](docs/screenshots/fa/dark/settings.png) |

### English, light theme

| Dashboard | Issues | Explorer | Reports | Settings |
|---|---|---|---|---|
| ![Dashboard](docs/screenshots/en/light/dashboard.png) | ![Issues](docs/screenshots/en/light/issues.png) | ![Explorer](docs/screenshots/en/light/explorer.png) | ![Reports](docs/screenshots/en/light/reports.png) | ![Settings](docs/screenshots/en/light/settings.png) |

### English, dark theme

| Dashboard | Issues | Explorer | Reports | Settings |
|---|---|---|---|---|
| ![Dashboard](docs/screenshots/en/dark/dashboard.png) | ![Issues](docs/screenshots/en/dark/issues.png) | ![Explorer](docs/screenshots/en/dark/explorer.png) | ![Reports](docs/screenshots/en/dark/reports.png) | ![Settings](docs/screenshots/en/dark/settings.png) |

## چه چیزهایی همراه است

رندر جاوااسکریپت، استخراج سفارشی، پروفایل‌های خزش ذخیره‌شده، گراف سه‌بعدی سایت و درخت
عمق، مقایسه دو خزش، بررسی‌های زمان‌بندی‌شده با هشدار پس‌رفت، داده Google Search Console و
GA4، گزارش‌های HTML و PDF با برند، نویسنده هوش مصنوعی برای عنوان و توضیح متا (با کلید
خودتان) و سرور MCP تا دستیارهای هوش مصنوعی با بررسی‌های شما کار کنند
([docs/fa/mcp.md](docs/fa/mcp.md)).

## GEO و AEO: بررسی برای جست‌وجوی هوش مصنوعی

- **دسترسی خزنده‌های هوش مصنوعی:** کدام ربات‌ها (GPTBot، ClaudeBot، PerplexityBot،
  Google-Extended، OAI-SearchBot و دیگران) را robots.txt و فایروال شما مجاز یا مسدود می‌کنند.
- **`llms.txt`:** آیا فهرست راهنمای منظمی برای سیستم‌های هوش مصنوعی منتشر می‌کنید و کیفیت آن.
- **متا به‌عنوان بافت هوش مصنوعی:** توضیح‌های خیلی کم‌محتوا را علامت می‌زند و می‌تواند
  توضیحی غنی از محتوای همان صفحه پیشنهاد دهد.
- **موجودیت‌ها و داده ساخت‌یافته:** schema و موجودیت‌های نام‌دار که به موتور جست‌وجو و
  هوش مصنوعی کمک می‌کنند بفهمند صفحه درباره چیست.

## اصلاح امن مسائل وردپرس

با اتصال سایت وردپرسی از طریق افزونه سبک **Scrawly Connector**، اسکراولی شخصی می‌تواند
عنوان، توضیح متا، canonical و ریدایرکت‌ها را برای شما اصلاح کند:

- **پیش از هر تغییر نسخه پشتیبان برای بازگشت ذخیره می‌شود** و هر اصلاح قابل بازگشت است؛
- تغییرات روی سایت زنده همیشه **اول تأیید شما را می‌خواهند**؛
- مسائل پرخطر **هرگز خودکار اعمال نمی‌شوند** و برای بازبینی انسانی علامت می‌خورند.

[docs/WORDPRESS_CONNECTOR.md](docs/WORDPRESS_CONNECTOR.md) را ببینید. هر سایت دیگری
(Shopify، Wix، Webflow، Next.js، سفارشی) بررسی کامل فقط‌خواندنی می‌گیرد.

## حریم خصوصی

اسکراولی شخصی حساب کاربری و آمارگیری ندارد. خزش‌ها، یافته‌ها و گزارش‌ها فقط روی رایانه
شما ذخیره می‌شوند. برنامه به سایت‌هایی که خودتان برای بررسی انتخاب می‌کنید، به GitHub
Releases وقتی به‌روزرسانی بخواهید (به‌روزرسانی خودکار پیش‌فرض خاموش است)، به سرویس‌هایی
که تنظیم می‌کنید (PageSpeed Insights، Search Console، ارائه‌دهنده هوش مصنوعی) و به
سرویس بازخوردی که تنظیم می‌کنید وصل می‌شود. گزارش مسائل امنیتی در [SECURITY.fa.md](SECURITY.fa.md).

## اندروید، صادقانه

موتور بررسی (Python، Playwright، lxml) **روی تلفن اجرا نمی‌شود**. پروژه اندروید در
[`mobile/`](mobile/) یک کلاینت Capacitor است که با توکن bearer به اسکراولی در حالت سرور
([docs/fa/server-android.md](docs/fa/server-android.md)) وصل می‌شود: وارد شوید، خزش را
شروع کنید، نمره سلامت و فهرست مسائل را ببینید و خلاصه تلگرام بفرستید. این برنامه جایی
منتشر نشده و ساخت CI فقط با رازها امضا می‌کند. پیش از توزیع، حالت سرور باید کامل و ایمن شود.

## مستندات

صفحه‌های انگلیسی و فارسی در `docs/en` و `docs/fa` با نام‌های یکسان هستند.

- [docs/fa/install.md](docs/fa/install.md): دانلود و نصب در ویندوز و اندروید
- [docs/fa/first-audit.md](docs/fa/first-audit.md): اولین بررسی
- [docs/fa/ai-setup.md](docs/fa/ai-setup.md): تنظیم هوش مصنوعی و انتخاب مدل
- [docs/fa/mcp.md](docs/fa/mcp.md): سرور MCP
- [docs/fa/cli-action.md](docs/fa/cli-action.md): خط فرمان و GitHub Action
- [docs/fa/static-wordpress.md](docs/fa/static-wordpress.md): حالت پوشه ثابت و وردپرس
- [docs/fa/server-android.md](docs/fa/server-android.md): حالت سرور و اندروید
- [docs/fa/build-from-source.md](docs/fa/build-from-source.md): ساخت از منبع
- [docs/fa/troubleshooting.md](docs/fa/troubleshooting.md): رفع مشکل
- [docs/fa/faq.md](docs/fa/faq.md): پرسش‌های رایج
- [docs/fa/README.md](docs/fa/README.md): راهنمای فارسی
- [UPSTREAM.md](UPSTREAM.md): ریشه این انشعاب و روش به‌روزرسانی از بالادست
- [docs/DESKTOP.md](docs/DESKTOP.md): نصب، به‌روزرسانی، یادداشت‌های لینوکس و رفع مشکل
- [docs/WORDPRESS_CONNECTOR.md](docs/WORDPRESS_CONNECTOR.md): افزونه اصلاح وردپرس
- [docs/MCP.md](docs/MCP.md): استفاده از بررسی‌ها در دستیارهای هوش مصنوعی (MCP)
- [docs/CLI.md](docs/CLI.md): دستورهای ترمینال، baseline و GitHub Action
- [docs/WINDOWS_BUILD.md](docs/WINDOWS_BUILD.md): نصب‌کننده ویندوز و حالت‌های مرورگر
- [docs/I18N.md](docs/I18N.md): فارسی، راست‌به‌چپ، حالت آفلاین و پروکسی
- [docs/SERVER.md](docs/SERVER.md): حالت سرور از راه دور، توکن‌ها و محافظ SSRF
- [docs/ANDROID.md](docs/ANDROID.md): کلاینت Capacitor و محدودیت‌هایش
- [docs/SEO_FEATURES.md](docs/SEO_FEATURES.md): عمق GSC، مهاجرت، schema، فروشگاهی
- [docs/CHECK_MANIFEST.yaml](docs/CHECK_MANIFEST.yaml): فهرست کامل بررسی‌ها
- [CHANGELOG.fa.md](CHANGELOG.fa.md): تغییرات هر نسخه

## مشارکت و بازخورد

- **در GitHub:** [مسئله باز کنید](https://github.com/AmirRezaFarhadi/scrawly-seo-crawler/issues)
  یا درخواست تغییر بفرستید. [CONTRIBUTING.fa.md](CONTRIBUTING.fa.md) و
  [CONTRIBUTING.md](CONTRIBUTING.md) را ببینید.
- **سرویس بازخورد:** پیش‌فرض خاموش است. `SCRAWLY_FEEDBACK_URL` را تنظیم کنید تا دکمه
  بازخورد درون برنامه به سرویس خودتان برود.

## مجوز و اعتبارها

اسکراولی شخصی با [مجوز MIT](LICENSE) منتشر شده است. حق نسخه‌برداری (c) 2026 امیررضا
فرهادی و Ilias Sami. اسکراولی اصلی ساخته [Ilias Sami](https://github.com/IliasSami) است.
اگر از اسکراولی شخصی در پژوهش یا نوشته استفاده می‌کنید، [CITATION.cff](CITATION.cff) را ببینید.

</div>
