/* Capacitor client for server-mode Scrawly. The engine never runs on the phone:
   this app only talks to a secured WS10 server with a bearer token.
   The interface is bilingual (English / Persian) with RTL for Persian. */
import { applyLanguage, t } from './i18n.js';

const $ = (id) => document.getElementById(id);
const store = {
  get server() { return localStorage.getItem('scrawly-server') || ''; },
  set server(v) { localStorage.setItem('scrawly-server', v); },
  get token() { return localStorage.getItem('scrawly-token') || ''; },
  set token(v) { localStorage.setItem('scrawly-token', v); },
};

async function api(path, options = {}) {
  const base = store.server.replace(/\/$/, '');
  const res = await fetch(base + path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(store.token ? { Authorization: `Bearer ${store.token}` } : {}),
      ...(options.headers || {}),
    },
  });
  if (!res.ok) throw new Error(`${res.status} ${(await res.text()).slice(0, 160)}`);
  return res.json();
}

$('btn-login').addEventListener('click', async () => {
  $('login-status').textContent = t('login.signing_in');
  try {
    store.server = $('server-url').value.trim();
    const data = await api('/api/server/login', {
      method: 'POST',
      body: JSON.stringify({
        username: $('username').value.trim(), password: $('password').value,
      }),
    });
    store.token = data.access_token;
    $('login').hidden = true;
    $('audit').hidden = false;
    $('login-status').textContent = t('login.connected');
  } catch (e) {
    $('login-status').textContent = t('login.failed', { error: e.message });
  }
});

$('btn-audit').addEventListener('click', async () => {
  $('audit-status').textContent = t('audit.queued');
  try {
    const data = await api('/api/server/crawl', {
      method: 'POST',
      body: JSON.stringify({
        url: $('target-url').value.trim(),
        max_pages: Number($('max-pages').value || 50),
      }),
    });
    await poll(data.job_id);
  } catch (e) {
    $('audit-status').textContent = t('audit.failed', { error: e.message });
  }
});

async function poll(jobId) {
  for (let i = 0; i < 600; i++) {
    const job = await api(`/api/server/jobs/${jobId}`);
    $('audit-status').textContent = t('audit.status', {
      status: job.status, pages: job.limits?.max_pages || '',
    });
    if (job.status === 'complete' || job.status === 'failed') {
      if (job.status === 'failed') throw new Error(job.error || 'job failed');
      await loadResult(job.crawl_id);
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
  throw new Error(t('audit.timeout'));
}

async function loadResult(crawlId) {
  const dashboard = await api(`/api/dashboard/${crawlId}`);
  const issues = await api(`/api/issues/${crawlId}`);
  $('health-score').textContent = dashboard.health ?? dashboard.health_score ?? '–';
  $('result-meta').textContent = t('result.meta', {
    pages: dashboard.pages_crawled ?? dashboard.pages ?? 0, findings: issues.length,
  });
  const list = $('issue-list');
  list.innerHTML = '';
  issues.slice(0, 20).forEach((issue) => {
    const li = document.createElement('li');
    li.textContent = `[${issue.severity}] ${issue.check_id}: ${issue.title || issue.recommended_fix || ''}`;
    list.appendChild(li);
  });
  $('result').hidden = false;
  $('audit-status').textContent = t('audit.complete');
}

$('btn-alert').addEventListener('click', async () => {
  $('alert-status').textContent = t('result.sending');
  try {
    await api('/api/alerts/telegram', {
      method: 'POST',
      body: JSON.stringify({
        bot_token: $('telegram-token').value.trim(),
        chat_id: $('telegram-chat').value.trim(),
        message: $('result-meta').textContent,
      }),
    });
    $('alert-status').textContent = t('result.sent');
  } catch (e) {
    $('alert-status').textContent = t('result.failed', { error: e.message });
  }
});

// Language: apply the saved choice, then let the header button switch it.
applyLanguage(localStorage.getItem('scrawly-lang') || 'en');
$('btn-lang')?.addEventListener('click', () => {
  applyLanguage(document.documentElement.lang === 'fa' ? 'en' : 'fa');
});

// Restore a previous connection without storing the password.
if (store.server && store.token) {
  $('server-url').value = store.server;
  $('login').hidden = true;
  $('audit').hidden = false;
}
