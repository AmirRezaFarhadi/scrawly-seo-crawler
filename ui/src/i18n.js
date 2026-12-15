// WS9: frontend i18n. Strings live in this catalogue, not in components.
// `data-i18n` attributes are translated on boot and after language changes.
const CATALOGUES = {
  en: {
    'app.name': 'Scrawly Personal',
    'nav.projects': 'Projects', 'nav.config': 'Configuration', 'nav.settings': 'Settings',
    'nav.public': 'Public audit', 'nav.dashboard': 'Dashboard', 'nav.issues': 'Issues',
    'nav.sites': 'Sites', 'nav.explorer': 'Explorer', 'nav.graph': 'Graph',
    'settings.title': 'Settings', 'settings.language': 'Language',
    'settings.language.auto': 'Auto (system)', 'settings.language.en': 'English',
    'settings.language.fa': 'فارسی', 'settings.persian_digits': 'Persian digits',
    'settings.jalali_dates': 'Jalali dates', 'settings.offline': 'Offline mode',
    'settings.proxy': 'Proxy URL', 'settings.display': 'Language and display',
    'settings.display.hint': 'Persian is a first-class language. URLs and numbers keep their Latin direction.',
    'settings.save': 'Save language settings', 'settings.saved': 'Language settings saved.',
    'settings.sub': 'App-wide connections, keys and report branding. Crawl behavior - depth, rendering, URL rules, extraction - lives in',
    'settings.config_profiles': 'Configuration profiles',
    'settings.ai': 'AI provider',
    'settings.ai.hint': 'Powers AI fix suggestions and the floating audit analyst. Bring your own key - any Anthropic or OpenAI-compatible endpoint (OpenAI, DeepSeek, OpenRouter, GLM, Nara, custom...). Your key is stored on this computer and never shown here.',
    'settings.branding': 'Report branding',
    'settings.branding.hint': 'White-label the exported Technical SEO Audit report with your own identity. Applied to every report you generate.',
    'settings.wordpress': 'WordPress connections',
    'settings.wordpress.hint': 'Each client connects its own WordPress site through the setup wizard, enabling guarded auto-fixes.',
    'settings.api_key': 'API key',
    'settings.api_key.help': 'Stored on this computer. Leave blank to keep the saved key when re-saving other fields.',
    'issues.title': 'Issues', 'issues.why': 'Why it matters', 'issues.fix': 'Recommended fix',
    'issues.critical': 'Critical', 'issues.high': 'High', 'issues.medium': 'Medium',
    'issues.low': 'Low', 'issues.info': 'Info',
    'readability.approx': 'approximate', 'readability.flesch': 'Flesch',
    'action.start': 'Start audit', 'action.cancel': 'Cancel', 'action.save': 'Save',
    'network.offline': 'The local engine is offline. Start Scrawly and try again.',
    'spelling.persian': 'Hosted spelling is off for Persian.',
  },
  fa: {
    'app.name': 'اسکراولی شخصی',
    'nav.projects': 'پروژهها', 'nav.config': 'پیکربندی', 'nav.settings': 'تنظیمات',
    'nav.public': 'بررسی عمومی', 'nav.dashboard': 'داشبورد', 'nav.issues': 'مسائل',
    'nav.sites': 'سایتها', 'nav.explorer': 'کاوشگر', 'nav.graph': 'نمودار',
    'settings.title': 'تنظیمات', 'settings.language': 'زبان',
    'settings.language.auto': 'خودکار (سیستم)', 'settings.language.en': 'English',
    'settings.language.fa': 'فارسی', 'settings.persian_digits': 'اعداد فارسی',
    'settings.jalali_dates': 'تاریخ جلالی', 'settings.offline': 'حالت آفلاین',
    'settings.proxy': 'نشانی پروکسی', 'settings.display': 'زبان و نمایش',
    'settings.display.hint': 'فارسی یک زبان کاملاً پشتیبانی‌شده است. نشانیها و اعداد جهت لاتین خود را حفظ میکنند.',
    'settings.save': 'ذخیره تنظیمات زبان', 'settings.saved': 'تنظیمات زبان ذخیره شد.',
    'settings.sub': 'اتصالات، کلیدها و برندینگ گزارش در سطح برنامه. تنظیمات خزیدن (عمق، رندر، قواعد نشانی و استخراج) در',
    'settings.config_profiles': 'پروفایلهای پیکربندی',
    'settings.ai': 'ارائه‌دهنده هوش مصنوعی',
    'settings.ai.hint': 'پیشنهادهای اصلاح و تحلیلگر شناور هوش مصنوعی را فعال میکند. کلید خودتان را وارد کنید: هر سرویس Anthropic یا سازگار با OpenAI (OpenAI، DeepSeek، OpenRouter، GLM، Nara یا سرویس دلخواه). کلید روی همین رایانه ذخیره میشود و هرگز اینجا نمایش داده نمیشود.',
    'settings.branding': 'برندینگ گزارش',
    'settings.branding.hint': 'گزارش «ممیزی سئوی فنی» را با هویت خودتان برچسب بزنید. روی همه گزارشهایی که میسازید اعمال میشود.',
    'settings.wordpress': 'اتصال‌های وردپرس',
    'settings.wordpress.hint': 'هر سایت، وردپرس خودش را از طریق راهنمای راهاندازی متصل میکند و همین اصلاحهای محافظه‌کارانه را فعال میکند.',
    'settings.api_key': 'کلید API',
    'settings.api_key.help': 'روی همین رایانه ذخیره میشود. اگر میخواهید کلید ذخیره‌شده حفظ شود، این کادر را خالی بگذارید.',
    'issues.title': 'مسائل', 'issues.why': 'چرا مهم است', 'issues.fix': 'راهکار پیشنهادی',
    'issues.critical': 'بحرانی', 'issues.high': 'بالا', 'issues.medium': 'متوسط',
    'issues.low': 'کم', 'issues.info': 'اطلاعات',
    'readability.approx': 'تقریبی', 'readability.flesch': 'فلش',
    'action.start': 'شروع بررسی', 'action.cancel': 'لغو', 'action.save': 'ذخیره',
    'network.offline': 'موتور محلی دردسترس نیست. اسکراولی را اجرا کنید و دوباره تلاش کنید.',
    'spelling.persian': 'بررسی املای آنلاین برای فارسی خاموش است.',
  },
};

