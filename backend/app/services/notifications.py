"""Notification service: templates + a provider interface.

Every message goes into the `notifications` outbox. Delivery:
- whatsapp: WhatsApp Cloud API when configured. If WhatsApp is not set up, or a send fails, and SMS is
  set up, the message goes out as an SMS instead (the outbox row then says channel "sms").
- sms: SMS Gate when configured.
- email: SMTP when configured.
Anything without a configured provider uses the MockProvider, which marks it sent so the outbox can be
reviewed. Resident messages are translated into the resident's language.
"""
from datetime import timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adapters import email as email_adapter, sms, whatsapp
from ..config import settings
from ..models import ConversationSession, MessageTemplate, Notification, Role, Ticket, User, utcnow
from ..security import decrypt_contact, mask_contact, reporter_reference
from . import translation
from .triage import aware

TEMPLATES: dict[str, str] = {
    "report_received": "Thank you. Your report is logged as {tracking_id}. We will update you as it progresses.",
    "report_attached": (
        "Thank you. This problem was already reported as {tracking_id}. "
        "Your report was added as a confirmation, which raises its priority."
    ),
    # No date by default: a repair target is an internal follow-up clock until the partner agrees to publish it.
    "ticket_assigned": "Update on {tracking_id}: assigned to {organization}. We will tell you when work moves.",
    "ticket_in_progress": "Update on {tracking_id}: work has started.",
    "ticket_waiting_info": "Update on {tracking_id}: work is on hold for now ({reason}). We will update you when it moves.",
    "ticket_resolved": "Update on {tracking_id}: the team reports it is fixed. It is now being verified.",
    "ticket_closed": (
        "{tracking_id} is fixed and closed. Rate it: reply RATE {tracking_id} 1-5 (5 = very happy). "
        "Not fixed? Reply REOPEN {tracking_id}"
    ),
    "ticket_reopened": "{tracking_id} has been reopened and will be reviewed again.",
    "ticket_rejected": "{tracking_id} could not be actioned: {note}",
    "ticket_private": (
        "{tracking_id} is on private property, so the public team cannot fix it: {note}. "
        "You can hire an approved local fixer here: {hire_link}"
    ),
    "responder_assigned": (
        "New job {tracking_id}: {category} at {location}. Due {due}. "
        "Reply ACCEPT {tracking_id} to take it, or DECLINE {tracking_id} and a reason. {link}"
    ),
    "coordinator_reopen_request": "Resident asked to reopen {tracking_id} ({category}). Please review. {link}",
    "sla_reminder": (
        "Reminder: job {tracking_id} ({category} at {location}) is due {due}. "
        "When finished, send a photo with the caption DONE {tracking_id}. {link}"
    ),
    "sla_overdue_responder": "OVERDUE: job {tracking_id} ({category} at {location}) passed its deadline ({due}). {link}",
    "sla_overdue_coordinator": (
        "Escalation: {tracking_id} ({category}) assigned to {organization} is overdue (due {due}). {link}"
    ),
    "sla_overdue_oversight": (
        "Second escalation: {tracking_id} ({category}) assigned to {organization} is still overdue (due {due}). {link}"
    ),
    "stage_accept_overdue": (
        "{tracking_id} ({category}) sent to {organization} has not been accepted or declined in time. "
        "Please confirm who owns it. {link}"
    ),
    "stage_first_action_overdue": (
        "{tracking_id} ({category}) at {organization} has had no first action (visit, work order or update) in time. {link}"
    ),
    "hold_update_due": "{tracking_id} ({category}) at {organization} is on hold ({reason}) and its update is due now. {link}",
    "partner_escalation": (
        "Nkabom Fix escalation: {tracking_id} ({category} at {location}) assigned to {organization} "
        "passed its repair target ({due}). Please review with your team."
    ),
    "partner_escalation_owner": (
        "Nkabom Fix: {tracking_id} ({category} at {location}) assigned to {organization} is well past its "
        "repair target ({due}). It has been raised with oversight."
    ),
}


class Provider(Protocol):
    def send(self, notification: Notification, raw_recipient: str | None) -> bool: ...


class MockProvider:
    def send(self, notification: Notification, raw_recipient: str | None) -> bool:
        return True


provider: Provider = MockProvider()


def whatsapp_session(db: Session, raw_recipient: str | None) -> ConversationSession | None:
    ref = reporter_reference(raw_recipient)
    if not ref:
        return None
    return db.scalar(select(ConversationSession).where(ConversationSession.channel == "whatsapp",
                                                       ConversationSession.sender_reference == ref))


def _is_phone(raw: str | None) -> bool:
    return bool(raw) and "@" not in raw and sum(ch.isdigit() for ch in raw) >= 9


