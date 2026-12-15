# Scrawly CLI and GitHub Actions

Install from source, then use `scrawly-cli` (or `python -m sentinelseo.cli`) from a
terminal or CI pipeline:

```bash
python -m venv .venv && .venv/bin/pip install -e .
scrawly-cli --help
```

The GUI entry point remains `scrawly`. The CLI is headless and never opens a window.

## Commands

| Command | Purpose |
|---|---|
| `crawl URL [--max-pages N] [--render-js] [--profile NAME] [--timeout S]` | Full site audit; starts in-process, waits for completion, emits results |
| `audit-dir PATH [--base-url URL] [--verify-external]` | Offline audit of a built static folder |
| `audit-wp SITE_URL [--username U] [--app-password P] [--no-products]` | REST-only WordPress audit with meta drift |
| `report CRAWL_ID [--format html\|pdf\|json\|markdown\|sarif\|junit] [--language en\|fa]` | Export an existing crawl (HTML/PDF go to a file) |
| `diff A B` | Compare a baseline crawl A with a newer crawl B |
| `serve [--host H] [--port P]` | Run the local engine HTTP API (default `127.0.0.1:8765`) |

Common flags for all audit commands:

- `--format json|markdown|md|sarif|junit` (default `json`)
- `-o/--output PATH` — write to a file instead of stdout
- `--baseline PATH` — compare with a saved baseline; only **new** findings fail
- `--write-baseline PATH` — save current findings as the next baseline
- `--fail-on critical|high|medium|low|info` — lowest severity that fails (default `high`)
- `--budget N` — maximum number of findings before exit code 3 (`0` = no limit)

`crawl` also treats reaching `--max-pages` as a page-budget breach (exit 3).

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Clean (no new finding at or above `--fail-on`) |
| `1` | Infrastructure error (bad argument, missing crawl, network/auth failure) |
| `2` | Regression: new finding at or above `--fail-on` |
| `3` | Budget exceeded (finding budget or crawl page cap) |

Finding identity is `check_id + first affected URL`. Site-wide findings identify by
check id alone. A baseline is a small JSON file:

```json
{
  "version": 1,
  "findings": [
    {"check_id": "D01", "severity": "High", "url": "https://example.com/"}
  ]
}
```

With no baseline, any finding at or above `--fail-on` fails the build. With a baseline,
only new ones do. Example PR gate:

```bash
scrawly-cli audit-dir ./dist --base-url https://example.com \
  --baseline scrawly-baseline.json --format sarif -o scrawly.sarif
```

## GitHub Action

The repository ships a composite action at the root (`action.yml`):

```yaml
jobs:
  seo:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci && npm run build
      - uses: AmirRezaFarhadi/scrawly-seo-crawler@main
        with:
          path: dist
          base-url: https://example.com
          baseline: scrawly-baseline.json
          fail-on: high
```

The action installs Scrawly, runs the offline `audit-dir` command, uploads SARIF to
GitHub code scanning, posts a short PR comment (Critical/High findings, new-since-baseline
count) and fails the job with the CLI exit code. A pull request that introduces a new
Critical or High finding therefore fails; re-running with `--write-baseline` (or the
action's `write-baseline` input) records the current state as the accepted baseline.

The decision logic is covered end-to-end by
`tests/cli/test_ws6_cli.py::test_audit_dir_cli_gate_and_baseline`: a clean fixture passes
with a baseline, and adding a page with a new missing title makes the same command
return exit code 2.
