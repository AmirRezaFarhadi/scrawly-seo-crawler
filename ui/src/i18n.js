// Shared English strings for the Scrawly interface.
//
// The interface ships in English only: there is no second language, no
// right-to-left mode and no in-app language switch. `data-i18n` elements are filled from
// this catalogue on boot so shared labels live in one place.
const STRINGS = {
  'app.name': 'Scrawly Personal',
  'nav.projects': 'Projects', 'nav.config': 'Configuration', 'nav.settings': 'Settings',
  'nav.public': 'Public audit', 'nav.dashboard': 'Dashboard', 'nav.issues': 'Issues',
  'nav.sites': 'Sites', 'nav.explorer': 'Explorer', 'nav.graph': 'Graph',
  'settings.title': 'Settings',
  'settings.offline': 'Offline mode',
  'settings.proxy': 'Proxy URL',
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
};

export function t(key, fallback = '') {
  return STRINGS[key] ?? fallback ?? key;
}

/** Fill the static labels from the English catalogue. */
export function initI18n() {
  const root = document.documentElement;
  root.lang = 'en';
  root.dir = 'ltr';
  document.title = STRINGS['app.name'];
  document.querySelectorAll('[data-i18n]').forEach((el) => {
    const value = t(el.dataset.i18n);
    if (value) el.textContent = value;
  });
  document.querySelectorAll('[data-i18n-title]').forEach((el) => {
    const value = t(el.dataset.i18nTitle);
    if (value) el.title = value;
  });
  return { language: 'en', catalogue: STRINGS };
}
