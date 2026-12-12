"""Menu-driven conversation for text channels (WhatsApp, the mock channel, later USSD/SMS).

A provider adapter only needs to turn its webhook into
`handle_message(db, channel, sender, text)` and send the returned reply text.
Ticket logic is untouched: the conversation ends by building a NormalizedReport.

Language: replies are written in English and translated into the resident's language, which is
detected from what they write or set with LANG <code> (e.g. LANG ak for Twi, LANG en for English).
"""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Category, ConversationSession, Ticket, utcnow
from ..security import reporter_reference
from ..services import translation
from ..services.tickets import NormalizedReport, record_feedback, resident_reopen, submit_report

_COORDS = re.compile(r"^\s*(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)\s*$")

STATUS_WORDS = {
    "new": "received", "needs_review": "being reviewed", "assigned": "assigned to a team",
    "accepted": "accepted by the team", "in_progress": "being worked on", "waiting_info": "waiting for information",
    "resolved_pending_verification": "reported fixed, being verified", "closed": "verified fixed",
    "reopened": "reopened", "rejected": "not actionable",
}


def _categories(db: Session) -> list[Category]:
    return list(db.scalars(select(Category).where(Category.active.is_(True)).order_by(Category.id)).all())


def _menu(db: Session) -> str:
    lines = ["Welcome to Nkabom Fix. Reply with a number:"]
    lines += [f"{i}. {c.name}" for i, c in enumerate(_categories(db), 1)]
    lines.append("Or send STATUS <tracking ID> to check a report.")
    return "\n".join(lines)


def _language_help() -> str:
    options = ", ".join(f"{code} = {name}" for code, name in translation.LANGUAGES.items())
    return f"Send LANG and a code to choose your language, for example LANG ak. Options: {options}."


def get_session(db: Session, channel: str, sender: str) -> ConversationSession:
    ref = reporter_reference(sender)
    session = db.scalar(select(ConversationSession).where(ConversationSession.channel == channel,
                                                          ConversationSession.sender_reference == ref))
    if session is None:
        session = ConversationSession(channel=channel, sender_reference=ref, step="start", data={})
        db.add(session)
        db.flush()
    return session


def handle_message(db: Session, channel: str, sender: str, text: str) -> str:
    """Process one inbound message and return the reply, in the resident's language."""
    session = get_session(db, channel, sender)
    session.last_inbound_at = utcnow()
    text = (text or "").strip()
    upper = text.upper()
    if upper == "LANG" or upper.startswith("LANG "):
        code = text[4:].strip().lower()
        if code not in translation.LANGUAGES:
            db.commit()
            return translation.from_english(_language_help(), session.language)
        session.language = code
        db.commit()
        return translation.from_english(f"Language set to {translation.LANGUAGES[code]}.", code)
    if (session.language is None and session.step in ("start", "category") and text and not text.isdigit()
            and upper.split()[0] not in ("STATUS", "RATE", "REOPEN", "MENU")):
        _, detected = translation.to_english(text)  # e.g. a greeting in Twi
        if detected:
            session.language = detected
    reply = _respond(db, channel, sender, text, session)
    db.commit()
    return translation.from_english(reply, session.language)


