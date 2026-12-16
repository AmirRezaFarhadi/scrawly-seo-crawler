# Use your audits from an AI assistant (MCP)

Scrawly includes an **MCP server** (Model Context Protocol). An assistant can start an
audit, poll it, read the health score and findings, inspect the link graph, compare two
audits, export a report and — only with explicit confirmation — apply WordPress fixes.

All read tools are safe to call. Crawls are started in-process when no app is running,
or through the running app's local HTTP API when one is available, so workspace data
and live progress stay consistent.

## Install / run

From a source checkout (Python 3.11+):

```bash
python -m venv .venv
.venv/bin/pip install -e .
.venv/bin/python -m sentinelseo.mcp.server        # stdio (default)
```

The command reads `SCRAWLY_DB_PATH` to find the audit database. If you use the desktop
app, point it at the database the app writes:

| System | Audit database |
|---|---|
| macOS | `~/Library/Application Support/Scrawly/scrawly.db` |
| Windows | `%APPDATA%\Scrawly\scrawly.db` |
| Linux | `~/.local/share/scrawly/scrawly.db` |

When a desktop app is running, the server discovers its local port automatically and
sends crawl start/status/cancel through the app's HTTP API. Override with
`SCRAWLY_API_URL=http://127.0.0.1:PORT` and, if needed, `SCRAWLY_API_TOKEN`.

## Client configuration

### Claude Desktop

Add to `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`,
Windows: `%APPDATA%\Claude\`):

```json
{
  "mcpServers": {
    "scrawly": {
      "command": "/path/to/Scrawly/.venv/bin/python",
      "args": ["-m", "sentinelseo.mcp.server"],
      "env": {
        "SCRAWLY_DB_PATH": "/Users/you/Library/Application Support/Scrawly/scrawly.db"
      }
    }
  }
}
```

On Windows use `C:\\path\\to\\Scrawly\\.venv\\Scripts\\python.exe` as the command.

### Claude Code

```bash
claude mcp add scrawly -- /path/to/Scrawly/.venv/bin/python -m sentinelseo.mcp.server
# or, for a remote streamable-HTTP server:
claude mcp add --transport http scrawly http://127.0.0.1:8765/mcp \
  --header "Authorization: Bearer YOUR_TOKEN"
```

### Cursor

Settings → MCP → Add new global MCP server, then use the same `mcpServers` JSON as
for Claude Desktop. Cursor reads `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "scrawly": {
      "command": "/path/to/Scrawly/.venv/bin/python",
      "args": ["-m", "sentinelseo.mcp.server"],
      "env": {"SCRAWLY_DB_PATH": "/absolute/path/to/scrawly.db"}
    }
  }
}
```

### Generic MCP client

Any client that speaks MCP over stdio can launch the module above with environment
variables. For streamable HTTP:

```bash
SCRAWLY_MCP_TRANSPORT=http SCRAWLY_MCP_HOST=127.0.0.1 SCRAWLY_MCP_PORT=8765 \
SCRAWLY_MCP_TOKEN=your-long-random-token \
  .venv/bin/python -m sentinelseo.mcp.server
```

Point the client at `http://127.0.0.1:8765/mcp` with header
`Authorization: Bearer your-long-random-token`. HTTP on a non-loopback host is
refused unless `SCRAWLY_MCP_TOKEN` is set. Prefer TLS (reverse proxy) for remote use.

## Tools

