from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (
    ACTIVE_STATUSES,
    Attachment,
    Feedback,
    MicroFixProject,
    Organization,
    Report,
    Role,
    Ticket,
    Track,
    User,
    utcnow,
)
from ..schemas import (
    AssignIn,
    AttachmentOut,
    ContactOut,
    DuplicateOut,
    EventOut,
    MergeIn,
    MicroFixIn,
    MicroFixOut,
    MicroFixTransitionIn,
    NoteIn,
    PartnerReferenceIn,
    PriorityIn,
    ReferPrivateIn,
    ReportIn,
    TicketDetail,
    TicketSummary,
    TransitionIn,
    VerifyIn,
)
from ..security import STAFF, decrypt_contact, encrypt_contact, reporter_reference, require_roles
from ..services import partners
from ..services import tickets as svc
from ..services.triage import aware, duplicate_candidates, refresh_priority
from .. import storage
from ..storage import save_upload
from .serializers import event_out, residents_hidden, sla_state, ticket_detail, ticket_summary

router = APIRouter(tags=["tickets"])

COORD = require_roles(Role.coordinator)
ANY_STAFF = require_roles(*STAFF)


def _load(db: Session, ticket_id: int, user: User) -> Ticket:
    t = db.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "Ticket not found")
    if user.role == Role.responder and t.assigned_organization_id != user.organization_id:
        # Responders only see their own organization's work.
        raise HTTPException(404, "Ticket not found")
    if user.role == Role.steward and not any(r.submitted_by_user_id == user.id for r in t.reports):
        # Stewards only see the reports they submitted for residents.
        raise HTTPException(404, "Ticket not found")
    return t


def _microfix(db: Session, ticket_id: int) -> MicroFixProject | None:
    return db.scalar(select(MicroFixProject).where(MicroFixProject.ticket_id == ticket_id))


@router.get("/tickets", response_model=list[TicketSummary])
def list_tickets(status: str | None = None, zone_id: int | None = None, category_id: int | None = None,
                 organization_id: int | None = None, active_only: bool = False, sla: str | None = None,
                 mine: bool = False, q: str | None = None, limit: int = 200,
                 db: Session = Depends(get_db), user: User = Depends(ANY_STAFF)):
    query = select(Ticket).where(Ticket.merged_into_id.is_(None))
    if user.role == Role.responder:
        query = query.where(Ticket.assigned_organization_id == user.organization_id)
    if user.role == Role.steward:
        query = query.where(Ticket.reports.any(Report.submitted_by_user_id == user.id))
    if status:
        query = query.where(Ticket.status.in_(status.split(",")))
    if active_only:
        query = query.where(Ticket.status.in_([s.value for s in ACTIVE_STATUSES]))
    if zone_id:
        query = query.where(Ticket.zone_id == zone_id)
    if category_id:
        query = query.where(Ticket.category_id == category_id)
    if organization_id:
        query = query.where(Ticket.assigned_organization_id == organization_id)
    if mine:
        query = query.where(or_(Ticket.assigned_user_id == user.id,
                                Ticket.assigned_organization_id == user.organization_id))
    if q:
        like = f"%{q.strip()}%"
        if residents_hidden(user):  # searching the hidden text would reveal it
            query = query.where(Ticket.public_tracking_id.ilike(like))
        else:
            query = query.where(or_(Ticket.public_tracking_id.ilike(like), Ticket.description.ilike(like),
                                    Ticket.location_text.ilike(like), Ticket.partner_reference.ilike(like)))
    rows = db.scalars(query.order_by(Ticket.priority_score.desc(), Ticket.created_at.desc()).limit(min(limit, 500))).all()
    out = [ticket_summary(t, user) for t in rows]
    if sla:
        out = [t for t in out if t.sla_state in sla.split(",")]
    return out