// Components render many small labels from templates. This dictionary covers the
// common ones without changing every component file. Technical terms stay Latin.
const DYNAMIC = {
  'Dashboard': 'داشبورد', 'Projects': 'پروژهها', 'Configuration': 'پیکربندی',
  'Settings': 'تنظیمات', 'Public audit': 'بررسی عمومی', 'Issues': 'مسائل',
  'Issues & Audits': 'مسائل و بررسیها', 'Site Explorer': 'کاوشگر سایت',
  'Visualizations': 'نمودارها', 'Compare': 'مقایسه', 'Reports': 'گزارشها',
  'Resources': 'منابع', 'Titles': 'عناوین', 'Agentic': 'عامل هوشمند',
  'Select a Project': 'یک پروژه انتخاب کنید', 'Add site': 'اضافه کردن سایت',
  'Add client': 'اضافه کردن سایت', 'New audit': 'بررسی جدید', 'Start audit': 'شروع بررسی',
  'Start crawl': 'شروع خزیدن', 'Cancel': 'لغو', 'Save': 'ذخیره', 'Delete': 'حذف',
  'Export': 'خروجی', 'Export report': 'خروجی گرفتن از گزارش', 'Download': 'دریافت',
  'Critical': 'بحرانی', 'High': 'بالا', 'Medium': 'متوسط', 'Low': 'کم', 'Info': 'اطلاعات',
  'Why it matters': 'چرا مهم است', 'Recommended fix': 'راهکار پیشنهادی',
  'Affected URLs': 'نشانیهای تحت تأثیر', 'Evidence': 'شواهد', 'Tier': 'سطح',
  'Health score': 'نمره سلامت', 'Healthy': 'سالم', 'Needs attention': 'نیاز به بررسی',
  'Needs work': 'نیاز به اصلاح', 'Pages crawled': 'صفحات بررسیشده',
  'Pages': 'صفحات', 'Findings': 'یافتهها', 'Issues by severity': 'مسائل بر اساس شدت',
  'Crawl depth': 'عمق خزیدن', 'Fixability': 'قابل اصلاح بودن',
  'Last crawled': 'آخرین بررسی', 'No data': 'دادهای وجود ندارد',
  'No sites here yet. Add your first one.': 'هنوز سایتی اضافه نکردهاید. آدرس سایتتان را وارد کنید تا اولین بررسی شروع شود.',
  'You have not run an audit yet. Add a site address to start.': 'هنوز بررسیای انجام ندادهاید. یک نشانی سایت وارد کنید تا شروع کنیم.',
  'Search': 'جستجو', 'Filter': 'فیلتر', 'All': 'همه', 'Title': 'عنوان',
  'URL': 'نشانی', 'Status': 'وضعیت', 'Canonical': 'canonical', 'Robots': 'robots.txt',
  'Sitemap': 'sitemap', 'Schema': 'schema', 'Word count': 'تعداد کلمات',
  'Readability': 'خوانایی', 'Response codes': 'کدهای پاسخ',
  'Findings by category': 'یافتهها بر اساس دسته', 'Overview': 'نمای کلی',
  'Summary': 'خلاصه', 'Priorities': 'اولویتها', 'All findings': 'همه یافتهها',
  'AI provider': 'ارائهدهنده هوش مصنوعی', 'API key': 'کلید API',
  'Base URL': 'نشانی پایه', 'Model': 'مدل', 'Report branding': 'برندینگزارش',
  'Agency name': 'نام آژانس', 'Accent color': 'رنگ تأکیدی', 'Logo URL': 'نشانی لوگو',
  'Contact line': 'خط تماس', 'Language and display': 'زبان و نمایش',
  'Persian digits': 'اعداد فارسی', 'Jalali dates': 'تاریخ جلالی',
  'Offline mode': 'حالت آفلاین', 'Proxy URL': 'نشانی پروکسی',
  'Save language settings': 'ذخیره تنظیمات زبان', 'Connected': 'متصل شد',
  'Connecting': 'در حال اتصال', 'Loading': 'در حال بارگذاری', 'Running': 'در حال اجرا',
  'Complete': 'کامل شد', 'Failed': 'ناموفق', 'Queued': 'در صف', 'Cancelled': 'لغو شد',
  'Suggest a title': 'پیشنهاد عنوان', 'AI draft': 'پیشنویس هوش مصنوعی',
  'inlinks': 'لینکهای ورودی', 'outlinks': 'لینکهای خروجی', 'orphan': 'یتیم',
  'Site': 'سایت', 'Depth': 'عمق', 'Words': 'کلمات', 'Score': 'امتیاز',
  'Start': 'شروع', 'Retry': 'دوباره تلاش کنید', 'Close': 'بستن', 'Back': 'بازگشت',
  'Next': 'بعدی', 'Previous': 'قبلی', 'Please wait': 'لطفاً صبر کنید',
  'Saved.': 'ذخیره شد.', 'Could not save.': 'ذخیره نشد.',
  'Clients': 'سایتها', 'New Client': 'سایت جدید', 'Recent audits': 'بررسیهای اخیر',
  'Open Project': 'باز کردن پروژه', 'Run Audit': 'اجرای بررسی', 'Set up': 'راهاندازی',
  'URL ONLY': 'فقط نشانی', 'Configuration profiles': 'پروفایلهای پیکربندی',
  'Add a client, connect its WordPress site, then run audits and guarded fixes.':
    'یک سایت اضافه کنید، سپس بررسیها و اصلاحهای ایمن را اجرا کنید.',
  'App-wide connections, keys and report branding. Crawl behavior - depth, rendering, URL rules, extraction - lives in Configuration profiles.':
    'اتصالات، کلیدها و برندینگزارش در سطح برنامه. تنظیمات خزیدن در پروفایلهای پیکربندیاند.',
  'Powers AI fix suggestions and the floating audit analyst. Bring your own key - any Anthropic or OpenAI-compatible endpoint (OpenAI, DeepSeek, OpenRouter, GLM, Nara, custom...). Your key is stored on this computer and never shown here.':
    'پیشنهادهای اصلاح و تحلیلگر هوش مصنوعی. کلید خودتان را وارد کنید. کلید روی همین رایانه ذخیره میشود و هرگز نمایش داده نمیشود.',
  'This affects how the page is understood.': 'این بررسی نحوه درک صفحه را تحت تأثیر قرار میدهد.',
  'Add a site address to start.': 'برای شروع یک نشانی سایت وارد کنید.',
  'Audit': 'بررسی', 'Project': 'پروژه', 'Delete': 'حذف', 'Edit': 'ویرایش',
  'Missing page title': 'عنوان صفحه وجود ندارد',
  'Product schema is incomplete': 'schema محصول ناقص است',
  'Review markup without visible reviews': 'نشانهگذاری بررسی بدون بررسی قابل مشاهده',
  'Canonical uses different Persian encoding': 'canonical از کدگذاری متفاوتی استفاده میکند',
  'Thin content (low word count / low main-content ratio)': 'محتوای کمحجم',
  'Titles, meta and headings': 'عناوین، متا و سرفصلها', 'E-commerce': 'فروشگاهی',
  'Canonicalization': 'یکسانسازی نشانی', 'Content quality': 'کیفیت محتوا',
  'Content & Meta': 'محتوا و متا', 'Other': 'دیگر', 'Copy prompt': 'کپی دستورالعمل',
  'All issues': 'همه مسائل', 'Sort': 'مرتبسازی', 'Impact': 'تأثیر', 'shown': 'نمایش',
  'START HERE': 'از اینجا شروع کنید', 'Search findings, checks or areas': 'جستجوی یافتهها، بررسیها یا دستهها',
  'findings across 3 areas - sorted by impact': 'یافته در ۳ دسته، مرتبشده بر اساس تأثیر',
  'PAGES': 'صفحات',

  // Settings and report screens. Every visible label in the Persian build must
  // be Persian, otherwise the RTL layout looks half-finished.
  'AI provider': 'ارائه‌دهنده هوش مصنوعی',
  'Report branding': 'برندینگ گزارش',
  'WordPress connections': 'اتصال‌های وردپرس',
  'API key ': 'کلید API ',
  'Provider': 'ارائه‌دهنده',
  'API format': 'قالب API',
  'Base URL': 'نشانی پایه',
  'Test connection': 'آزمایش اتصال',
  'Save branding': 'ذخیره برندینگ',
  'Customise branding': 'شخصی‌سازی برندینگ',
  'Branding': 'برندینگ',
  'Segments': 'بخش‌ها',
  'Integrations': 'یکپارچه‌سازی‌ها',
  'Manage clients': 'مدیریت سایت‌ها',
  'Open Configuration': 'باز کردن پیکربندی',
  'Re-crawl': 'خزیدن دوباره',
  'Compare crawls': 'مقایسه خزیدن‌ها',
  'Compare': 'مقایسه',
  'Compared with ': 'مقایسه با ',
  'Open report': 'باز کردن گزارش',
  'Audit report': 'گزارش بررسی',
  'Print / Save PDF': 'چاپ / ذخیره PDF',
  'Last crawled ': 'آخرین خزیدن: ',
  'Select a Project': 'یک پروژه انتخاب کنید',
  'Crawl depth': 'عمق خزیدن',
  'Baseline': 'خط پایه',
  'Fixability': 'قابل‌اصلاح‌بودن',
  'Indexability': 'قابل‌نمایه‌بودن',
  'Content & performance': 'محتوا و کارایی',
  'Site Architecture': 'معماری سایت',
  'Site Health Score': 'امتیاز سلامت سایت',
  'Top priority issues': 'مهم‌ترین مسائل',
  'View all issues': 'دیدن همه مسائل',
  'Response codes': 'کدهای پاسخ',
  'Issues by category': 'مسائل بر اساس دسته',
  'Issues by severity': 'مسائل بر اساس شدت',
  'Visualizations': 'نمودارها',
  'Resources': 'منابع',
  'Reports': 'گزارش‌ها',
  'Titles': 'عناوین',
  'Agentic': 'عامل هوشمند',
  'Settings': 'تنظیمات',
  'What\'s inside': 'چه چیزهایی درون آن است',
  'Open a project to preview its report.': 'برای پیش‌نمایش گزارش، یک پروژه را باز کنید.',
  'Shown on the report cover and footer. Defaults to "Scrawly".':
    'روی جلد و پاورقی گزارش نمایش داده میشود. مقدار پیشفرض «اسکراولی» است.',
  'how each issue can be fixed': 'چگونه هر مسئله قابل اصلاح است',
  'pages by clicks from the start page': 'صفحه بر اساس کلیک از صفحه آغازین',
  'Pick two crawls above, then press ': 'دو خزیدن را بالا انتخاب کنید، سپس ',
  'Save': 'ذخیره',

  // Dashboard stat tiles, chart legends and axis labels.
  'Pages crawled': 'صفحه خزیده‌شده',
  'Broken (4xx / 5xx)': 'خطا (4xx / 5xx)',
  'Total issues': 'کل مسائل',
  'URLs': 'نشانی‌ها',
  'SITE HEALTH SCORE': 'امتیاز سلامت سایت',
  'Site Health': 'سلامت سایت',
  'Issue severity': 'شدت مسائل',
  'Issues by severity': 'مسائل بر اساس شدت',
  'Top issues': 'مهم‌ترین مسائل',
  'Indexable': 'قابل نمایه‌سازی',
  'Non-Indexable': 'غیرقابل نمایه‌سازی',
  'Internal': 'داخلی',
  'External': 'خارجی',
  'Directives': 'دستورها',
  'Noindex': 'بدون نمایه',
  'Nofollow': 'بدون دنبال‌کردن',
  'Crawl depth': 'عمق خزیدن',
  'Address': 'نشانی',
  'Status': 'وضعیت',
  'Depth': 'عمق',
  'Inlinks': 'پیوندهای ورودی',
  'Authority': 'اعتبار',
  'Words': 'واژه‌ها',
  'Segment': 'بخش',
  'Title': 'عنوان',
  'Type': 'نوع',
  'Level': 'سطح',
  'Yes': 'بله', 'No': 'خیر',

  // Issues view: triage banner, sort controls and the filter rail.
  'Start here': 'از اینجا شروع کنید',
  'Sort': 'مرتبسازی',
  'Pages affected': 'صفحات تحت تأثیر',
  'Severity': 'شدت',
  'Name': 'نام',
  'Search findings, checks or areas…': 'جستجوی یافتهها، بررسیها یا دستهها…',
  'Search findings, checks or areas': 'جستجوی یافتهها، بررسیها یا دستهها',
  'Search findings': 'جستجوی یافتهها',
  'All areas': 'همه دستهها',
  'Filter by area': 'پالایش بر اساس دسته',
  'Issues & Audits': 'مسائل و بررسیها',
  'Open a project to preview its report.': 'برای پیش‌نمایش گزارش، یک پروژه را باز کنید.',
  'Pages': 'صفحات',
  'Fix': 'اصلاح',
  'Details': 'جزئیات',
  'Copy prompt': 'کپی دستورالعمل',
  'All issues': 'همه مسائل',

  // Explorer: response-code groups, content gaps and the top tab bar.
  'Success (2xx)': 'موفق (2xx)',
  'Redirect (3xx)': 'تغییر مسیر (3xx)',
  'Client Error (4xx)': 'خطای کارخواه (4xx)',
  'Server Error (5xx)': 'خطای سرور (5xx)',
  'Missing Titles': 'عناوین غایب',
  'Duplicate Titles': 'عناوین تکراری',
  'Missing Meta': 'متای غایب',
  'PDF': 'PDF',
  'Spelling': 'املاء',
  'Analytics': 'تحلیل',
  'Content': 'محتوا',
  'Canonicals': 'کانونیک‌ها',
  'Meta Description': 'توضیح متا',
  'Page Titles': 'عناوین صفحه',
  'Response Codes': 'کدهای پاسخ',
  'All URLs': 'همه نشانی‌ها',
  'Orphans': 'یتیم‌ها',
  'Redirects': 'تغییر مسیرها',
  'Non-indexable': 'غیرقابل نمایه‌سازی',
  'Inlinks': 'پیوندهای ورودی',

  // Explorer column headers and filter chips.
  'H1': 'H1',
  'Internal': 'داخلی',
  'External': 'خارجی',
  'Directives': 'دستورها',
  'Missing Titles': 'عناوین غایب',
  'Duplicate Titles': 'عناوین تکراری',
  'Missing Meta': 'متای غایب',
  'Readability': 'خوانایی',
  'Forms': 'فرم‌ها',
  'GA4 sessions': 'نشست‌های GA4',
  'Canonical': 'کانونیک',
  'Meta robots': 'متای ربات‌ها',
  'X-Robots': 'X-Robots',
  'Title length': 'طول عنوان',
  'Meta length': 'طول متا',
  'PDF pages': 'صفحه‌های PDF',
  'PDF author': 'نویسنده PDF',
  'Spell errors': 'خطاهای املایی',
  'Address': 'نشانی',
  'Status': 'وضعیت',
  'Hops': 'پرش',
  'Reason': 'دلیل',
  'Words': 'واژه‌ها',
  'Segment': 'بخش',
  'Title': 'عنوان',
  'Depth': 'عمق',
  'Authority': 'اعتبار',
  'Orphans (0 inlinks)': 'یتیم‌ها (بدون پیوند ورودی)',
  'Redirects (1 hop)': 'تغییر مسیرها (یک پرش)',
  'Client errors': 'خطاهای کارخواه',
  'Server errors': 'خطاهای سرور',
};