| Tool | When to use it / what it returns |
|---|---|
| `start_crawl(url, max_pages=50, render_js=False, profile="")` | Full site audit; returns a `crawl_id` immediately. `profile` can be a saved profile or a tech preset (`wordpress`, `shopify`, `nextjs`, …) |
| `crawl_status(crawl_id)` | Poll progress: status, progress 0–100, phase, pages_crawled, issues |
| `cancel_crawl(crawl_id)` | Cooperative stop; persisted rows are kept |
| `audit_url(url)` | Fast single-page audit without a stored crawl; compact findings sorted by severity |
| `audit_html(html, url)` | Audit pasted/generated HTML offline; `url` resolves relative links |
| `audit_directory(path, base_url, limit, verify_external)` | Offline static-folder audit: local robots/sitemap, redirects, internal links, findings |
| `audit_wordpress(site_url, username, app_password, include_products, limit)` | REST-only WordPress audit with Yoast/Rank Math meta drift; credentials default to env vars |
| `get_site_summary(crawl_id)` | Health score, counts by severity, top five problems in words + fixes |
| `search_findings(crawl_id, query, severity, domain, limit, cursor)` | Filter/paginate findings; follow `next_cursor` until empty |
| `explain_finding(finding_id)` | Why it matters, how to fix it, affected pages, compact evidence |
| `get_link_graph(crawl_id, url)` | Site overview or one page's incoming/outgoing internal links |
| `get_orphans(crawl_id)` | Crawled 200 pages with no internal inlinks |
| `get_duplicates(crawl_id)` | Exact and near-duplicate content clusters |
| `get_redirect_chains(crawl_id)` | Redirects with hop counts and final targets |
| `ai_fix_plan(crawl_id, language)` | Ranked fix plan in English through the AI router (needs a configured provider); `language` is accepted for compatibility and ignored |
| `compare_crawls(a, b)` / `diff_crawls(a, b)` | Resolved / new / persisting findings between two audits |
| `export_report(crawl_id, format, language)` | Write an English HTML or PDF to disk; `language` is accepted for compatibility and ignored. Returns `path` |
| `list_crawls`, `get_issues`, `get_page_detail` | Legacy convenience access to stored audits |
| `check_ai_access`, `run_lighthouse` | AI crawler allow/block matrix; PageSpeed data (needs `PAGESPEED_API_KEY`) |
| `propose_fix`, `apply_fix`, `create_redirect`, `revert` | WordPress fix workflow (write tools, see Safety) |

Results are paginated (`limit` capped, opaque `cursor`) and evidence is compacted so a
large site still fits in a model's context window.

## Resources and prompts

- `scrawly://crawl/{crawl_id}/summary` — JSON summary document for a crawl.
- `scrawly://crawl/{crawl_id}/findings` — Markdown list of up to 100 findings.
- Prompt `audit_briefing(url, focus)` — asks the assistant to run and explain a full audit.
- Prompt `regression_briefing(a, b)` — compares two audits before a release.

## Safety

- Read tools never write. Crawls only read the target site.
- Write tools (`apply_fix`, `create_redirect`, `revert`) require **`confirm=True`**.
- They are **default-deny**: set `SCRAWLY_MCP_ALLOWED_HOSTS=your-site.com[,other.com]`
  (WordPress hosts only). A host outside that list is refused before any network call.
- Manual-only (`FLAG`) findings can never be auto-fixed.
- A rollback snapshot is stored **before** every write; `revert(fix_id)` restores it.
- WordPress credentials come from `SCRAWLY_WP_URL`, `SCRAWLY_WP_USER`,
  `SCRAWLY_WP_APP_PASS`. Add them to the client's `env` block only if you want the
  assistant to make changes.

## Environment variables

| Variable | Purpose |
|---|---|
| `SCRAWLY_DB_PATH` | Audit database (default: `scrawly.db` in the working directory) |
| `SCRAWLY_API_URL` | Base URL of a running engine API; auto-discovered if omitted |
| `SCRAWLY_API_TOKEN` | Bearer token for that API |
| `SCRAWLY_MCP_TRANSPORT` | `stdio` (default) or `http` / `streamable-http` |
| `SCRAWLY_MCP_HOST`, `SCRAWLY_MCP_PORT` | HTTP bind address (default `127.0.0.1:8765`) |
| `SCRAWLY_MCP_TOKEN` | Bearer token clients must present for streamable HTTP |
| `SCRAWLY_MCP_ALLOWED_HOSTS` | Comma-separated WordPress hosts allowed for writes |
| `SCRAWLY_MCP_EXPORT_DIR` | Directory for `export_report` output (default: system temp) |
| `SCRAWLY_WP_URL`, `SCRAWLY_WP_USER`, `SCRAWLY_WP_APP_PASS` | WordPress Application Password |
