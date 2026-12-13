"""SMS through SMS Gate (https://sms-gate.app): an Android phone with a SIM sends the texts.

Cloud mode: POST {SMS_GATE_URL}/message with basic auth (the username and password the app shows under
"Cloud server") and {"textMessage": {"text": ...}, "phoneNumbers": ["+233..."]}. The phone must be online.
"""
from __future__ import annotations

import logging

import httpx

from ..config import settings
from ..security import normalize_phone

log = logging.getLogger("nkabom.sms")
transport: httpx.BaseTransport | None = None  # tests swap in an httpx.MockTransport
MAX_CHARS = 640  # about 4 SMS parts; longer messages are cut


def send(to: str, body: str) -> tuple[bool, str | None]:
    """Send one text. Returns (ok, error). Never raises."""
    if not settings.sms_enabled:
        return False, "SMS is not configured"
    number = normalize_phone(to)
    if not number or len(number) < 9:
        return False, "not a phone number"
    text = body if len(body) <= MAX_CHARS else body[: MAX_CHARS - 1] + "…"
    try:
        with httpx.Client(timeout=10, transport=transport) as c:
            r = c.post(f"{settings.sms_gate_url}/message", auth=(settings.sms_gate_username, settings.sms_gate_password),
                       json={"textMessage": {"text": text}, "phoneNumbers": [f"+{number}"]})
    except httpx.HTTPError as exc:
        log.warning("SMS send failed: %s", type(exc).__name__)
        return False, f"network error: {type(exc).__name__}"
    if r.status_code >= 300:
        detail = f"HTTP {r.status_code}"
        try:
            msg = r.json().get("message")
            if msg:
                detail = f"{detail}: {msg}"[:280]
        except ValueError:
            pass
        log.warning("SMS send rejected: %s", detail)
        return False, detail
    return True, None
