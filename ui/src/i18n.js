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