@router.get("/tickets/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(ANY_STAFF)):
    t = _load(db, ticket_id, user)
    fb = db.scalars(select(Feedback).where(Feedback.ticket_id == t.id).order_by(Feedback.id)).all()
    return ticket_detail(t, user, _microfix(db, t.id), fb)


@router.get("/tickets/{ticket_id}/history", response_model=list[EventOut])
def history(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(ANY_STAFF)):
    return [event_out(e) for e in _load(db, ticket_id, user).events]


@router.post("/tickets/{ticket_id}/transition", response_model=TicketDetail)
def change_status(ticket_id: int, body: TransitionIn, db: Session = Depends(get_db),
                  user: User = Depends(require_roles(Role.coordinator, Role.responder, Role.verifier))):
    t = svc.transition(db, _load(db, ticket_id, user), body.to_status, user, body.note,
                       reason_code=body.reason_code, next_update_at=body.next_update_at)
    return ticket_detail(t, user, _microfix(db, t.id))


@router.post("/tickets/{ticket_id}/refer-private", response_model=TicketDetail)
def refer_private(ticket_id: int, body: ReferPrivateIn, db: Session = Depends(get_db), user: User = Depends(COORD)):
    t = svc.refer_private(db, _load(db, ticket_id, user), user, body.note.strip(), body.skill)
    return ticket_detail(t, user, _microfix(db, t.id))


@router.post("/tickets/{ticket_id}/assign", response_model=TicketDetail)
def assign(ticket_id: int, body: AssignIn, db: Session = Depends(get_db), user: User = Depends(COORD)):
    t = svc.assign(db, _load(db, ticket_id, user), organization_id=body.organization_id, user_id=body.user_id,
                   track=body.resolution_track, actor=user, note=body.note, sla_hours=body.sla_hours,
                   asset_class=body.asset_class, test_assignment=body.test_assignment)
    return ticket_detail(t, user, _microfix(db, t.id))


@router.get("/tickets/{ticket_id}/routing")
def routing(ticket_id: int, asset_class: str | None = None, db: Session = Depends(get_db), user: User = Depends(COORD)):
    """What the routing directory says for this ticket, and the kinds of asset it knows for it."""
    t = _load(db, ticket_id, user)
    rule = partners.suggest_route(db, t, asset_class)
    org = db.get(Organization, rule.organization_id) if rule else None
    fallback = t.category.default_organization_id if not rule else None
    return {
        "asset_classes": partners.asset_classes(db, t),
        "suggested_organization_id": rule.organization_id if rule else fallback,
        "source": "directory" if rule else ("category" if fallback else None),
        "rule": None if not rule else {
            "id": rule.id, "organization": org.name if org else None, "asset_class": rule.asset_class,
            "zone_specific": rule.zone_id is not None, "effective_from": rule.effective_from.isoformat(),
            "approval_reference": rule.approval_reference, "notes": rule.notes,
        },
    }


@router.put("/tickets/{ticket_id}/partner-reference", response_model=TicketDetail)
def partner_reference(ticket_id: int, body: PartnerReferenceIn, db: Session = Depends(get_db),
                      user: User = Depends(require_roles(Role.coordinator, Role.responder))):
    t = svc.set_partner_reference(db, _load(db, ticket_id, user), user, body.partner_reference)
    return ticket_detail(t, user, _microfix(db, t.id))


@router.patch("/tickets/{ticket_id}/priority", response_model=TicketDetail)
def set_priority(ticket_id: int, body: PriorityIn, db: Session = Depends(get_db), user: User = Depends(COORD)):
    t = _load(db, ticket_id, user)
    changes = []
    if body.severity is not None:
        changes.append(f"severity {t.severity}→{body.severity}")
        t.severity = body.severity
    if body.context_score is not None:
        changes.append(f"context {t.context_score}→{body.context_score}")
        t.context_score = body.context_score
    if body.clear_override:
        t.priority_overridden = False
        changes.append("override cleared")
    if body.override_score is not None:
        if not (body.reason and body.reason.strip()):
            raise HTTPException(400, "A reason is required to override the priority score")
        t.priority_overridden = True
        t.priority_score = body.override_score
        t.priority_reason = f"Manual override by {user.name}: {body.reason.strip()}"
        changes.append(f"override → {body.override_score}")
    refresh_priority(t)
    svc.add_event(db, t, "priority_changed", user, note="; ".join(changes) + (f" ({body.reason})" if body.reason else ""))
    svc.audit(db, user, "priority_changed", "ticket", t.id, "; ".join(changes))
    db.commit()
    db.refresh(t)
    return ticket_detail(t, user, _microfix(db, t.id))


@router.post("/tickets/{ticket_id}/notes", response_model=EventOut)
def add_note(ticket_id: int, body: NoteIn, db: Session = Depends(get_db), user: User = Depends(ANY_STAFF)):
    t = _load(db, ticket_id, user)
    if user.role == Role.oversight:
        raise HTTPException(403, "Oversight users have read-only access")
    ev = svc.add_event(db, t, "note", user, note=body.note, internal=body.internal)
    db.commit()
    db.refresh(ev)
    return event_out(ev)


@router.post("/tickets/{ticket_id}/confirmations", response_model=TicketDetail)
def add_confirmation(ticket_id: int, body: ReportIn, db: Session = Depends(get_db),
                     user: User = Depends(require_roles(Role.coordinator, Role.steward))):
    """Record another resident confirming this issue (e.g. by phone call), without a new ticket."""
    t = _load(db, ticket_id, user)
    if t.status not in ACTIVE_STATUSES:
        raise HTTPException(409, "Confirmations can only be added to active tickets")
    r = Report(ticket_id=t.id, source_channel="steward" if user.role == Role.steward else "web",
               description=body.description, latitude=body.latitude, longitude=body.longitude,
               location_text=body.location_text, reporter_reference=reporter_reference(body.reporter_contact),
               reporter_contact_encrypted=encrypt_contact(body.reporter_contact),
               contact_preference=body.contact_preference if body.consent_given else "none",
               consent_status="given" if body.consent_given else "not_recorded",
               submitted_by_user_id=user.id, attached_as_confirmation=True)
    db.add(r)
    db.flush()
    db.refresh(t)
    refresh_priority(t)
    svc.add_event(db, t, "confirmation_attached", user, note=f"Confirmation recorded by {user.name}")
    db.commit()
    db.refresh(t)
    return ticket_detail(t, user, _microfix(db, t.id))


@router.post("/tickets/{ticket_id}/attachments", response_model=AttachmentOut)
def upload_attachment(ticket_id: int, file: UploadFile = File(...), kind: str = Form("evidence"),
                      visibility: str = Form("internal"), db: Session = Depends(get_db),
                      user: User = Depends(require_roles(Role.coordinator, Role.responder, Role.steward,
                                                         Role.verifier))):
    t = _load(db, ticket_id, user)
    if kind not in ("photo", "evidence", "document") or visibility not in ("internal", "public"):
        raise HTTPException(400, "Invalid attachment kind or visibility")
    if user.role == Role.responder and not svc.can_act_on(user, t):
        raise HTTPException(403, "This ticket is not assigned to your organization")
    key, ctype = save_upload(file)
    a = Attachment(ticket_id=t.id, storage_key=key, original_name=(file.filename or "")[:300], content_type=ctype,
                   kind=kind, visibility=visibility, uploaded_by=user.id)
    db.add(a)
    svc.add_event(db, t, "attachment_added", user, note=f"{kind} uploaded: {a.original_name}")
    db.commit()
    db.refresh(a)
    return a


@router.get("/tickets/{ticket_id}/attachments/{attachment_id}")
def download_attachment(ticket_id: int, attachment_id: int, db: Session = Depends(get_db),
                        user: User = Depends(ANY_STAFF)):
    t = _load(db, ticket_id, user)
    a = db.get(Attachment, attachment_id)
    if not a or a.ticket_id != t.id or (residents_hidden(user) and a.kind != "evidence"):
        raise HTTPException(404, "Attachment not found")
    disposition = "attachment; filename*=UTF-8''" + quote(a.original_name or "file")
    return Response(storage.read_file(a.storage_key), media_type=a.content_type,
                    headers={"Content-Disposition": disposition, "Cache-Control": "private, no-store"})


@router.post("/tickets/{ticket_id}/verify-closure", response_model=TicketDetail)
def verify(ticket_id: int, body: VerifyIn, db: Session = Depends(get_db),
           user: User = Depends(require_roles(Role.coordinator, Role.verifier))):
    t = _load(db, ticket_id, user)
    mf = _microfix(db, t.id)
    if body.decision == "accept" and mf and mf.status not in ("verified", "closed"):
        raise HTTPException(409, "Verify the micro-fix project before closing this ticket")
    t = svc.verify_closure(db, t, decision=body.decision, actor=user, note=body.note)
    return ticket_detail(t, user, mf)


@router.get("/tickets/{ticket_id}/reports/{report_id}/contact", response_model=ContactOut)
def reveal_contact(ticket_id: int, report_id: int, db: Session = Depends(get_db), user: User = Depends(COORD)):
    """Private reporter contact. Coordinators/admins only; every access is audit-logged."""
    t = _load(db, ticket_id, user)
    r = db.get(Report, report_id)
    if not r or r.ticket_id != t.id:
        raise HTTPException(404, "Report not found")
    svc.audit(db, user, "reporter_contact_viewed", "report", r.id, f"ticket {t.public_tracking_id}")
    db.commit()
    return ContactOut(report_id=r.id, contact=decrypt_contact(r.reporter_contact_encrypted))


# ---------------------------------------------------------------- triage
@router.get("/triage/duplicates", response_model=list[DuplicateOut], tags=["triage"])
def duplicates(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(COORD)):
    t = _load(db, ticket_id, user)
    cands = duplicate_candidates(db, category_id=t.category_id, zone_id=t.zone_id, lat=t.latitude, lng=t.longitude,
                                 description=t.description, location_text=t.location_text, exclude_ticket_id=t.id)
    return [DuplicateOut(ticket_id=c.ticket.id, tracking_id=c.ticket.public_tracking_id, status=c.ticket.status,
                         description=c.ticket.description, distance_m=round(c.distance_m, 1) if c.distance_m is not None else None,
                         text_similarity=round(c.text_similarity, 2), score=c.score, reason=c.reason) for c in cands]


@router.post("/triage/merge", response_model=TicketDetail, tags=["triage"])
def merge(body: MergeIn, db: Session = Depends(get_db), user: User = Depends(COORD)):
    src, tgt = _load(db, body.source_ticket_id, user), _load(db, body.target_ticket_id, user)
    t = svc.merge(db, src, tgt, user, body.note)
    return ticket_detail(t, user, _microfix(db, t.id))


@router.post("/triage/{ticket_id}/not-duplicate", response_model=TicketDetail, tags=["triage"])
def not_duplicate(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(COORD)):
    t = _load(db, ticket_id, user)
    t.possible_duplicate = False
    svc.add_event(db, t, "marked_unrelated", user, note="Coordinator confirmed this is not a duplicate")
    db.commit()
    db.refresh(t)
    return ticket_detail(t, user, _microfix(db, t.id))


# ---------------------------------------------------------------- micro-fix (Track B)
MF_FLOW = {
    "proposed": {"approved": {Role.coordinator}},
    "approved": {"in_progress": {Role.responder, Role.coordinator}},
    "in_progress": {"submitted": {Role.responder, Role.coordinator}},
    "submitted": {"verified": {Role.coordinator, Role.verifier}, "in_progress": {Role.coordinator, Role.verifier}},
    "verified": {"closed": {Role.coordinator}},
}


@router.post("/tickets/{ticket_id}/microfix", response_model=MicroFixOut, tags=["micro-fix"])
def create_microfix(ticket_id: int, body: MicroFixIn, db: Session = Depends(get_db), user: User = Depends(COORD)):
    t = _load(db, ticket_id, user)
    if t.resolution_track != Track.community:
        raise HTTPException(409, "Assign the ticket to Track B (community micro-fix) first")
    if _microfix(db, t.id):
        raise HTTPException(409, "This ticket already has a micro-fix project")
    team = db.get(Organization, body.owner_team_id)
    if not team or team.type != "zone_team":
        raise HTTPException(400, "The owner must be an approved zone team")
    mf = MicroFixProject(ticket_id=t.id, zone_id=t.zone_id, **body.model_dump())
    db.add(mf)
    svc.add_event(db, t, "microfix_created", user,
                  note=f"Micro-fix proposed: cap {body.budget_cap}, funding {body.funding_source}")
    db.commit()
    db.refresh(mf)
    return mf


@router.post("/tickets/{ticket_id}/microfix/transition", response_model=MicroFixOut, tags=["micro-fix"])
def microfix_transition(ticket_id: int, body: MicroFixTransitionIn, db: Session = Depends(get_db),
                        user: User = Depends(require_roles(Role.coordinator, Role.responder, Role.verifier))):
    t = _load(db, ticket_id, user)
    mf = _microfix(db, t.id)
    if not mf:
        raise HTTPException(404, "No micro-fix project for this ticket")
    roles = MF_FLOW.get(mf.status, {}).get(body.to_status)
    if roles is None:
        raise HTTPException(409, f"Cannot move micro-fix from '{mf.status}' to '{body.to_status}'")
    if user.role != Role.admin and user.role not in {r.value for r in roles}:
        raise HTTPException(403, "Your role cannot make this change")
    if body.to_status == "submitted":
        if body.actual_cost is None:
            raise HTTPException(400, "Record the actual cost when submitting the work")
        if body.actual_cost > mf.budget_cap:
            raise HTTPException(400, "Actual cost exceeds the approved budget cap; get a new approval first")
        mf.actual_cost = body.actual_cost
    if body.to_status == "verified":
        if t.resolved_by_user_id == user.id:
            raise HTTPException(403, "The person who resolved the work cannot verify it")
        # Funds are released only once verification rules are satisfied.
        mf.funds_released = True
    frm = mf.status
    mf.status = body.to_status
    svc.add_event(db, t, "microfix_status", user, note=f"Micro-fix {frm} → {body.to_status}"
                  + (" (funds released)" if body.to_status == "verified" else ""))
    svc.audit(db, user, "microfix_status", "microfix", mf.id, f"{frm}->{body.to_status}")
    db.commit()
    db.refresh(mf)
    return mf
