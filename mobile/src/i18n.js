/* Strings for the Capacitor server client.
   The phone only renders this UI; the engine runs on the server. */

export const STRINGS = {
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
};

export function t(key, vars) {
  let text = STRINGS[key] ?? key;
  if (vars) {
    for (const [name, value] of Object.entries(vars)) {
      text = text.replace(`{${name}}`, String(value));
    }
  }
  return text;
}

/** Fill every [data-i18n] element from the English table. */
export function applyLanguage() {
  document.documentElement.lang = 'en';
  document.documentElement.dir = 'ltr';
  document.querySelectorAll('[data-i18n]').forEach((el) => {
    const value = t(el.dataset.i18n);
    if (value) el.textContent = value;
  });
}
