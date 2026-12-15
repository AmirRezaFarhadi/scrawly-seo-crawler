# Static folder and WordPress modes

Static folder mode audits a built site offline. It reads local robots.txt, sitemap, redirects, and internal links. It does not contact the network unless external link verification is enabled.

WordPress REST mode reads posts, pages, products, and SEO plugin metadata through the REST API with an Application Password. It never uses admin cookies. Fixes require explicit confirmation, store a rollback snapshot first, and never touch manual-only issues.