const originalText = new WeakMap();
const translatedNodes = new WeakSet();
let translating = false;

// Interpolated strings ("3 of 4 pages", "avg depth 0.8", "2 critical · 1 high")
// can't be matched as whole nodes, so each pattern captures its numbers and
// rebuilds the sentence in Persian. Order matters: the first match wins.
const PATTERNS = [
  [/^(\d+) of (\d+) pages$/, (m) => `${m[1]} از ${m[2]} صفحه`],
  [/^avg depth ([\d.]+)$/, (m) => `میانگین عمق ${m[1]}`],
  [/^(\d+) critical · (\d+) high$/, (m) => `${m[1]} بحرانی · ${m[2]} بالا`],
  [/^(\d+) issues?$/, (m) => `${m[1]} مسئله`],
  [/^(\d+) issue$/, (m) => `${m[1]} مسئله`],
  [/^of (\d+) pages?$/, (m) => `از ${m[1]} صفحه`],
  [/^(\d+) URLs?$/, (m) => `${m[1]} نشانی`],
  [/^(\d+) finding[s]? across (\d+) area[s]? - sorted by impact\.?$/,
    (m) => `${m[1]} یافته در ${m[2]} دسته، مرتبشده بر اساس تأثیر.`],
  [/^(\d+) shown$/, (m) => `${m[1]} نمایش‌داده‌شده`],
  [/^(\d+) page$/, (m) => `${m[1]} صفحه`],
  [/^(\d+) pages$/, (m) => `${m[1]} صفحه`],
];

