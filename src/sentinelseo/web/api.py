"""Scrawly local engine API: app setup, middleware and router wiring.

Routes live in sentinelseo.web.routers.*; shared helpers live in
sentinelseo.web.core. This module stays small and re-exports the helper names
that tests and desktop.py import from here.
"""
from __future__ import annotations

from fastapi import FastAPI

from sentinelseo.checks import load_all_checks
from sentinelseo.db.migrate import run_migrations
from sentinelseo.db.session import engine
from sentinelseo.web import core as _core
from sentinelseo.web.middleware import (  # noqa: F401 - re-exported for tests
    _allowed_hosts,
    _host_of,
    _LocalOnlyMiddleware,
    _OwnerScopeMiddleware,
    _request_blocked,
    configure_middleware,
)
from sentinelseo.web.routers import (
    agentic,
    ai,
    clients,
    crawls,
    integrations,
    public,
    reports,
    seo,
    server,
    settings,
    wordpress,
)

app = FastAPI(title="Scrawly Execution Hub API")

configure_middleware(app)

# Reconcile the schema (adds missing columns) and register all checks at boot.
run_migrations(engine)
load_all_checks()
_core._seed_profiles()

for _module in (clients, crawls, settings, ai, reports, integrations, wordpress, public, agentic, server, seo):
    app.include_router(_module.router)

_core._mount_static_ui(app)

# Re-export core helpers so existing imports (`from sentinelseo.web.api import ...`)
# keep working. Handlers in routers resolve the patched targets through core's
# late-bound wrappers, so monkeypatching this module still takes effect.
Any = _core.Any
CRAWL_CONFIG_DEFAULTS = _core.CRAWL_CONFIG_DEFAULTS
Client = _core.Client
ConfigProfile = _core.ConfigProfile
Crawl = _core.Crawl
CrawlContext = _core.CrawlContext
Crawler = _core.Crawler
DEFAULT_CRAWL_SETTINGS = _core.DEFAULT_CRAWL_SETTINGS
cancel_crawl_task = _core.cancel_crawl_task
Fix = _core.Fix
HTMLResponse = _core.HTMLResponse
HTTPException = _core.HTTPException
Issue = _core.Issue
PUBLIC_AUDIT_MAX_PAGES_FREE = _core.PUBLIC_AUDIT_MAX_PAGES_FREE
PUBLIC_CLIENT_NAME = _core.PUBLIC_CLIENT_NAME
Path = _core.Path
Request = _core.Request
Resource = _core.Resource
SERP_DESC_PX = _core.SERP_DESC_PX
SERP_TITLE_PX = _core.SERP_TITLE_PX
SessionLocal = _core.SessionLocal
SiteContext = _core.SiteContext
URL = _core.URL
_AGENT_PLANS = _core._AGENT_PLANS
_AI_SYSTEM_PROMPT = _core._AI_SYSTEM_PROMPT
_CATEGORY_BY_LETTER = _core._CATEGORY_BY_LETTER
_COMPARE_FIELDS = _core._COMPARE_FIELDS
_ENGINE_WIRED_KEYS = _core._ENGINE_WIRED_KEYS
_FIX_PROMPTS = _core._FIX_PROMPTS
_GOOGLEBOT_MOBILE_UA = _core._GOOGLEBOT_MOBILE_UA
_GUIDANCE_PLAN = _core._GUIDANCE_PLAN
_PROFILE_PRESETS = _core._PROFILE_PRESETS
_SECRET_KEYS = _core._SECRET_KEYS
_SERP_GEN_SYSTEM = _core._SERP_GEN_SYSTEM
_SEVERITY_ORDER = _core._SEVERITY_ORDER
_agent_fix_value = _core._agent_fix_value
_ai_config = _core._ai_config
_ai_context_digest = _core._ai_context_digest
_app_version = _core._app_version
_apply_extraction_gates = _core._apply_extraction_gates
_apply_meta_fix = _core._apply_meta_fix
_apply_segments = _core._apply_segments
_attachment_header = _core._attachment_header
_boot_script = _core._boot_script
_category_for = _core._category_for
_client_public = _core._client_public
_compute_link_graph = _core._compute_link_graph
_cookie_names = _core._cookie_names
_crawl_health = _core._crawl_health
_crawl_owner = _core._crawl_owner
_enrich_site = _core._enrich_site
_extract_page_text = _core._extract_page_text
_fix_field_plan = _core._fix_field_plan
_get_wp_fixer = _core._get_wp_fixer
_issue_spec_title = _core._issue_spec_title
_load_settings = _core._load_settings
_mount_static_ui = _core._mount_static_ui
_normalize_target = _core._normalize_target
_parse_serp_json = _core._parse_serp_json
_parse_sitemap_xml = _core._parse_sitemap_xml
_parse_url_list = _core._parse_url_list
_preset_for = _core._preset_for
_profile_public = _core._profile_public
_prune_public_crawls = _core._prune_public_crawls
_public_client = _core._public_client
_purge_crawl = _core._purge_crawl
_report_unavailable_page = _core._report_unavailable_page
_require_crawl_authz = _core._require_crawl_authz
_resolve_public_config = _core._resolve_public_config
_same_host = _core._same_host
_seed_profiles = _core._seed_profiles
_self_canonical = _core._self_canonical
_serp_gen_prompt = _core._serp_gen_prompt
_serp_row = _core._serp_row
_url_diff = _core._url_diff
_url_template = _core._url_template
_verify_token = _core._verify_token
active_tasks = _core.active_tasks
api_ai_config = _core.api_ai_config
api_do_audit = _core.api_do_audit
api_get_wp_fixer = _core.api_get_wp_fixer
asyncio = _core.asyncio
crawl_gate = _core.crawl_gate
current_owner = _core.current_owner
do_audit = _core.do_audit
edition = _core.edition
get_site_level_checks = _core.get_site_level_checks
httpx = _core.httpx
json = _core.json
load_all_checks = _core.load_all_checks
load_dotenv = _core.load_dotenv
log = _core.log
os = _core.os
re = _core.re
run_audit = _core.run_audit
set_current_owner = _core.set_current_owner
structlog = _core.structlog