def _deliver(db: Session, n: Notification, raw_recipient: str | None) -> None:
    ok, error = None, None
    if n.channel == "whatsapp" and settings.whatsapp_enabled and _is_phone(raw_recipient):
        session = whatsapp_session(db, raw_recipient)
        last = aware(session.last_inbound_at) if session and session.last_inbound_at else None
        in_window = last is not None and utcnow() - last < timedelta(hours=whatsapp.SESSION_WINDOW_HOURS)
        template = settings.whatsapp_template_name if n.audience == "resident" else settings.whatsapp_staff_template_name
        ok, error = whatsapp.send(raw_recipient, n.body, use_template=not in_window, template_name=template)
    if n.channel in ("whatsapp", "sms") and not ok and settings.sms_enabled and _is_phone(raw_recipient):
        whatsapp_error = error
        ok, error = sms.send(raw_recipient, n.body)
        n.channel = "sms"
        if not ok and whatsapp_error:
            error = f"WhatsApp: {whatsapp_error}; SMS: {error}"[:300]
    elif n.channel == "email" and settings.email_enabled and raw_recipient and "@" in raw_recipient:
        ok, error = email_adapter.send(raw_recipient, n.body, n.template)
    if ok is None:
        ok, error = provider.send(n, raw_recipient), None
    n.status = "sent" if ok else "failed"
    n.sent_at = utcnow() if ok else None
    n.error = error


PLACEHOLDERS = {"tracking_id", "category", "organization", "due", "note", "location", "link", "hire_link", "reason"}


def template_body(db: Session, key: str) -> str:
    override = db.scalar(select(MessageTemplate).where(MessageTemplate.key == key))
    return override.body if override else TEMPLATES[key]


def validate_template(body: str) -> None:
    """Raise ValueError unless the body only uses known {placeholders}."""
    import string

    for _, field, spec, conv in string.Formatter().parse(body):
        if field is None:
            continue
        if field not in PLACEHOLDERS or spec or conv:
            raise ValueError(
                f"Unknown placeholder {{{field}}}. Allowed: " + ", ".join("{" + p + "}" for p in sorted(PLACEHOLDERS))
            )


def render(db: Session, template: str, **ctx) -> str:
    body = template_body(db, template)
    try:
        return body.format(**ctx)
    except (KeyError, ValueError, IndexError):
        return TEMPLATES[template].format(**ctx)  # never fail a send because of a bad override


def _ctx(ticket: Ticket, **extra) -> dict:
    due = aware(ticket.sla_due_at).strftime("%a %d %b %H:%M UTC") if ticket.sla_due_at else "to be set"
    if ticket.location_text:
        location = ticket.location_text
    elif ticket.latitude is not None:
        location = f"{ticket.latitude:.5f},{ticket.longitude:.5f}"
    else:
        location = "location not given"
    link = f"{settings.public_url}/staff/tickets/{ticket.id}" if settings.public_url and ticket.id else ""
    return {
        "tracking_id": ticket.public_tracking_id,
        "category": ticket.category.name if ticket.category else "",
        "organization": ticket.assigned_organization.name if ticket.assigned_organization else "the responsible team",
        "due": due,
        "note": "",
        "location": location,
        "link": link,
        **extra,
    }


def _queue(db: Session, *, ticket: Ticket | None, audience: str, channel: str, raw_recipient: str | None,
           template: str, body: str) -> Notification:
    n = Notification(
        ticket_id=ticket.id if ticket else None,
        audience=audience,
        channel=channel,
        recipient_ref=(mask_contact(raw_recipient) if audience == "resident" or channel in ("whatsapp", "sms")
                       else (raw_recipient or "-")),
        template=template,
        body=body,
    )
    db.add(n)
    _deliver(db, n, raw_recipient)
    return n


def notify_residents(db: Session, ticket: Ticket, template: str, only_report_id: int | None = None, **extra) -> None:
    """Message every reporter on the ticket who left a contact and consented."""
    body = render(db, template, **_ctx(ticket, **extra))
    for report in ticket.reports:
        if only_report_id is not None and report.id != only_report_id:
            continue
        if not report.reporter_contact_encrypted or report.consent_status == "declined":
            continue
        if report.contact_preference == "none":
            continue
        channel = report.contact_preference or report.source_channel
        raw = decrypt_contact(report.reporter_contact_encrypted)
        language = report.language
        if channel == "whatsapp":
            session = whatsapp_session(db, raw)
            language = (session.language if session and session.language else None) or language
        _queue(db, ticket=ticket, audience="resident", channel=channel, raw_recipient=raw, template=template,
               body=translation.from_english(body, language))


def staff_alert_route(user: User) -> tuple[str, str]:
    """(channel, recipient) for a staff alert: WhatsApp (or SMS) when we have a number, email when the
    account signs in with an email address and email is set up, else the website only."""
    if user.alert_phone:
        return "whatsapp", user.alert_phone
    if _is_phone(user.phone_or_email):
        return "whatsapp", user.phone_or_email
    if "@" in user.phone_or_email and settings.email_enabled:
        return "email", user.phone_or_email
    return "website", user.phone_or_email


def notify_staff(db: Session, ticket: Ticket, template: str, audience: str, users: list[User], **extra) -> None:
    body = render(db, template, **_ctx(ticket, **extra)).strip()
    for u in users:
        channel, recipient = staff_alert_route(u)
        _queue(db, ticket=ticket, audience=audience, channel=channel, raw_recipient=recipient,
               template=template, body=body)


def users_with_role(db: Session, role: Role, organization_id: int | None = None) -> list[User]:
    q = select(User).where(User.role == role.value, User.status == "active")
    if organization_id is not None:
        q = q.where(User.organization_id == organization_id)
    return list(db.scalars(q).all())


def responders_for(db: Session, ticket: Ticket) -> list[User]:
    if ticket.assigned_user:
        return [ticket.assigned_user]
    if ticket.assigned_organization_id:
        return users_with_role(db, Role.responder, ticket.assigned_organization_id)
    return []