def _respond(db: Session, channel: str, sender: str, text: str, session: ConversationSession) -> str:
    ref = session.sender_reference
    upper = text.upper()
    if upper.startswith("STATUS"):
        tid = upper.replace("STATUS", "", 1).strip()
        t = db.scalar(select(Ticket).where(Ticket.public_tracking_id == tid))
        return f"{tid}: {STATUS_WORDS.get(t.status, t.status)}." if t else "No report found with that tracking ID."
    if upper.startswith("RATE"):
        parts = text.split(maxsplit=3)  # RATE <ID> <1-5> [comment]
        if len(parts) < 3 or not parts[2].isdigit():
            return "To rate a fixed problem, reply RATE <tracking ID> <1-5>, for example RATE NKF-ABCD2345 5."
        tid = parts[1].upper()
        t = db.scalar(select(Ticket).where(Ticket.public_tracking_id == tid))
        if not t or not any(r.reporter_reference == ref for r in t.reports):
            return "We could not find a report from this number with that tracking ID."
        if t.status != "closed":
            return f"{tid} is not closed yet. You can rate it once it is verified as fixed."
        rating = int(parts[2])
        if not 1 <= rating <= 5:
            return "Please rate from 1 (very unhappy) to 5 (very happy)."
        record_feedback(db, t, rating=rating, comment=parts[3] if len(parts) > 3 else None, channel=channel,
                        respondent_key=ref)
        return f"Thank you for rating {tid}. Your feedback helps improve the service."
    if upper.startswith("REOPEN"):
        tid = upper.replace("REOPEN", "", 1).strip()
        t = db.scalar(select(Ticket).where(Ticket.public_tracking_id == tid))
        if not t or not any(r.reporter_reference == ref for r in t.reports):
            return "We could not find a report from this number with that tracking ID."
        if t.status != "closed":
            return f"{tid} is not closed, so it cannot be reopened."
        resident_reopen(db, t, f"Resident replied REOPEN via {channel}")
        return f"{tid} has been reopened. A coordinator will review it."
    if upper in ("MENU", "HI", "HELLO", "START", "0") or session.step == "start":
        session.step, session.data = "category", {}
        db.commit()
        return _menu(db)

    if session.step == "category":
        cats = _categories(db)
        if not text.isdigit() or not 1 <= int(text) <= len(cats):
            return "Please reply with a number from the list.\n" + _menu(db)
        session.data = {"category_code": cats[int(text) - 1].code}
        session.step = "location"
        db.commit()
        return ("Where is the problem? Share your location, send coordinates like 5.6037,-0.1870, "
                "or describe a nearby landmark.")

    if session.step == "location":
        data = dict(session.data)
        m = _COORDS.match(text)
        if m:
            data["latitude"], data["longitude"] = float(m.group(1)), float(m.group(2))
        else:
            data["location_text"] = text[:300]
        session.data, session.step = data, "description"
        db.commit()
        return "Briefly describe the problem."

    if session.step == "description":
        data = dict(session.data)
        english, language = translation.to_english(text[:2000])
        if language:
            session.language = language
        data["description"], data["language"] = english, language
        data["original_description"] = text[:2000] if language not in (None, "en") else None
        session.data, session.step = data, "consent"
        db.commit()
        return "Can we send you updates about this report on this number? Reply 1 for YES, 2 for NO."

    if session.step == "consent":
        if text not in ("1", "2"):
            return "Reply 1 for YES or 2 for NO."
        data = session.data
        consent = text == "1"
        try:
            result = submit_report(db, NormalizedReport(
                category_code=data["category_code"],
                description=data["description"],
                source_channel=channel,
                latitude=data.get("latitude"),
                longitude=data.get("longitude"),
                location_text=data.get("location_text"),
                reporter_contact=sender,
                contact_preference=channel if consent else "none",
                consent_status="given" if consent else "declined",
                language=data.get("language") or session.language or "en",
                original_description=data.get("original_description"),
            ))
        except Exception as exc:  # validation errors from intake → friendly reply, restart
            detail = getattr(exc, "detail", "Something went wrong")
            session.step, session.data = "category", {}
            db.commit()
            return f"Sorry: {detail}. Let's start again.\n" + _menu(db)
        session.step, session.data = "start", {}
        db.commit()
        tid = result.ticket.public_tracking_id
        if result.attached:
            return f"Thank you. This problem is already reported as {tid}; your report was added as a confirmation."
        return f"Thank you. Your tracking ID is {tid}. Send STATUS {tid} any time to check progress."

    session.step = "start"
    db.commit()
    return _menu(db)
