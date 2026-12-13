import csv
import io
from datetime import datetime, timedelta
from statistics import median

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ACTIVE_STATUSES, Category, Feedback, Notification, Report, Role, Ticket, TicketStatus as S, User, utcnow
from ..ratelimit import public_rate_limit
from ..schemas import AffectedIn, AffectedOut, FeedbackIn, NotificationOut, PublicIssue, PublicTrack
from ..security import STAFF, require_roles
from ..services import metrics as metrics_svc
from ..services.tickets import record_feedback, resident_reopen, run_escalations, set_affected
from ..services.triage import affected_count, aware, unique_confirmations
from .serializers import sla_state

router = APIRouter()

STATUS_LABELS = {
    "new": "Received", "needs_review": "Being reviewed", "assigned": "Assigned to a team",
    "accepted": "Accepted by the team", "in_progress": "Work in progress", "waiting_info": "On hold",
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


@router.get("/metrics/partners", tags=["metrics"])
def partner_review(days: int = Query(default=30, ge=1, le=366), db: Session = Depends(get_db),
                   _: User = Depends(require_roles(Role.coordinator, Role.oversight))):
    """Monthly partner review: stage measures per partner. Rates need at least 5 tickets."""
    from ..services import partners

    now = utcnow()
    return {"days": days, "min_sample": partners.MIN_SAMPLE,
            "partners": partners.partner_review(db, now - timedelta(days=days), now)}


@router.get("/metrics/export.csv", tags=["metrics"])
def export_csv(db: Session = Depends(get_db), _: User = Depends(require_roles(Role.coordinator, Role.oversight))):
    """Ticket-level export without personal data (no contacts, no exact coordinates, no free text)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["tracking_id", "category", "zone", "channel", "status", "track", "organization", "priority",
                "confirmations", "affected", "created_at", "sla_due_at", "closed_at", "sla_state", "reopen_count"])
    for t in db.scalars(select(Ticket).where(Ticket.merged_into_id.is_(None)).order_by(Ticket.id)).all():
        w.writerow([t.public_tracking_id, t.category.name, t.zone.code, t.source_channel, t.status,
                    t.resolution_track or "", t.assigned_organization.name if t.assigned_organization else "",
                    t.priority_score, unique_confirmations(t), affected_count(t), aware(t.created_at).isoformat(),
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
    return [PublicIssue(category=t.category.name, category_code=t.category.code,
                        approximate_location=t.approximate_public_location, zone=t.zone.name,
                        status=STATUS_LABELS.get(t.status, t.status), status_code=t.status,
                        reported_on=aware(t.created_at).date().isoformat(),
                        confirmations=unique_confirmations(t), ref=t.public_ref, affected=affected_count(t),
                        is_open=t.status in ACTIVE_STATUSES) for t in rows]


def _public_ticket(db: Session, ref: str) -> Ticket:
    """A ticket shown on the public issues page, by its opaque public id (merged tickets lead to the target)."""
    t = db.scalar(select(Ticket).where(Ticket.public_ref == ref))
    if t and t.merged_into_id:
        t = db.get(Ticket, t.merged_into_id)
    if not t or t.category.sensitive or t.privacy_level != "standard" or t.status == S.rejected:
        raise HTTPException(404, "We could not find that problem. Refresh the page and try again.")
    return t


@router.post("/public/issues/{ref}/affected", response_model=AffectedOut, tags=["public"],
             dependencies=[Depends(public_rate_limit)])
def affects_me_too(ref: str, body: AffectedIn, db: Session = Depends(get_db)):
    """'This affects me too' (or undo). One per device per problem; raises its priority a little."""
    t = _public_ticket(db, ref)
    changed = set_affected(db, t, body.device_id, body.affected)
    return AffectedOut(affected=affected_count(t), changed=changed)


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
    rated = db.scalar(select(Feedback.id).where(Feedback.ticket_id == t.id, Feedback.respondent_key == "web")) is not None
    return PublicTrack(tracking_id=t.public_tracking_id, category=t.category.name, category_code=t.category.code, status=t.status,
                       status_label=STATUS_LABELS.get(t.status, t.status),
                       reported_on=aware(t.created_at).date().isoformat(),
                       last_update=aware(t.updated_at).isoformat(), history=hist,
                       can_rate=t.status == S.closed, rated=rated,
                       confirmations=unique_confirmations(t), affected=affected_count(t))


class ReopenIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


@router.post("/public/track/{tracking_id}/reopen", response_model=PublicTrack, tags=["public"],
             dependencies=[Depends(public_rate_limit)])
def reopen(tracking_id: str, body: ReopenIn, db: Session = Depends(get_db)):
    resident_reopen(db, _by_tracking(db, tracking_id), body.reason)
    return track(tracking_id, db)


@router.post("/public/track/{tracking_id}/feedback", response_model=PublicTrack, tags=["public"],
             dependencies=[Depends(public_rate_limit)])
def feedback(tracking_id: str, body: FeedbackIn, db: Session = Depends(get_db)):
    """Satisfaction rating from the tracking page. The tracking ID is only known to the reporter."""
    record_feedback(db, _by_tracking(db, tracking_id), rating=body.rating, comment=body.comment, channel="web",
                    respondent_key="web")
    return track(tracking_id, db)


@router.get("/public/summary", tags=["public"], dependencies=[Depends(public_rate_limit)])
def weekly_summary(weeks_ago: int = 0, db: Session = Depends(get_db)):
    """Anonymized 7-day summary for publishing (pilot plan, weeks 2-4). Sensitive categories are excluded."""
    weeks_ago = max(0, min(weeks_ago, 52))
    end = utcnow() - timedelta(days=7 * weeks_ago)
    start = end - timedelta(days=7)
    public = (select(Ticket).join(Category)
              .where(Category.sensitive.is_(False), Ticket.privacy_level == "standard", Ticket.merged_into_id.is_(None)))
    tickets = db.scalars(public).all()

    def within(dt):
        return dt is not None and start <= aware(dt) < end

    ids = {t.id for t in tickets}
    reports = [r for r in db.scalars(select(Report).where(Report.ticket_id.in_(ids))).all() if within(r.created_at)] if ids else []
    new = [t for t in tickets if within(t.created_at)]
    fixed = [t for t in tickets if t.status == S.closed and within(t.closed_at)]
    open_now = [t for t in tickets if t.status in ACTIVE_STATUSES and aware(t.created_at) < end]
    days = [(aware(t.closed_at) - aware(t.created_at)).total_seconds() / 86400 for t in fixed]
    ratings = [f.rating for f in db.scalars(select(Feedback).where(Feedback.ticket_id.in_({t.id for t in fixed}))).all()] if fixed else []

    cats: dict[str, dict] = {}
    for t in new:
        cats.setdefault(t.category.name, {"category": t.category.name, "reported": 0, "fixed": 0})["reported"] += 1
    for t in fixed:
        cats.setdefault(t.category.name, {"category": t.category.name, "reported": 0, "fixed": 0})["fixed"] += 1
    return {
        "period_start": start.date().isoformat(),
        "period_end": (end - timedelta(seconds=1)).date().isoformat(),
        "reports_received": len(reports),
        "new_issues": len(new),
        "issues_fixed": len(fixed),
        "open_issues": len(open_now),
        "median_days_to_fix": round(median(days), 1) if days else None,
        "average_rating": round(sum(ratings) / len(ratings), 1) if ratings else None,
        "ratings_count": len(ratings),
        "by_category": sorted(cats.values(), key=lambda c: -(c["reported"] + c["fixed"])),
    }
