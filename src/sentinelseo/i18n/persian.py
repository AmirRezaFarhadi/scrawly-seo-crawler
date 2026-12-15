"""Persian text utilities for duplicate detection, thin content and readability."""
from __future__ import annotations

import re
import unicodedata

# Arabic/Persian presentation forms mapped to their canonical Persian letters.
_LETTER_MAP = str.maketrans({
    "\u064a": "\u06cc",  # Arabic yeh -> Persian yeh
    "\u064b": "\u06cc",  # Arabic yeh with hamza above (rare in text)
    "\u0649": "\u06cc",  # alef maksura -> yeh
    "\u0643": "\u06a9",  # Arabic kaf -> Persian kaf
    "\u0640": "",        # tatweel / kashida
    "\u200d": "",        # zero-width joiner
})
_DIGIT_MAP = str.maketrans({
    **{chr(0x0660 + i): str(i) for i in range(10)},   # ٠١٢٣...
    **{chr(0x06F0 + i): str(i) for i in range(10)},   # ۰۱۲۳...
})
_PERSIAN_RE = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]")
_WORD_RE = re.compile(r"[\w\u0600-\u06ff\u200c]+", re.UNICODE)
_SENTENCE_RE = re.compile(r"[.!?؟؛]+")

PERSIAN_STOPWORDS = frozenset("""
از به برای با در است هستند بود بودند خواهد خواهند شد شوند کرده می کند کر
این آن estos اینها آن ها ای یا اما که چرا چگونه کجا کی چندترین چند بیشتر کمتر
هم نیز تنها فقط همچنین سپس قبل بعد بین روی زیر فوق تحت نزدیک دور داخل خارج
را این را آن را یک دو سه چهار پنج شش هفت هشت نه ده بوده میشود می شود داشته
داشته اند دارند دارد داشتن شود شدند شدیم شدی هستیم هستید میباشد می باشد
بهترین خیلی بسیار و یا ولیکن لیکن چون چنانچه گرچه هر چند
""".split())


def is_persian(text: str | None, threshold: float = 0.12) -> bool:
    """True when a meaningful share of letters are Arabic/Persian script."""
    if not text:
        return False
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    return sum(1 for c in letters if _PERSIAN_RE.match(c)) / len(letters) >= threshold


def normalize_persian(text: str | None, drop_zwnj: bool = True) -> str:
    """Canonical form used for hashing/minhash/readability, not for display.

    Unifies Arabic ya/kaf with Persian forms, all three digit sets to ASCII,
    removes tatweel and ZWJ and collapses ZWNJ so "می‌شود" == "میشود".
    """
    if not text:
        return ""
    value = unicodedata.normalize("NFKC", text).translate(_LETTER_MAP).translate(_DIGIT_MAP)
    if drop_zwnj:
        value = value.replace("\u200c", "")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def content_words(text: str | None, drop_stopwords: bool = True) -> list[str]:
    """Word tokens for Persian thin-content and duplicate metrics."""
    normalized = normalize_persian(text)
    words = [w for w in _WORD_RE.findall(normalized) if len(w) > 1]
    if drop_stopwords:
        words = [w for w in words if w not in PERSIAN_STOPWORDS]
    return words


def persian_word_count(text: str | None) -> int:
    return len(content_words(text, drop_stopwords=False))


def persian_content_word_count(text: str | None) -> int:
    return len(content_words(text, drop_stopwords=True))


def persian_readability(text: str | None) -> float | None:
    """Approximate 0-100 ease score tuned for Persian (higher = easier).

    Not a Flesch formula: it uses mean sentence length in words and mean word
    length in characters, with Persian-specific thresholds. Always label the
    metric as an approximation in reports and UI.
    """
    if not text:
        return None
    words = content_words(text, drop_stopwords=False)
    if not words:
        return None
    sentences = max(1, len(_SENTENCE_RE.findall(text)))
    avg_sentence = len(words) / sentences
    avg_word = sum(len(w) for w in words) / len(words)
    score = 100 - (2.4 * avg_sentence) - (7.5 * max(0.0, avg_word - 4.5))
    return round(max(0.0, min(100.0, score)), 1)


def normalize_persian_url(url: str | None) -> str:
    """Canonicalize a URL path for Persian URL comparisons (WS9).

    Decodes percent-encoded Persian once, unifies ya/kaf and digits, then
    re-encodes non-ASCII so two spellings of the same Persian slug compare equal.
    Host and scheme are left untouched.
    """
    if not url:
        return ""
    from urllib.parse import quote, unquote, urlsplit, urlunsplit

    parts = urlsplit(url.strip())
    decoded = unquote(parts.path)
    normalized = normalize_persian(decoded)
    path = quote(normalized, safe="/:@-._~!$&'()*+,;=")
    query = "&".join(
        f"{quote(normalize_persian(unquote(p)), safe='=')}" for p in parts.query.split("&") if p
    )
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, query, ""))


def persian_digits(value: int | float | str, use_persian: bool = True) -> str:
    text = str(value)
    if not use_persian:
        return text
    return "".join(chr(0x06F0 + int(c)) if c.isascii() and c.isdigit() else c for c in text)