__all__ = [
    "Any",
    "CRAWL_CONFIG_DEFAULTS",
    "Client",
    "ConfigProfile",
    "Crawl",
    "CrawlContext",
    "Crawler",
    "DEFAULT_CRAWL_SETTINGS",
    "Fix",
    "HTMLResponse",
    "HTTPException",
    "Issue",
    "PUBLIC_AUDIT_MAX_PAGES_FREE",
    "PUBLIC_CLIENT_NAME",
    "Path",
    "Request",
    "Resource",
    "SERP_DESC_PX",
    "SERP_TITLE_PX",
    "SessionLocal",
    "SiteContext",
    "URL",
    "_AGENT_PLANS",
    "_AI_SYSTEM_PROMPT",
    "_CATEGORY_BY_LETTER",
    "_COMPARE_FIELDS",
    "_ENGINE_WIRED_KEYS",
    "_FIX_PROMPTS",
    "_GOOGLEBOT_MOBILE_UA",
    "_GUIDANCE_PLAN",
    "_LocalOnlyMiddleware",
    "_OwnerScopeMiddleware",
    "_PROFILE_PRESETS",
    "_SECRET_KEYS",
    "_SERP_GEN_SYSTEM",
    "_SEVERITY_ORDER",
    "_agent_fix_value",
    "_ai_config",
    "_ai_context_digest",
    "_allowed_hosts",
    "_app_version",
    "_apply_extraction_gates",
    "_apply_meta_fix",
    "_apply_segments",
    "_attachment_header",
    "_boot_script",
    "_category_for",
    "_client_public",
    "_compute_link_graph",
    "_cookie_names",
    "_crawl_health",
    "_crawl_owner",
    "_enrich_site",
    "_extract_page_text",
    "_fix_field_plan",
    "_get_wp_fixer",
    "_host_of",
    "_issue_spec_title",
    "_load_settings",
    "_mount_static_ui",
    "_normalize_target",
    "_parse_serp_json",
    "_parse_sitemap_xml",
    "_parse_url_list",
    "_preset_for",
    "_profile_public",
    "_prune_public_crawls",
    "_public_client",
    "_purge_crawl",
    "_report_unavailable_page",
    "_request_blocked",
    "_require_crawl_authz",
    "_resolve_public_config",
    "_same_host",
    "_seed_profiles",
    "_self_canonical",
    "_serp_gen_prompt",
    "_serp_row",
    "_url_diff",
    "_url_template",
    "_verify_token",
    "active_tasks",
    "api_ai_config",
    "api_do_audit",
    "api_get_wp_fixer",
    "app",
    "asyncio",
    "cancel_crawl_task",
    "configure_middleware",
    "crawl_gate",
    "current_owner",
    "do_audit",
    "edition",
    "get_site_level_checks",
    "httpx",
    "json",
    "load_all_checks",
    "load_dotenv",
    "log",
    "os",
    "re",
    "run_audit",
    "set_current_owner",
    "structlog",
]
