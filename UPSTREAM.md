# Upstream

Scrawly Personal is a fork of
[Scrawly](https://github.com/IliasSami/scrawly-seo-crawler) by Ilias Sami, used
under the MIT License. The original copyright line stays in `LICENSE`; the fork's
own copyright is on the line below it.

## What this fork changes

- User-facing branding is **Scrawly Personal**. The internal Python package is still
  named `sentinelseo` and the CLI entry point is still `scrawly`, so existing
  installs and scripts keep working.
- Auto-update is off by default. When enabled (`SCRAWLY_AUTO_UPDATE=1`) the app
  checks GitHub Releases of this fork and never downloads without confirmation.
- In-app feedback is off by default. Set `SCRAWLY_FEEDBACK_URL` to send notes to
  your own endpoint.
- Install scripts, issue links and documentation point at this fork.

## How to pull upstream changes

```bash
git remote add upstream https://github.com/IliasSami/scrawly-seo-crawler.git
git fetch upstream
git log --oneline HEAD..upstream/main     # see what is new
git merge upstream/main                    # or: git rebase upstream/main
```

Resolve conflicts in favour of the fork's branding and security changes
(`src/sentinelseo/edition.py`, `src/sentinelseo/updater.py`,
`ui/components/help-rail.js`, `install.sh`, `install.ps1`), then run the full gate:

```bash
ruff check src tests scripts
mypy src tests --exclude '\.venv' --follow-imports=skip
pytest tests/ -q
npm --prefix ui run build
```

The guard test `tests/test_no_upstream_hosts.py` fails if upstream hostnames come
back into `src/` or `ui/` sources after a merge.
