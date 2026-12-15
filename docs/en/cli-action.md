# CLI and GitHub Action

`scrawly-cli` provides `crawl`, `audit-dir`, `audit-wp`, `report`, `diff`, and `serve`. Output formats are JSON, Markdown, SARIF, and JUnit.

Exit codes: 0 clean, 1 infrastructure error, 2 regression, 3 budget exceeded. A baseline records current findings so only new ones fail a build.

The composite action in `action.yml` audits a built folder, uploads SARIF, posts a short PR comment, and fails on new high or critical findings.
