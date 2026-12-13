"""Job commands for fixers on WhatsApp, so they can work a job without signing in to the website.

A message is handled here only when it comes from the WhatsApp number of an active responder or
coordinator (their alert number in Settings → Users, or a phone-number login) and is one of the commands
below, or a photo. Anything else from that number falls through to the resident conversation, so staff
can still report problems like anyone else.

    JOBS                          open jobs for your team
    ACCEPT <ID>                   take the job
    DECLINE <ID> <reason>         not ours: back to the coordinator
    START <ID>                    work has started
    INFO <ID> <question>          need more information before going on
    DONE <ID> [what was done]     finished (needs a photo of the finished work first)
    photo with caption <ID>       adds the photo to that job as evidence
    photo with caption DONE <ID>  adds the photo and marks the job done

Every change goes through the same status machine and role checks as the website, and is recorded in
the job history as made by that person, via WhatsApp.
"""
from __future__ import annotations

import logging
import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Attachment, ConversationSession, Role, Ticket, TicketStatus as S, User
from ..security import normalize_contact, normalize_phone
from ..services import tickets as svc
from ..services.notifications import _ctx
from . import whatsapp

log = logging.getLogger("nkabom.staff_whatsapp")

COMMANDS = {"JOBS", "ACCEPT", "DECLINE", "START", "INFO", "DONE", "HELP"}
STAFF_ROLES = {Role.responder.value, Role.coordinator.value}
OPEN_JOB_STATUSES = (S.assigned, S.accepted, S.in_progress, S.waiting_info)
_ID = re.compile(r"^(?:NKF-?)?([23456789A-HJ-NP-Z]{8})$")
_ID_ANYWHERE = re.compile(r"\bNKF-?([23456789A-HJ-NP-Z]{8})\b", re.IGNORECASE)
VIA = "via WhatsApp"

HELP = (
    "Nkabom Fix job commands:\n"
    "JOBS - your open jobs\n"
    "ACCEPT <ID> - take the job\n"
    "DECLINE <ID> <reason> - not your team's job\n"
    "START <ID> - work has started\n"
    "INFO <ID> <question> - you need more information\n"
    "DONE <ID> <what you did> - work finished\n"
    "Before DONE, send a photo of the finished work with the job ID as the caption, "
    "or send the photo with the caption DONE <ID>."
)

STATUS_WORDS = {
    S.assigned: "new, not accepted yet", S.accepted: "accepted", S.in_progress: "in progress",
    S.waiting_info: "on hold",
}


def find_staff(db: Session, sender: str) -> User | None:
    """The active responder or coordinator whose WhatsApp number this is, if any."""
    sender = normalize_phone(sender)
    users = db.scalars(select(User).where(User.status == "active", User.role.in_(STAFF_ROLES))
                       .order_by(User.id)).all()
    matches = [u for u in users
               if (u.alert_phone and normalize_phone(u.alert_phone) == sender)
               or ("@" not in u.phone_or_email and normalize_contact(u.phone_or_email) == sender)]
    # A number shared by a fixer and a coordinator acts as the fixer: that is who gets job alerts.
    matches.sort(key=lambda u: u.role != Role.responder.value)
    return matches[0] if matches else None


def is_staff_message(kind: str, text: str) -> bool:
    if kind == "image":
        return True
    first = (text or "").strip().split(maxsplit=1)
    return bool(first) and first[0].upper() in COMMANDS


def _tracking_id(token: str) -> str | None:
    m = _ID.match(token.strip().strip(".,:;!?").upper())
    return f"NKF-{m.group(1)}" if m else None


def _job(db: Session, user: User, tracking_id: str) -> Ticket | None:
    t = db.scalar(select(Ticket).where(Ticket.public_tracking_id == tracking_id))
    return t if t and svc.can_act_on(user, t) else None


