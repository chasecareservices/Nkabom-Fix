"""Email over SMTP: the same account settings Nodemailer uses (host, port, username, password, from)."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, parseaddr

from ..config import settings

log = logging.getLogger("nkabom.email")
SUBJECTS = {
    "fixer_approved": "Your Nkabom Fix fixer account is approved",
    "fixer_status": "Your Nkabom Fix fixer account",
    "job_offer": "New paid job on Nkabom Fix",
    "quote_accepted": "Your price was accepted",
    "job_cancelled_fixer": "A job was cancelled",
    "dispute_settled": "A job problem was settled",
    "fixer_signup": "New fixer sign-up to review",
}
smtp_factory = None  # tests swap in a fake SMTP class


def _sender() -> str:
    name, addr = parseaddr(settings.smtp_from or settings.smtp_username)
    return formataddr((name or "Nkabom Fix", addr))


def send(to: str, body: str, template: str = "") -> tuple[bool, str | None]:
    """Send a plain-text email. Returns (ok, error). Never raises."""
    if not settings.email_enabled:
        return False, "Email is not configured"
    if "@" not in to:
        return False, "not an email address"
    msg = EmailMessage()
    msg["From"] = _sender()
    msg["To"] = to
    msg["Subject"] = SUBJECTS.get(template.removeprefix("hire_"), "Update from Nkabom Fix")
    msg["Message-ID"] = make_msgid(domain=parseaddr(msg["From"])[1].split("@")[-1] or None)
    msg.set_content(f"{body}\n\n— Nkabom Fix\n{settings.public_url}".rstrip())
    try:
        if smtp_factory is not None:
            server = smtp_factory(settings.smtp_host, settings.smtp_port)
        elif settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, 465, timeout=15, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
            server.starttls(context=ssl.create_default_context())
        with server:
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        detail = f"{type(exc).__name__}: {getattr(exc, 'smtp_code', '')}".rstrip(": ")[:280]
        log.warning("Email send failed: %s", detail)
        return False, detail
    return True, None
