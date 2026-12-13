"""Channel adapters. Each turns its input into a NormalizedReport and calls the same intake service."""
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..adapters.messaging import handle_message
from ..db import get_db
from ..models import Attachment, Channel, Role, User
from ..ratelimit import public_rate_limit
from ..schemas import IntakeOut, MessageIn, MessageOut, ReportIn, StewardReportIn
from ..security import require_roles
from ..services.tickets import IntakeResult, NormalizedReport, report_by_client_ref, submit_report
from ..storage import save_upload

router = APIRouter(tags=["intake"])


def _parse(model, raw: str):
    try:
        return model.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(422, f"Invalid report data: {exc}")


def _store_photo(photo: UploadFile | None) -> tuple[str, str, str] | None:
    """Validate and store before the ticket exists, so a bad file never leaves a half-submitted report."""
    if photo is None or not photo.filename:
        return None
    key, ctype = save_upload(photo)
    return key, ctype, photo.filename[:300]


def _attach_photo(db: Session, result: IntakeResult, stored: tuple[str, str, str] | None, user: User | None):
    if stored is None:
        return
    key, ctype, name = stored
    db.add(Attachment(ticket_id=result.ticket.id, storage_key=key, original_name=name,
                      content_type=ctype, kind="photo", visibility="internal",
                      uploaded_by=user.id if user else None))
    db.commit()


def _out(result: IntakeResult) -> IntakeOut:
    tid = result.ticket.public_tracking_id
    msg = (f"This problem was already reported. Your report was added to {tid} as a confirmation."
           if result.attached else f"Thank you. Your tracking ID is {tid}. Keep it to check progress.")
    return IntakeOut(tracking_id=tid, attached_to_existing=result.attached, status=result.ticket.status, message=msg)


def _already_sent(db: Session, client_ref: str | None) -> IntakeOut | None:
    """The same report sent again (offline queue, or the answer was lost on a weak connection)."""
    report = report_by_client_ref(db, client_ref)
    if report is None:
        return None
    return _out(IntakeResult(report.ticket, report, report.attached_as_confirmation))


def _submit(db: Session, data: NormalizedReport) -> IntakeResult | IntakeOut:
    try:
        return submit_report(db, data)
    except IntegrityError:
        # Two copies of one report arrived at once and the other was stored first.
        db.rollback()
        again = _already_sent(db, data.client_ref)
        if again is None:
            raise
        return again


@router.post("/reports", response_model=IntakeOut, dependencies=[Depends(public_rate_limit)])
def resident_report(data: str = Form(..., description="JSON-encoded ReportIn"),
                    photo: UploadFile | None = File(default=None), db: Session = Depends(get_db)):
    """Resident web form (no account needed)."""
    body: ReportIn = _parse(ReportIn, data)
    if (done := _already_sent(db, body.client_ref)) is not None:
        return done
    stored = _store_photo(photo)
    result = _submit(db, NormalizedReport(
        category_code=body.category_code, description=body.description, source_channel=Channel.web,
        latitude=body.latitude, longitude=body.longitude, location_text=body.location_text,
        # Coordinates decide the area when they are shared; the area picker only counts without them.
        zone_code=body.zone_code if body.latitude is None else None,
        reporter_contact=body.reporter_contact,
        contact_preference=body.contact_preference if body.consent_given else "none",
        consent_status="given" if body.consent_given else ("declined" if body.reporter_contact else "not_recorded"),
        client_ref=body.client_ref,
    ))
    if isinstance(result, IntakeOut):
        return result
    _attach_photo(db, result, stored, None)
    return _out(result)


@router.post("/steward/reports", response_model=IntakeOut)
def steward_report(data: str = Form(..., description="JSON-encoded StewardReportIn"),
                   photo: UploadFile | None = File(default=None), db: Session = Depends(get_db),
                   user: User = Depends(require_roles(Role.steward, Role.coordinator))):
    """Proxy report: the steward is recorded as submitter, not as the affected resident."""
    body: StewardReportIn = _parse(StewardReportIn, data)
    if (done := _already_sent(db, body.client_ref)) is not None:
        return done
    stored = _store_photo(photo)
    result = _submit(db, NormalizedReport(
        category_code=body.category_code, description=body.description, source_channel=Channel.steward,
        latitude=body.latitude, longitude=body.longitude, location_text=body.location_text,
        zone_code=body.zone_code, reporter_contact=body.reporter_contact,
        contact_preference=body.contact_preference if body.consent_recorded == "given" else "none",
        consent_status=body.consent_recorded, submitted_by=user, client_ref=body.client_ref,
    ))
    if isinstance(result, IntakeOut):
        return result
    _attach_photo(db, result, stored, user)
    return _out(result)


@router.post("/channels/mock/inbound", response_model=MessageOut, dependencies=[Depends(public_rate_limit)])
def mock_inbound(body: MessageIn, db: Session = Depends(get_db)):
    """Simulated WhatsApp/USSD inbound message. A real provider webhook will call handle_message the same way."""
    return MessageOut(reply=handle_message(db, body.channel, body.sender, body.text))
