# Server mode and Android

Server mode is opt-in. Set `SCRAWLY_SERVER_MODE=1`, create an admin with `SCRAWLY_ADMIN_USER` and `SCRAWLY_ADMIN_PASSWORD`, and optionally set `DATABASE_URL` for PostgreSQL. Log in at `/api/server/login` and send the bearer token on API calls.

Server mode rejects loopback, private, link-local, and cloud metadata targets, resolves DNS once, and re-checks every redirect. A job queue caps concurrency, pages, and time.

The Android client signs in, queues an audit, and shows the health score and issues. It cannot run the engine locally. Do not distribute it until server mode is secured with HTTPS and restricted hosts.
