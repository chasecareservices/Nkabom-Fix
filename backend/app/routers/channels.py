"""Provider webhooks (WhatsApp Cloud API) and the scheduled SLA check."""
import hmac
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..adapters import staff_commands, whatsapp
from ..adapters.messaging import get_session, handle_message, handle_photo
from ..config import settings
from ..db import get_db
from ..models import ProcessedMessage, utcnow
from ..services import translation
from ..services.tickets import run_escalations

log = logging.getLogger("nkabom.channels")
router = APIRouter(tags=["channels"])

UNSUPPORTED = ("Sorry, we can only read text, photos and shared locations here. "
               "Reply MENU to report a problem or STATUS <tracking ID> to check one.")


@router.get("/channels/whatsapp/webhook", response_class=PlainTextResponse)
def whatsapp_verify(request: Request):
    """Meta calls this once when you save the webhook URL in the app dashboard."""
    q = request.query_params
    token = q.get("hub.verify_token") or ""
    if (q.get("hub.mode") == "subscribe" and settings.whatsapp_verify_token
            and hmac.compare_digest(token, settings.whatsapp_verify_token)):
        return q.get("hub.challenge", "")
    raise HTTPException(403, "Verification failed")


@router.post("/channels/whatsapp/webhook")
async def whatsapp_inbound(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    if not whatsapp.verify_signature(raw, request.headers.get("x-hub-signature-256")):
        raise HTTPException(403, "Invalid signature")
    try:
        payload = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Invalid JSON") from None
    # The database and Graph API calls below block, so run them off the event loop.
    return {"handled": await run_in_threadpool(_process_whatsapp, db, payload)}


def _process_whatsapp(db: Session, payload: dict) -> int:
    handled = 0
    for msg in whatsapp.parse_webhook(payload):
        # Meta retries deliveries it thinks failed: handle each message ID once.
        db.add(ProcessedMessage(provider="whatsapp", message_id=msg.message_id))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        try:
            staff = (staff_commands.find_staff(db, msg.sender)
                     if staff_commands.is_staff_message(msg.kind, msg.text) else None)
            if staff:
                session = get_session(db, "whatsapp", msg.sender)
                session.last_inbound_at = utcnow()  # keeps the 24 h window open for their job alerts
                db.commit()
                reply = staff_commands.handle(db, staff, session, msg.kind, msg.text, msg.media_id)
            elif msg.kind == "image":
                reply = handle_photo(db, "whatsapp", msg.sender, msg.media_id or "", msg.text)
            elif msg.kind == "other" or not msg.text:
                session = get_session(db, "whatsapp", msg.sender)
                session.last_inbound_at = utcnow()
                db.commit()
                reply = translation.from_english(UNSUPPORTED, session.language)
            else:
                reply = handle_message(db, "whatsapp", msg.sender, msg.text)
        except Exception:  # never make Meta retry because of our error; log without message content
            db.rollback()
            log.exception("WhatsApp message handling failed")
            reply = "Sorry, something went wrong. Please try again, or reply MENU to start over."
        ok, error = whatsapp.send(msg.sender, reply, use_template=False)
        if not ok:
            log.warning("WhatsApp reply not sent: %s", error)
        handled += 1
    # Status callbacks (sent/delivered/read) arrive here too; they need no action.
    return handled


@router.get("/cron/escalations")
@router.post("/cron/escalations")
def cron_escalations(request: Request, db: Session = Depends(get_db)):
    """SLA reminders and escalations, called on a schedule (Vercel Cron or GitHub Actions)."""
    expected = f"Bearer {settings.cron_secret}"
    given = request.headers.get("authorization") or ""
    if not settings.cron_secret or not hmac.compare_digest(given, expected):
        raise HTTPException(401, "Unauthorized")
    return {"ok": True, "counts": run_escalations(db)}