function translatePattern(value) {
  for (const [re, build] of PATTERNS) {
    const m = value.match(re);
    if (m) return build(m);
  }
  return null;
}

function translateDynamic(root = document) {
  if (translating) return;
  translating = true;
  try {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const parent = node.parentElement;
        if (!parent || !node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        if (parent.closest('script, style, code, pre, [data-no-i18n], [data-i18n]')) {
          return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    let node = walker.nextNode();
    while (node) {
      const value = node.nodeValue.trim();
      if (current === 'fa' && !translatedNodes.has(node)) {
        const direct = DYNAMIC[value];
        const patterned = direct ? null : translatePattern(value);
        if (direct || patterned) {
          if (!originalText.has(node)) originalText.set(node, node.nodeValue);
          node.nodeValue = direct
            ? node.nodeValue.replace(value, direct)
            : node.nodeValue.replace(value, patterned);
          translatedNodes.add(node);
        }
      } else if (current === 'en' && originalText.has(node)) {
        node.nodeValue = originalText.get(node);
        originalText.delete(node);
        translatedNodes.delete(node);
      }
      node = walker.nextNode();
    }
  } finally {
    translating = false;
  }
}

let textObserver;
function observeDynamicText() {
  if (textObserver || typeof MutationObserver === 'undefined') return;
  textObserver = new MutationObserver(() => {
    if (current === 'fa') translateDynamic(document.body);
  });
  textObserver.observe(document.body, { childList: true, characterData: true, subtree: true });
}

let current = 'en';
let strings = CATALOGUES.en;

export function t(key, fallback = '') {
  return strings[key] ?? CATALOGUES.en[key] ?? fallback ?? key;
}

export function applyLanguage(language, extra = {}) {
  current = language === 'fa' ? 'fa' : 'en';
  strings = { ...CATALOGUES.en, ...(CATALOGUES[current] || {}), ...(extra.strings || {}) };
  const root = document.documentElement;
  root.lang = current;
  root.dir = current === 'fa' ? 'rtl' : 'ltr';
  root.dataset.language = current;
  try { localStorage.setItem('scrawly-lang', current); } catch (e) { /* private mode */ }
  document.querySelectorAll('[data-i18n]').forEach((el) => {
    const value = t(el.dataset.i18n);
    if (value) {
      if (el.dataset.i18nAttr) el.setAttribute(el.dataset.i18nAttr, value);
      else el.textContent = value;
    }
  });
  document.querySelectorAll('[data-i18n-title]').forEach((el) => {
    const value = t(el.dataset.i18nTitle);
    if (value) el.title = value;
  });
  if (document.body) {
    translateDynamic(document.body);
    observeDynamicText();
  }
  document.dispatchEvent(new CustomEvent('scrawly:language', { detail: { language: current } }));
  return current;
}

function resolveAuto(pref) {
  if (pref === 'fa' || pref === 'en') return pref;
  const nav = (navigator.language || '').toLowerCase();
  return nav.startsWith('fa') ? 'fa' : 'en';
}

export async function initI18n() {
  let pref = 'auto';
  try { pref = localStorage.getItem('scrawly-lang-pref') || 'auto'; } catch (e) { /* ignore */ }
  try {
    const res = await fetch('/api/i18n');
    if (res.ok) {
      const data = await res.json();
      pref = data.preference || pref;
      applyLanguage(data.language, data);
      return data;
    }
  } catch (e) { /* engine offline: use the saved local choice */ }
  applyLanguage(resolveAuto(pref));
  return { language: current, preference: pref, rtl: current === 'fa', catalogue: strings };
}

export async function saveI18n(payload) {
  const res = await fetch('/api/i18n', {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error('i18n save failed');
  const data = await res.json();
  try { localStorage.setItem('scrawly-lang-pref', data.preference || 'auto'); } catch (e) { /* ignore */ }
  applyLanguage(data.language, data);
  return data;
}

export function currentLanguage() { return current; }

// ---------------------------------------------------------------------------
// Language switch button.
//
// The language preference used to live only in Settings, which meant a Persian
// user had to find a hidden dropdown before the interface switched to RTL.
// This button sits in the nav rail next to the theme toggle: one click flips
// between English and Persian, and the choice is persisted by the engine so it
// survives a restart.
// ---------------------------------------------------------------------------
const GLOBE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="2" y1="12" x2="22" y2="12"></line><path d="M12 2a15.3 15.3 0 0 1 0 20a15.3 15.3 0 0 1 0-20z"></path></svg>';

export function createLanguageToggle() {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'icon-btn lang-toggle';
  btn.setAttribute('aria-label', 'Switch language');

  const paint = () => {
    const fa = current === 'fa';
    btn.innerHTML = GLOBE;
    // The label is the language you switch TO, which is the clearer contract.
    btn.title = fa ? 'Switch to English' : 'Switch to فارسی';
    btn.setAttribute('aria-label', fa ? 'Switch to English' : 'Switch to Persian');
    btn.dataset.langNext = fa ? 'en' : 'fa';
  };

  btn.addEventListener('click', async () => {
    const next = btn.dataset.langNext === 'fa' ? 'fa' : 'en';
    btn.disabled = true;
    try {
      // Persist through the engine so the choice survives a restart. If the
      // engine is offline, fall back to the local copy so the UI still flips.
      await saveI18n({
        language: next,
        persian_digits: true,
        jalali_dates: true,
        offline_mode: false,
        proxy_url: '',
      });
    } catch (e) {
      applyLanguage(next);
      try { localStorage.setItem('scrawly-lang-pref', next); } catch (err) { /* private mode */ }
    } finally {
      btn.disabled = false;
      paint();
    }
  });

  document.addEventListener('scrawly:language', paint);
  paint();
  return btn;
}
