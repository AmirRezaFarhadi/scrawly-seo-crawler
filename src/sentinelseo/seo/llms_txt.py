"""llms.txt generator and checker (WS7 P1)."""
from __future__ import annotations

from typing import Any
from urllib.parse import urlparse


def generate_llms_txt(
    site_name: str,
    description: str,
    sitemap_urls: list[str],
    top_pages: list[dict[str, Any]] | None = None,
) -> str:
    """Build an llms.txt preview. Nothing is written until the user approves."""
    lines = [
        f"# {site_name.strip() or 'Site'}",
        "",
        f"> {description.strip() or 'Site documentation and public information.'}",
        "",
        "## Key pages",
        "",
    ]
    for page in (top_pages or [])[:20]:
        url = str(page.get("url") or "")
        title = str(page.get("title") or urlparse(url).path or url)
        if url:
            lines.append(f"- [{title}]({url})")
    lines.extend(["", "## All indexed pages", ""])
    for url in sorted(set(sitemap_urls or []))[:500]:
        lines.append(f"- {url}")
    return "\n".join(lines).rstrip() + "\n"


def check_llms_txt(base_url: str, text: str, sitemap_urls: list[str] | None = None) -> dict[str, Any]:
    """Check structure, links and coverage of an llms.txt document."""
    import re

    issues: list[str] = []
    if not text.lstrip().startswith("# "):
        issues.append("Missing H1 site name")
    links = re.findall(r"\((https?://[^)]+)\)", text) + re.findall(
        r"^\-\s+(https?://\S+)$", text, re.M
    )
    if not links:
        issues.append("No absolute page links")
    base_host = urlparse(base_url).netloc.lower()
    offsite = [u for u in links if urlparse(u).netloc.lower() != base_host]
    if offsite:
        issues.append(f"{len(offsite)} link(s) point outside the site")
    missing = []
    for url in (sitemap_urls or [])[:500]:
        if url.rstrip("/") not in [u.rstrip("/") for u in links]:
            missing.append(url)
    return {
        "valid": not issues,
        "issues": issues,
        "link_count": len(links),
        "offsite_links": offsite[:10],
        "missing_from_sitemap_count": len(missing),
        "missing_examples": missing[:10],
    }
