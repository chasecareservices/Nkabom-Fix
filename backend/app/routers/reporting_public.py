import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ACTIVE_STATUSES, Category, Notification, Role, Ticket, TicketStatus as S, User
from ..ratelimit import public_rate_limit
from ..schemas import NotificationOut, PublicIssue, PublicTrack
from ..security import STAFF, require_roles
from ..services import metrics as metrics_svc
from ..services.tickets import resident_reopen, run_escalations
from ..services.triage import aware, unique_confirmations
from .serializers import sla_state

router = APIRouter()

STATUS_LABELS = {
    "new": "Received", "needs_review": "Being reviewed", "assigned": "Assigned to a team",
    "accepted": "Accepted by the team", "in_progress": "Work in progress", "waiting_info": "Waiting for information",
    "resolved_pending_verification": "Reported fixed — being verified", "closed": "Verified fixed",
    "reopened": "Reopened", "rejected": "Not actionable",
}
# Resident-facing history: only these events, and never notes (notes may be internal).
PUBLIC_EVENTS = {"created", "assigned", "status_changed", "closure_verified", "verification_failed",
                 "resident_reopen_request", "more_evidence_requested", "responder_declined"}


# ---------------------------------------------------------------- metrics (staff)
@router.get("/metrics/summary", tags=["metrics"])
def summary(zone_id: int | None = None, category_id: int | None = None, organization_id: int | None = None,
            date_from: datetime | None = None, date_to: datetime | None = None, db: Session = Depends(get_db),
            _: User = Depends(require_roles(Role.coordinator, Role.oversight))):
    return metrics_svc.summary(db, zone_id=zone_id, category_id=category_id, organization_id=organization_id,
                               date_from=date_from, date_to=date_to)


@router.get("/metrics/export.csv", tags=["metrics"])
def export_csv(db: Session = Depends(get_db), _: User = Depends(require_roles(Role.coordinator, Role.oversight))):
    """Ticket-level export without personal data (no contacts, no exact coordinates, no free text)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["tracking_id", "category", "zone", "channel", "status", "track", "organization", "priority",
                "confirmations", "created_at", "sla_due_at", "closed_at", "sla_state", "reopen_count"])
    for t in db.scalars(select(Ticket).where(Ticket.merged_into_id.is_(None)).order_by(Ticket.id)).all():
        w.writerow([t.public_tracking_id, t.category.name, t.zone.code, t.source_channel, t.status,
                    t.resolution_track or "", t.assigned_organization.name if t.assigned_organization else "",
                    t.priority_score, unique_confirmations(t), aware(t.created_at).isoformat(),
                    aware(t.sla_due_at).isoformat() if t.sla_due_at else "",
                    aware(t.closed_at).isoformat() if t.closed_at else "", sla_state(t), t.reopen_count])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=tickets.csv"})


# ---------------------------------------------------------------- admin / ops
@router.post("/admin/run-escalations", tags=["admin"])
def trigger_escalations(db: Session = Depends(get_db), _: User = Depends(require_roles(Role.coordinator))):
    return run_escalations(db)


@router.get("/notifications", response_model=list[NotificationOut], tags=["admin"])
def outbox(ticket_id: int | None = None, limit: int = 100, db: Session = Depends(get_db),
           user: User = Depends(require_roles(*STAFF))):
    q = select(Notification)
    if user.role != Role.admin and user.role != Role.coordinator:
        q = q.where(Notification.audience != "resident")
    if ticket_id:
        q = q.where(Notification.ticket_id == ticket_id)
    return db.scalars(q.order_by(Notification.id.desc()).limit(min(limit, 500))).all()


# ---------------------------------------------------------------- public, anonymized
@router.get("/public/issues", response_model=list[PublicIssue], tags=["public"],
            dependencies=[Depends(public_rate_limit)])
def public_issues(status: str | None = None, category: str | None = None, limit: int = 200,
                  db: Session = Depends(get_db)):
    q = (select(Ticket).join(Category)
         .where(Category.sensitive.is_(False), Ticket.privacy_level == "standard",
                Ticket.merged_into_id.is_(None), Ticket.status != S.rejected))
    if status == "open":
        q = q.where(Ticket.status.in_([s.value for s in ACTIVE_STATUSES]))
    elif status == "closed":
        q = q.where(Ticket.status == S.closed)
    if category:
        q = q.where(Category.code == category)
    rows = db.scalars(q.order_by(Ticket.created_at.desc()).limit(min(limit, 500))).all()
    # Strict field allow-list: nothing here can carry personal data.
    return [PublicIssue(tracking_id=t.public_tracking_id, category=t.category.name,
                        approximate_location=t.approximate_public_location, zone=t.zone.name,
                        status=STATUS_LABELS.get(t.status, t.status),
                        reported_on=aware(t.created_at).date().isoformat(),
                        confirmations=unique_confirmations(t)) for t in rows]


def _by_tracking(db: Session, tracking_id: str) -> Ticket:
    t = db.scalar(select(Ticket).where(Ticket.public_tracking_id == tracking_id.strip().upper()))
    if not t:
        raise HTTPException(404, "No report found with that tracking ID")
    if t.merged_into_id:
        t = db.get(Ticket, t.merged_into_id)
    return t


@router.get("/public/track/{tracking_id}", response_model=PublicTrack, tags=["public"],
            dependencies=[Depends(public_rate_limit)])
def track(tracking_id: str, db: Session = Depends(get_db)):
    t = _by_tracking(db, tracking_id)
    hist = [{"date": aware(e.created_at).isoformat(), "status": STATUS_LABELS.get(e.to_status or "", "")}
            for e in t.events if e.event_type in PUBLIC_EVENTS and e.to_status]
    return PublicTrack(tracking_id=t.public_tracking_id, category=t.category.name, status=t.status,
                       status_label=STATUS_LABELS.get(t.status, t.status),
                       reported_on=aware(t.created_at).date().isoformat(),
                       last_update=aware(t.updated_at).isoformat(), history=hist)


class ReopenIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


@router.post("/public/track/{tracking_id}/reopen", response_model=PublicTrack, tags=["public"],
             dependencies=[Depends(public_rate_limit)])
def reopen(tracking_id: str, body: ReopenIn, db: Session = Depends(get_db)):
    resident_reopen(db, _by_tracking(db, tracking_id), body.reason)
    return track(tracking_id, db)
