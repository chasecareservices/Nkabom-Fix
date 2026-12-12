"""Google Cloud Translation (Basic / v2, API key) for resident messages.

Staff work in English. Residents may write in any language Google supports: inbound text is translated
to English (the original is kept), and messages to residents are translated into their language.

Fail-open: if the API key is missing or the API fails, text passes through unchanged in English, so
a translation outage never blocks a report or an update.

Tracking IDs and reply commands (RATE, REOPEN, STATUS, MENU, YES/NO digits) are protected with
translate="no" so residents can still type them back exactly.
"""
from __future__ import annotations

import html
import logging
import re
from functools import lru_cache

import httpx

from ..config import settings

log = logging.getLogger("nkabom.translation")

API_URL = "https://translation.googleapis.com/language/translate/v2"
# Tests swap this for an httpx.MockTransport.
transport: httpx.BaseTransport | None = None

# Languages offered in the website's Translate menu and accepted by the LANG command.
# Codes follow Google Translate; check availability for your pilot before relying on one.
LANGUAGES: dict[str, str] = {
    "en": "English",
    "ak": "Twi (Akan)",
    "ee": "Ewe",
    "gaa": "Ga",
    "ha": "Hausa",
    "dag": "Dagbani",
    "fr": "French",
}

_PROTECT = re.compile(r"(NKF-[A-Z0-9]{8}|\b(?:RATE|REOPEN|STATUS|MENU|LANG)\b|\b\d+(?:[.,:-]\d+)*\b)")
_SPAN = re.compile(r'<span translate="no">(.*?)</span>', re.S)
_SHORT = re.compile(r"^[\d\s.,:;+\-/]*$")


def _call(texts: list[str], target: str, fmt: str, source: str | None = None) -> list[dict] | None:
    params = {"key": settings.google_translate_api_key}
    body: dict = {"q": texts, "target": target, "format": fmt}
    if source:
        body["source"] = source
    try:
        with httpx.Client(timeout=8, transport=transport) as c:
            r = c.post(API_URL, params=params, json=body)
        if r.status_code != 200:
            log.warning("Translation API returned %s", r.status_code)
            return None
        return r.json()["data"]["translations"]
    except (httpx.HTTPError, KeyError, ValueError):
        log.warning("Translation API call failed", exc_info=True)
        return None


def to_english(text: str) -> tuple[str, str | None]:
    """Return (English text, detected language). Language is None when unknown or translation is off."""
    text = (text or "").strip()
    if not settings.translation_enabled or not text or _SHORT.match(text):
        return text, None
    out = _call([text], "en", "text")
    if not out:
        return text, None
    lang = (out[0].get("detectedSourceLanguage") or "").lower() or None
    if lang == "en":
        return text, "en"
    return html.unescape(out[0]["translatedText"]), lang


def _protect(text: str) -> str:
    escaped = html.escape(text, quote=False).replace("\n", "<br>")
    return _PROTECT.sub(lambda m: f'<span translate="no">{m.group(1)}</span>', escaped)


def _unprotect(text: str) -> str:
    text = _SPAN.sub(lambda m: m.group(1), text)
    text = re.sub(r"\s*<br\s*/?>\s*", "\n", text)
    return html.unescape(text)


@lru_cache(maxsize=512)
def _from_english_cached(text: str, target: str) -> str:
    out = _call([_protect(text)], target, "html", source="en")
    if not out:
        raise RuntimeError("translation unavailable")  # not cached: lru_cache skips raised calls
    return _unprotect(out[0]["translatedText"])


def from_english(text: str, target: str | None) -> str:
    """Translate an English message into the resident's language; English on any failure."""
    if not settings.translation_enabled or not text or not target or target == "en":
        return text
    try:
        return _from_english_cached(text, target)
    except RuntimeError:
        return text