def _remember(session: ConversationSession, ticket: Ticket) -> None:
    session.data = {**(session.data or {}), "staff_job": ticket.public_tracking_id}


_STEP = {S.assigned: 0, S.accepted: 1, S.waiting_info: 1, S.in_progress: 2, S.resolved_pending_verification: 3}


def _move(db: Session, ticket: Ticket, user: User, path: list[str], note: str) -> None:
    """Take each step of the path the job has not reached yet (e.g. accept, then start, then done).

    Only the last step carries the person's note; the steps before it are recorded as plain updates.
    """
    for i, to in enumerate(path):
        if ticket.status in _STEP and _STEP[ticket.status] >= _STEP[to]:
            continue
        svc.transition(db, ticket, to, user, note if i == len(path) - 1 else f"Updated {VIA}")


def _jobs(db: Session, user: User) -> str:
    q = select(Ticket).where(Ticket.status.in_([s.value for s in OPEN_JOB_STATUSES]))
    if user.role == Role.responder.value:
        q = q.where(Ticket.assigned_organization_id == user.organization_id)
    jobs = db.scalars(q.order_by(Ticket.sla_due_at.is_(None), Ticket.sla_due_at).limit(10)).all()
    if not jobs:
        return "You have no open jobs."
    lines = ["Your open jobs (most urgent first):"]
    for t in jobs:
        c = _ctx(t)
        lines.append(f"{t.public_tracking_id} - {c['category']} at {c['location']}. "
                     f"{STATUS_WORDS.get(t.status, t.status)}, due {c['due']}")
    lines.append("Reply HELP for the commands.")
    return "\n".join(lines)


def _save_photo(db: Session, user: User, ticket: Ticket, media_id: str) -> str | None:
    """Store a WhatsApp photo as evidence on the job. Returns an error message, or None."""
    from ..storage import save_bytes  # imported here: storage picks its backend at import time

    data, ctype = whatsapp.download_media(media_id, settings.max_upload_bytes)
    if data is None:
        log.warning("Evidence photo not downloaded: %s", ctype)
        return ("The photo was too large. Please send a smaller photo." if ctype == "too large"
                else "We could not download that photo. Please send it again.")
    try:
        key, ctype = save_bytes(data, ctype)
    except HTTPException as exc:
        return f"That photo could not be saved: {exc.detail}. Please send a JPEG or PNG photo."
    db.add(Attachment(ticket_id=ticket.id, storage_key=key, original_name="whatsapp-photo", content_type=ctype,
                      kind="evidence", visibility="internal", uploaded_by=user.id))
    svc.add_event(db, ticket, "attachment_added", user, note=f"evidence photo received {VIA}")
    db.commit()
    db.refresh(ticket)
    return None


def handle(db: Session, user: User, session: ConversationSession, kind: str, text: str,
           media_id: str | None = None) -> str:
    """Run one staff command and return the reply (English: staff work in English)."""
    try:
        return _handle(db, user, session, kind, (text or "").strip(), media_id)
    except HTTPException as exc:  # a rule in the status machine said no: explain it
        db.rollback()
        return f"Not done: {exc.detail}."


