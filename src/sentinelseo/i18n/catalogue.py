"""Language catalogue, RTL helpers and localized display values (WS9).

English and Persian strings live here (and in ui/src/i18n.js for the frontend).
User-facing text in Python should use ``t(key, lang)`` instead of literals.
"""
from __future__ import annotations

import locale
import os
from datetime import datetime
from typing import Any

SUPPORTED = ("en", "fa")
STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "app.name": "Scrawly Personal",
        "nav.dashboard": "Dashboard",
        "nav.issues": "Issues",
        "nav.sites": "Sites",
        "nav.settings": "Settings",
        "nav.public": "Public audit",
        "action.start": "Start audit",
        "action.cancel": "Cancel",
        "action.export": "Export report",
        "action.save": "Save",
        "settings.language": "Language",
        "settings.language.auto": "Auto (system)",
        "settings.language.en": "English",
        "settings.language.fa": "فارسی",
        "settings.persian_digits": "Persian digits",
        "settings.jalali_dates": "Jalali dates",
        "settings.offline": "Offline mode",
        "health.title": "Health score",
        "issues.title": "Issues",
        "issues.critical": "Critical",
        "issues.high": "High",
        "issues.medium": "Medium",
        "issues.low": "Low",
        "issues.info": "Info",
        "issues.why": "Why it matters",
        "issues.fix": "Recommended fix",
        "readability.approx": "Approximate readability",
        "ai.not_configured": "AI provider is not configured.",
        "ai.budget": "AI budget exceeded.",
        "network.blocked": "Could not reach the service (blocked or unreachable).",
        "network.bad_key": "The service answered that the key is invalid or lacks permission.",
    },
    "fa": {
        "app.name": "اسکراولی شخصی",
        "nav.dashboard": "داشبورد",
        "nav.issues": "مسائل",
        "nav.sites": "سایت‌ها",
        "nav.settings": "تنظیمات",
        "nav.public": "بررسی عمومی",
        "action.start": "شروع بررسی",
        "action.cancel": "لغو",
        "action.export": "خروجی گرفتن",
        "action.save": "ذخیره",
        "settings.language": "زبان",
        "settings.language.auto": "خودکار (سیستم)",
        "settings.language.en": "English",
        "settings.language.fa": "فارسی",
        "settings.persian_digits": "اعداد فارسی",
        "settings.jalali_dates": "تاریخ جلالی",
        "settings.offline": "حالت آفلاین",
        "health.title": "نمره سلامت",
        "issues.title": "مسائل",
        "issues.critical": "بحرانی",
        "issues.high": "بالا",
        "issues.medium": "متوسط",
        "issues.low": "کم",
        "issues.info": "اطلاعات",
        "issues.why": "چرا مهم است",
        "issues.fix": "راهکار پیشنهادی",
        "readability.approx": "خوانایی (تقریبی)",
        "ai.not_configured": "ارائهدهنده هوش مصنوعی تنظیم نشده است.",
        "ai.budget": "سقف هزینه هوش مصنوعی تمام شد.",
        "network.blocked": "دسترسی به سرویس ممکن نشد (مسدود یا دردسترس نبودن).",
        "network.bad_key": "سرویس اعلام کرد کلید نامعتبر است یا دسترسی کافی ندارد.",
    },
}
def resolve_language(preference: str | None = None) -> str:
    """Resolve 'auto' from OS locale/env; fall back to English."""
    pref = (preference if preference is not None else os.environ.get("SCRAWLY_LANGUAGE", "auto")).strip().lower()
    if pref in SUPPORTED:
        return pref
    for candidate in (pref, os.environ.get("LANG", ""), locale.getlocale()[0] or ""):
        if candidate and candidate.lower().replace("_", "-").startswith(("fa", "per")):
            return "fa"
    return "en"


def is_rtl(language: str | None) -> bool:
    return resolve_language(language) == "fa"


def t(key: str, language: str | None = None, **kwargs: Any) -> str:
    lang = resolve_language(language)
    value = STRINGS.get(lang, STRINGS["en"]).get(key)
    if value is None:
        value = STRINGS["en"].get(key, key)
    try:
        return value.format(**kwargs)
    except (KeyError, IndexError, ValueError):
        return value


def catalogue(language: str | None = None) -> dict[str, str]:
    return dict(STRINGS.get(resolve_language(language), STRINGS["en"]))


def format_number(value: int | float | str, language: str | None = None,
                  persian_digits: bool = False) -> str:
    from sentinelseo.i18n.persian import persian_digits as _digits

    text = f"{value:,}" if isinstance(value, (int, float)) else str(value)
    return _digits(text, persian_digits or resolve_language(language) == "fa")


def format_date(iso: str | None, language: str | None = None, jalali: bool = False) -> str:
    """Display UTC ISO timestamps; stored values always remain UTC ISO."""
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return str(iso)
    if jalali or resolve_language(language) == "fa":
        try:
            from jalali_core import Jalali  # optional dependency

            j = Jalali.from_gregorian(dt.year, dt.month, dt.day)
            return f"{j.year}/{j.month:02d}/{j.day:02d}"
        except Exception:  # noqa: BLE001 - fall back to Gregorian display
            pass
    return dt.strftime("%Y-%m-%d %H:%M")


def network_error_message(kind: str, language: str | None = None) -> str:
    """Clear distinction between 'blocked/unreachable' and 'wrong key'."""
    key = "network.bad_key" if kind in ("auth", "401", "403", "bad_key") else "network.blocked"
    return t(key, language)
