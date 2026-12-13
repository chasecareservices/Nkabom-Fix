"""Pilot scorecard metrics (docs/04_PILOT_OPERATIONS_PLAN.md). No personal data is returned."""
from collections import Counter
from datetime import datetime
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import ACTIVE_STATUSES, Feedback, Report, Ticket, TicketStatus as S, utcnow
from .triage import aware


def _hours(a: datetime, b: datetime) -> float:
    return (aware(b) - aware(a)).total_seconds() / 3600


def summary(db: Session, *, zone_id: int | None = None, category_id: int | None = None,
            organization_id: int | None = None, date_from: datetime | None = None,
            date_to: datetime | None = None) -> dict:
    q = select(Ticket).where(Ticket.is_test.is_(False))  # trial runs with partners are not pilot results
    if zone_id:
        q = q.where(Ticket.zone_id == zone_id)
    if category_id:
        q = q.where(Ticket.category_id == category_id)
    if organization_id:
        q = q.where(Ticket.assigned_organization_id == organization_id)
    if date_from:
        q = q.where(Ticket.created_at >= date_from)
    if date_to:
        q = q.where(Ticket.created_at <= date_to)
    all_tickets = db.scalars(q).all()
    # Merged-away tickets are not unique work items; their reports now live on the target.
    tickets = [t for t in all_tickets if t.merged_into_id is None]
    ticket_ids = {t.id for t in tickets}
    reports = db.scalars(select(Report).where(Report.ticket_id.in_(ticket_ids))).all() if ticket_ids else []

    n_reports = len(reports)
    attached = sum(1 for r in reports if r.attached_as_confirmation)
    now = utcnow()

    first_resp = [_hours(t.created_at, t.first_response_at) for t in tickets if t.first_response_at]
    closed = [t for t in tickets if t.status == S.closed and t.closed_at]
    closure = [_hours(t.created_at, t.closed_at) for t in closed]
    with_sla = [t for t in closed if t.sla_due_at]
    on_time = sum(1 for t in with_sla if aware(t.closed_at) <= aware(t.sla_due_at))
    overdue_open = [t for t in tickets if t.status in ACTIVE_STATUSES and t.sla_due_at and aware(t.sla_due_at) < now]
    routed = sum(1 for t in tickets if t.assigned_organization_id)

    def by(attr_fn):
        return dict(Counter(attr_fn(t) for t in tickets))

    track_outcomes = {}
    for track in ("A", "B"):
        tt = [t for t in tickets if t.resolution_track == track]
        track_outcomes[track] = {"tickets": len(tt), "closed": sum(1 for t in tt if t.status == S.closed)}

    closed_ids = {t.id for t in closed}
    fb = db.scalars(select(Feedback).where(Feedback.ticket_id.in_(closed_ids))).all() if closed_ids else []
    rated_tickets = {f.ticket_id for f in fb}
    satisfaction = {
        "responses": len(fb),
        "average_rating": round(sum(f.rating for f in fb) / len(fb), 2) if fb else None,
        "satisfied_rate": round(sum(1 for f in fb if f.rating >= 4) / len(fb), 3) if fb else None,
        "response_rate": round(len(rated_tickets) / len(closed), 3) if closed else None,
        "ratings": {str(k): sum(1 for f in fb if f.rating == k) for k in range(1, 6)},
    }

    cost = settings.pilot_operating_cost
    return {
        "reports_received": n_reports,
        "unique_tickets": len(tickets),
        "duplicate_rate": round(attached / n_reports, 3) if n_reports else 0.0,
        "routing_success_rate": round(routed / len(tickets), 3) if tickets else 0.0,
        "reports_by_channel": dict(Counter(r.source_channel for r in reports)),
        "tickets_by_status": by(lambda t: t.status),
        "tickets_by_zone": by(lambda t: t.zone.name),
        "tickets_by_category": by(lambda t: t.category.name),
        "tickets_by_responder": by(lambda t: t.assigned_organization.name if t.assigned_organization else "Unassigned"),
        "median_first_response_hours": round(median(first_resp), 2) if first_resp else None,
        "median_closure_hours": round(median(closure), 2) if closure else None,
        "closed_tickets": len(closed),
        "sla_compliance_rate": round(on_time / len(with_sla), 3) if with_sla else None,
        "overdue_open_tickets": len(overdue_open),
        "reopened_tickets": sum(1 for t in tickets if t.reopen_count > 0),
        "track_outcomes": track_outcomes,
        "satisfaction": satisfaction,
        "cost_per_report": round(cost / n_reports, 2) if cost and n_reports else None,
        "cost_per_closed_ticket": round(cost / len(closed), 2) if cost and closed else None,
        "definitions": {
            "duplicate_rate": "Reports attached to an existing ticket ÷ all reports",
            "first_response": "Ticket creation → responder accepts the ticket",
            "closure": "Ticket creation → verified closure",
            "sla_compliance": "Closed tickets closed on or before their SLA deadline ÷ closed tickets with an SLA",
            "satisfied_rate": "Ratings of 4 or 5 ÷ all ratings (1–5) given after verified closure",
        },
    }
