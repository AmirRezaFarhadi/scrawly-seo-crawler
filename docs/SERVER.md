# Server mode (WS10)

Desktop mode stays local. Server mode is opt-in for teams that need remote clients,
a job queue and PostgreSQL.

```bash
pip install -e ".[server]"
export SCRAWLY_SERVER_MODE=1
export SCRAWLY_ADMIN_USER=admin
export SCRAWLY_ADMIN_PASSWORD='choose-a-long-password'
export DATABASE_URL='postgresql+psycopg://user:pass@localhost:5432/scrawly'
scrawly-cli serve --host 0.0.0.0 --port 8765
```

Without `DATABASE_URL`, SQLite (`SCRAWLY_DB_PATH`) is used. Schema changes go through
the existing migration module. Run behind HTTPS (reverse proxy) and restrict
`SCRAWLY_ALLOWED_HOSTS` — the app refuses non-loopback HTTP without that.

## Authentication and rate limits

1. `POST /api/server/login` with `{"username", "password"}` returns a bearer token.
   The admin account is created on first login from the two environment variables
   above; passwords are hashed with Argon2.
2. Send `Authorization: Bearer <token>` on every `/api/*` call (except login,
   `/api/edition` and `/api/server/status`).
3. Tokens are hashed at rest; `POST /api/server/tokens` issues more, `GET` lists them.
4. A per-token sliding-window limit (120 requests/minute by default) returns 429.

## Queued crawls

`POST /api/server/crawl`:

```json
{
  "url": "https://example.com",
  "max_pages": 100,
  "timeout_s": 600,
  "config": {"js_render": false}
}
```

Returns `{job_id, status: "queued"}`. Poll `GET /api/server/jobs/{job_id}` for
status, crawl id and errors; `GET /api/server/jobs` lists recent jobs.
`SCRAWLY_JOB_CONCURRENCY` caps workers (default 2, max 16). Per-job page and time
limits are enforced; a timeout asks the running crawl to stop cooperatively.

## SSRF protection

In server mode every outgoing fetch is guarded:

- only `http`/`https` schemes are allowed;
- loopback, private, link-local, reserved, multicast and cloud-metadata addresses
  are rejected — including hostnames that resolve to them;
- DNS is resolved once per hop and the connection uses that resolved address;
- redirects are re-validated before they are followed;
- `http://169.254.169.254/` and hostnames resolving to `127.0.0.1` are refused.

Desktop mode may audit local development servers with
`SCRAWLY_ALLOW_LOCAL_TARGETS=1`; this switch should never be set in a
public-facing deployment.
