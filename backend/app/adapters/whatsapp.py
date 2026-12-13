"""WhatsApp Cloud API (Meta) adapter: webhook parsing, signature check and sending.

Inbound: Meta POSTs to /api/channels/whatsapp/webhook. We check X-Hub-Signature-256 (HMAC-SHA256 of the
raw body with the app secret), skip message IDs we have already handled, and run each text or location
message through the same menu conversation as the mock channel.

Outbound: inside 24 h of the resident's last message we may send free-form text. Outside it, WhatsApp
only delivers pre-approved templates, so updates go out through WHATSAPP_TEMPLATE_NAME with the message
as its single body variable.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
from dataclasses import dataclass

import httpx

from ..config import settings
from ..security import normalize_phone

log = logging.getLogger("nkabom.whatsapp")

# Tests swap this for an httpx.MockTransport.
transport: httpx.BaseTransport | None = None
SESSION_WINDOW_HOURS = 24


@dataclass
class Inbound:
    message_id: str
    sender: str  # international digits, e.g. 233244000000
    kind: str  # text | location | interactive | image | other
    text: str = ""  # for images: the caption
    media_id: str | None = None


def verify_signature(raw_body: bytes, header: str | None) -> bool:
    if not settings.whatsapp_app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(settings.whatsapp_app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def parse_webhook(payload: dict) -> list[Inbound]:
    messages: list[Inbound] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for m in value.get("messages") or []:
                kind, text, media_id = m.get("type", "other"), "", None
                if kind == "text":
                    text = (m.get("text") or {}).get("body", "")
                elif kind == "location":
                    loc = m.get("location") or {}
                    if "latitude" in loc and "longitude" in loc:
                        text = f"{float(loc['latitude']):.6f},{float(loc['longitude']):.6f}"
                elif kind == "interactive":
                    reply = (m.get("interactive") or {})
                    text = ((reply.get("button_reply") or reply.get("list_reply") or {}).get("id")) or ""
                elif kind == "button":
                    kind, text = "interactive", (m.get("button") or {}).get("text", "")
                elif kind == "image" and (m.get("image") or {}).get("id"):
                    media_id = m["image"]["id"]
                    text = (m["image"].get("caption") or "")
                else:
                    kind = "other"
                if m.get("id") and m.get("from"):
                    messages.append(Inbound(m["id"], m["from"], kind, text,
                                           media_id if kind == "image" else None))
    return messages


def _template_text(body: str) -> str:
    # Template variables may not contain newlines, tabs or more than 4 spaces in a row; max 1024 chars.
    flat = re.sub(r"\s*\n\s*", " · ", body.strip())
    flat = re.sub(r"[\t ]{2,}", " ", flat)
    return flat[:1024]


def send(to: str, body: str, *, use_template: bool, template_name: str | None = None) -> tuple[bool, str | None]:
    """Send a message. Returns (ok, error). Never raises."""
    if not settings.whatsapp_enabled:
        return False, "WhatsApp is not configured"
    if use_template:
        message = {
            "type": "template",
            "template": {
                "name": template_name or settings.whatsapp_template_name,
                "language": {"code": settings.whatsapp_template_language},
                "components": [{"type": "body", "parameters": [{"type": "text", "text": _template_text(body)}]}],
            },
        }
    else:
        message = {"type": "text", "text": {"body": body[:4096], "preview_url": False}}
    url = (f"https://graph.facebook.com/{settings.graph_api_version}/"
           f"{settings.whatsapp_phone_number_id}/messages")
    try:
        with httpx.Client(timeout=10, transport=transport) as c:
            r = c.post(url, headers={"Authorization": f"Bearer {settings.whatsapp_token}"},
                       json={"messaging_product": "whatsapp", "to": normalize_phone(to), **message})
    except httpx.HTTPError as exc:
        log.warning("WhatsApp send failed: %s", type(exc).__name__)
        return False, f"network error: {type(exc).__name__}"
    if r.status_code >= 300:
        try:
            err = r.json().get("error", {})
            detail = f"{err.get('code', r.status_code)}: {err.get('message', '')}"[:280]
        except ValueError:
            detail = f"HTTP {r.status_code}"
        log.warning("WhatsApp send rejected: %s", detail)
        return False, detail
    return True, None


def download_media(media_id: str, max_bytes: int) -> tuple[bytes, str] | tuple[None, str]:
    """Fetch a photo someone sent us. Returns (data, content_type), or (None, error). Never raises.

    The Graph API first gives a short-lived URL for the media ID; that URL needs the same token.
    """
    if not settings.whatsapp_enabled:
        return None, "WhatsApp is not configured"
    headers = {"Authorization": f"Bearer {settings.whatsapp_token}"}
    try:
        with httpx.Client(timeout=20, transport=transport) as c:
            meta = c.get(f"https://graph.facebook.com/{settings.graph_api_version}/{media_id}", headers=headers)
            if meta.status_code >= 300:
                return None, f"media lookup failed (HTTP {meta.status_code})"
            info = meta.json()
            url, ctype = info.get("url"), info.get("mime_type") or ""
            if not url:
                return None, "media lookup returned no URL"
            if int(info.get("file_size") or 0) > max_bytes:
                return None, "too large"
            r = c.get(url, headers=headers)
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("WhatsApp media download failed: %s", type(exc).__name__)
        return None, f"network error: {type(exc).__name__}"
    if r.status_code >= 300:
        return None, f"media download failed (HTTP {r.status_code})"
    if len(r.content) > max_bytes:
        return None, "too large"
    return r.content, r.headers.get("content-type", ctype) or ctype
