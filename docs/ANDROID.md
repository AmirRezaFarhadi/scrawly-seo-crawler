# Android client (WS11)

The Python engine (Playwright, lxml, SQLite/Postgres) **cannot run on a phone**.
`mobile/` is a small Capacitor client around a remote **server-mode** Scrawly
instance. It does not audit anything locally.

## What it can do

- Sign in to a Scrawly server with username/password and receive a bearer token.
- Queue an audit (`/api/server/crawl`), poll the job and show status.
- Show the health score and the first 20 issues from `/api/dashboard/{id}` and
  `/api/issues/{id}`.
- Send a short Telegram summary through `/api/alerts/telegram` (bot token and chat
  id entered by the user, never stored by the app).

Passwords and tokens are only kept in the device's local storage; the password is
not persisted after login.

## Build

```bash
npm --prefix ui ci && npm --prefix ui run build
npm --prefix mobile ci
cd mobile
node src/build.js
npx cap add android       # once
npx cap sync android
cd android && ./gradlew assembleRelease
```

CI (`.github/workflows/android.yml`) runs the same steps on `ubuntu-latest`, decodes
the signing keystore from `SCRAWLY_ANDROID_KEYSTORE_B64` at build time and patches
Gradle signing with `src/sign_android.js`. **Never commit a `.jks` keystore** — the
secrets live only in the repository settings. Without a signing secret the workflow
produces an unsigned APK for testing.

## Publishing

Do not distribute this client until server mode is secured as described in
[docs/SERVER.md](SERVER.md): HTTPS, restricted `SCRAWLY_ALLOWED_HOSTS`, admin
credentials, API tokens and the SSRF guard. There is no store upload in this
repository — the workflow only uploads a build artifact.
