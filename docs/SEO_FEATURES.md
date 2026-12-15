# New SEO capabilities (WS7 and WS8)

## Search Console depth

`POST /api/seo/gsc-depth` accepts exported rows
(`{query, page, position, clicks, impressions, ctr, clicks_prev}`) and returns:

- **striking distance** — queries in positions 8–20 that a small push could convert;
- **CTR outliers** — click-through rate far below the expected curve for that position;
- **cannibalization** — one query ranking with several different pages;
- **clicks decay** — pages losing more than 20% of clicks against `clicks_prev`.

## Redirect map and migration validator

`POST /api/seo/redirects/validate` takes a list of old URLs and reports status, hop
count, final target and canonical agreement for each. Chains longer than 3, 4xx/5xx
and canonical disagreement are marked as problems. Useful for a migration checklist.

## Schema generator and validator

`POST /api/seo/schema/generate` builds JSON-LD for `Article`, `Product`, `FAQPage`,
`LocalBusiness` and `BreadcrumbList`. `/api/seo/schema/validate` reports missing
required properties (including Product Offer price/currency/availability).

## Internal link opportunities

`POST /api/seo/links/suggest` proposes source → target links for orphan and deep
pages, using anchor/title overlap when no embeddings are configured and embedding
scores when they are. Each suggestion includes a suggested anchor and a score.

## Alerts

Telegram: `POST /api/alerts/telegram`. Slack and generic webhook:
`POST /api/seo/alerts/test`. Email needs SMTP settings and is available through
`sentinelseo.seo.alerts.send_email`. `scripts/scheduled_audit.py` exits 2 when a
scheduled audit introduces Critical/High findings, which a scheduler can wire to any
of these channels.

## llms.txt

`POST /api/seo/llms-txt/preview` builds an llms.txt from the sitemap and top pages
and checks its links. Nothing is written until `POST /api/seo/llms-txt/save` is called
with `approved=true`.

## E-commerce checks (X01–X10)

Product schema completeness; schema vs visible price/availability; out-of-stock
handling; variation canonicals; faceted parameter explosion; category pagination
canonicals; breadcrumb consistency; review-markup honesty; product feed fields; and
the WooCommerce safe-fix tier note. They are registered like every other check and
appear in `docs/CHECK_MANIFEST.yaml`.

## Honest scope

The P2 items in the roadmap — server-log analysis, competitor benchmark, rank
tracking, AI answer visibility, Core Web Vitals trend history and content decay/gap
— are not implemented in this release. They need external data sources or historical
storage and are deliberately left out rather than shipped as placeholders.