def _handle(db: Session, user: User, session: ConversationSession, kind: str, text: str,
            media_id: str | None) -> str:
    parts = text.split(maxsplit=2)
    cmd = parts[0].upper() if parts else ""

    if kind == "image":
        # Caption: "<ID>", "DONE <ID> [note]", or anything else (then the last job this person worked on).
        done = cmd == "DONE"
        found = _ID_ANYWHERE.search(text) or (len(parts) > 1 and done and _ID.match(parts[1].upper()))
        tid = f"NKF-{found.group(1).upper()}" if found else (session.data or {}).get("staff_job")
        if not tid:
            return "Photo not saved: put the job ID in the caption, for example NKF-ABCD2345."
        ticket = _job(db, user, tid)
        if not ticket:
            return f"Photo not saved: {tid} is not one of your team's jobs."
        if ticket.status not in (S.accepted, S.in_progress, S.assigned, S.waiting_info):
            return f"Photo not saved: {tid} is {ticket.status.replace('_', ' ')}."
        error = _save_photo(db, user, ticket, media_id or "")
        if error:
            return error
        _remember(session, ticket)
        db.commit()
        if done:
            note = parts[2] if len(parts) > 2 else f"Marked done {VIA}"
            _move(db, ticket, user, [S.accepted, S.in_progress, S.resolved_pending_verification], note)
            return f"Thank you. {tid} is marked done and will now be checked."
        return f"Photo added to {tid}. When the work is finished, reply DONE {tid}."

    if cmd == "HELP":
        return HELP
    if cmd == "JOBS":
        return _jobs(db, user)

    if len(parts) < 2 or not _tracking_id(parts[1]):
        return f"Please include the job ID, for example {cmd} NKF-ABCD2345.\n\n{HELP}"
    tid = _tracking_id(parts[1])
    ticket = _job(db, user, tid)
    if not ticket:
        return f"{tid} is not one of your team's jobs. Reply JOBS to see them."
    note = parts[2].strip() if len(parts) > 2 else ""
    _remember(session, ticket)
    db.commit()
    if ticket.status not in OPEN_JOB_STATUSES:
        return f"{tid} is {ticket.status.replace('_', ' ')}, so there is nothing more to do on it here."

    if cmd == "ACCEPT":
        if ticket.status != S.assigned:
            return f"{tid} is already {STATUS_WORDS.get(ticket.status, ticket.status.replace('_', ' '))}."
        _move(db, ticket, user, [S.accepted], note or f"Accepted {VIA}")
        return f"You accepted {tid}. Reply START {tid} when work begins."
    if cmd == "DECLINE":
        if not note:
            return f"Please give a reason, for example DECLINE {tid} this road belongs to the highway authority."
        if ticket.status != S.assigned:
            return f"{tid} can only be declined before it is accepted. Ask the coordinator to reassign it."
        svc.transition(db, ticket, S.needs_review, user, f"{note} ({VIA})", reason_code=_decline_reason(note))
        return f"{tid} has been sent back to the coordinator. Thank you."
    if cmd == "START":
        if ticket.status == S.in_progress:
            return f"{tid} is already {ticket.status.replace('_', ' ')}."
        _move(db, ticket, user, [S.accepted, S.in_progress], note or f"Work started {VIA}")
        return f"{tid} is now in progress. When finished, send a photo with the caption DONE {tid}."
    if cmd == "INFO":
        if not note:
            return f"Please say what you need, for example INFO {tid} which side of the road is the leak?"
        if ticket.status == S.waiting_info:
            return f"{tid} is already waiting for information. Reply START {tid} to resume."
        _move(db, ticket, user, [S.accepted], f"Accepted {VIA}")
        svc.transition(db, ticket, S.waiting_info, user, f"{note} ({VIA})", reason_code="awaiting_resident")
        return f"{tid} is waiting for information. The coordinator has your question. Reply START {tid} to resume."
    if cmd == "DONE":
        if not any(a.kind == "evidence" for a in ticket.attachments):
            return (f"Please send a photo of the finished work first, with the caption DONE {tid}. "
                    "A job can only be closed with a photo.")
        _move(db, ticket, user, [S.accepted, S.in_progress, S.resolved_pending_verification],
              note or f"Marked done {VIA}")
        return f"Thank you. {tid} is marked done and will now be checked."
    return HELP


def _decline_reason(note: str) -> str:
    """WhatsApp declines are free text: pick the reason code their words point to, else "other"."""
    words = note.lower()
    if any(w in words for w in ("not ours", "not our", "belongs to", "wrong", "another", "highway", "authority")):
        return "wrong_owner"
    if "duplicate" in words or "already" in words:
        return "duplicate"
    return "other"
