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
};

const originalText = new WeakMap();
const translatedNodes = new WeakSet();
let translating = false;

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
      if (current === 'fa' && DYNAMIC[value] && !translatedNodes.has(node)) {
        if (!originalText.has(node)) originalText.set(node, node.nodeValue);
        node.nodeValue = node.nodeValue.replace(value, DYNAMIC[value]);
        translatedNodes.add(node);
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
