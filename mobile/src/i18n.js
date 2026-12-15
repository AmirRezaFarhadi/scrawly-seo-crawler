/* Bilingual strings for the Capacitor server client (English / Persian).
   The phone only renders this UI; the engine runs on the server. */

export const STRINGS = {
  en: {
    'app.sub': 'Connect to your Scrawly server to audit a site.',
    'login.title': 'Server',
    'login.server_url': 'Server URL',
    'login.username': 'Username',
    'login.password': 'Password',
    'login.sign_in': 'Sign in',
    'login.signing_in': 'Signing in…',
    'login.connected': 'Connected.',
    'login.failed': 'Could not sign in: {error}',
    'audit.title': 'Start an audit',
    'audit.target_url': 'Target URL',
    'audit.max_pages': 'Max pages',
    'audit.start': 'Start audit',
    'audit.queued': 'Queued…',
    'audit.failed': 'Audit failed: {error}',
    'audit.complete': 'Audit complete.',
    'audit.status': '{status} · pages {pages}',
    'audit.timeout': 'Timed out waiting for the audit',
    'result.title': 'Latest result',
    'result.health': '/ 100 health',
    'result.meta': '{pages} pages · {findings} findings',
    'result.issues': 'Issues',
    'result.alerts': 'Alerts',
    'result.bot_token': 'Telegram bot token',
    'result.chat_id': 'Chat id',
    'result.send': 'Send summary to Telegram',
    'result.sending': 'Sending…',
    'result.sent': 'Alert sent.',
    'result.failed': 'Alert failed: {error}',
  },
  fa: {
    'app.sub': 'برای بررسی یک سایت، به سرور اسکراولی خود وصل شوید.',
    'login.title': 'سرور',
    'login.server_url': 'نشانی سرور',
    'login.username': 'نام کاربری',
    'login.password': 'گذرواژه',
    'login.sign_in': 'ورود',
    'login.signing_in': 'در حال ورود…',
    'login.connected': 'متصل شد.',
    'login.failed': 'ورود ممکن نشد: {error}',
    'audit.title': 'شروع بررسی',
    'audit.target_url': 'نشانی هدف',
    'audit.max_pages': 'بیشینه صفحه',
    'audit.start': 'شروع بررسی',
    'audit.queued': 'در صف قرار گرفت…',
    'audit.failed': 'بررسی ناموفق بود: {error}',
    'audit.complete': 'بررسی کامل شد.',
    'audit.status': '{status} · صفحه {pages}',
    'audit.timeout': 'زمان انتظار برای بررسی تمام شد',
    'result.title': 'آخرین نتیجه',
    'result.health': 'از ۱۰۰ امتیاز سلامت',
    'result.meta': '{pages} صفحه · {findings} یافته',
    'result.issues': 'مسائل',
    'result.alerts': 'هشدارها',
    'result.bot_token': 'توکن ربات تلگرام',
    'result.chat_id': 'شناسه گفتگو',
    'result.send': 'ارسال خلاصه به تلگرام',
    'result.sending': 'در حال ارسال…',
    'result.sent': 'هشدار ارسال شد.',
    'result.failed': 'ارسال هشدار ناموفق بود: {error}',
  },
};

let current = 'en';

export function t(key, vars) {
  const table = STRINGS[current] || STRINGS.en;
  let text = table[key] ?? STRINGS.en[key] ?? key;
  if (vars) {
    for (const [name, value] of Object.entries(vars)) {
      text = text.replace(`{${name}}`, String(value));
    }
  }
  return text;
}

/** Translate every [data-i18n] element and set the document direction. */
export function applyLanguage(lang) {
  current = lang === 'fa' ? 'fa' : 'en';
  const root = document.documentElement;
  root.lang = current;
  root.dir = current === 'fa' ? 'rtl' : 'ltr';
  document.querySelectorAll('[data-i18n]').forEach((el) => {
    const value = t(el.dataset.i18n);
    if (value) el.textContent = value;
  });
  const toggle = document.getElementById('btn-lang');
  if (toggle) toggle.textContent = current === 'fa' ? 'English' : 'فارسی';
  try { localStorage.setItem('scrawly-lang', current); } catch (e) { /* private mode */ }
  return current;
}

export function currentLanguage() { return current; }
