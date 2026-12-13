"""Partners v2: how work moves between Nkabom Fix and the organisations that fix things.

- Reason codes: a decline, a hold (waiting_info) and a rejection each carry a reason from a fixed list,
  so monthly reviews can count them.
- Readiness: a partner takes real tickets only after every checklist item is ticked. Until then a
  coordinator can only send it test tickets.
- Routing directory: rules say which organisation receives a category in a zone, optionally for one
  kind of asset. A ticket keeps a copy of the rule that applied when it was assigned.
- Contacts: named people at each partner. Escalation contacts are told when a stage is missed.
- Partner review: monthly measures per partner, with small numbers held back.
"""
from collections import Counter
from datetime import date, datetime, timedelta
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Feedback,
    Organization,
    PartnerContact,
    RouteRule,
    Ticket,
    TicketEvent,
    TicketStatus as S,
    User,
    utcnow,
)
from .triage import aware

# ---------------------------------------------------------------- reason codes
DECLINE_REASONS: dict[str, str] = {
    "wrong_owner": "Not our asset or area (wrong owner)",
    "outside_mandate": "Not a service we provide",
    "duplicate": "Already reported to us",
    "not_a_fault": "Nothing to fix",
    "need_details": "Need more details before we can accept",
    "other": "Other (explain in the note)",
}
HOLD_REASONS: dict[str, str] = {
    "awaiting_resident": "Waiting for details from the resident",
    "access_needed": "Need access to the site",
    "contractor_scheduled": "Contractor booked",
    "materials_unavailable": "Waiting for materials",
    "budget_approval": "Waiting for budget approval",
    "wrong_owner": "Another owner must act first",
    "weather": "Weather or safety",
    "emergency_priority": "Crew moved to an emergency",
    "other": "Other (explain in the note)",
}
REJECT_REASONS: dict[str, str] = {
    "not_actionable": "Not actionable (nothing to fix)",
    "duplicate": "Duplicate report",
    "outside_area": "Outside the area we cover",
    "private_property": "On private property",
    "not_genuine": "Not a genuine report",
    "other": "Other (explain in the note)",
}


def reasons_for(to_status: str, from_status: str | None = None) -> dict[str, str] | None:
    """The reason list a status change needs, or None when it needs no reason."""
    if to_status == S.needs_review and from_status == S.assigned:
        return DECLINE_REASONS
    if to_status == S.waiting_info:
        return HOLD_REASONS
    if to_status == S.rejected:
        return REJECT_REASONS
    return None


def reason_label(code: str | None, event_type: str, to_status: str | None) -> str | None:
    """The words for a reason code; the same code can mean different things in different lists."""
    if not code:
        return None
    if event_type == "responder_declined":
        options = DECLINE_REASONS
    elif to_status == S.waiting_info:
        options = HOLD_REASONS
    else:
        options = REJECT_REASONS
    return options.get(code, code.replace("_", " "))

# How long a hold lasts before the coordinator is asked to chase it, when no date is given.
DEFAULT_HOLD_DAYS = 3

# ---------------------------------------------------------------- readiness
READINESS: dict[str, str] = {
    "agreement_signed": "Partnership agreement signed",
    "schedule_agreed": "Service schedule agreed (categories, areas, targets)",
    "focal_people": "Dispatch and responder contacts named",
    "escalation_contact": "Escalation contact named",
    "backup_contact": "Backup contact named",
    "staff_trained": "Staff trained on Nkabom Fix",
    "test_passed": "A test ticket went through end to end",
}


def is_ready(org: Organization) -> bool:
    r = org.readiness or {}
    return all(r.get(k) for k in READINESS)


def set_readiness(org: Organization, ticked: dict[str, bool]) -> None:
    was = is_ready(org)
    org.readiness = {k: bool(ticked.get(k)) for k in READINESS}
    now_ready = is_ready(org)
    if now_ready and not was:
        org.ready_since = utcnow()
    elif not now_ready:
        org.ready_since = None


CONTACT_ROLES: dict[str, str] = {
    "service_owner": "Accountable service owner",
    "dispatch": "Dispatch focal person",
    "responder": "Operational responder",
    "escalation": "Escalation focal person",
    "backup": "Backup contact",
}


# ---------------------------------------------------------------- routing directory
def matching_rules(db: Session, category_id: int, zone_id: int | None, on: date | None = None) -> list[RouteRule]:
    on = on or utcnow().date()
    rules = db.scalars(select(RouteRule).where(RouteRule.category_id == category_id,
                                               RouteRule.active.is_(True))).all()
    return [r for r in rules if r.effective_from <= on and (r.zone_id is None or r.zone_id == zone_id)]


def suggest_route(db: Session, ticket: Ticket, asset_class: str | None = None) -> RouteRule | None:
    """The most specific rule in force: a zone match beats an all-zones rule, an asset match beats an
    any-asset rule, and the newest rule wins a tie."""
    wanted = (asset_class or "").strip().lower() or None
    best, best_key = None, None
    for r in matching_rules(db, ticket.category_id, ticket.zone_id):
        rule_asset = (r.asset_class or "").strip().lower() or None
        if rule_asset is not None and rule_asset != wanted:
            continue
        key = (r.zone_id is not None, rule_asset is not None, r.effective_from, r.id)
        if best_key is None or key > best_key:
            best, best_key = r, key
    return best


def asset_classes(db: Session, ticket: Ticket) -> list[str]:
    seen = {r.asset_class.strip() for r in matching_rules(db, ticket.category_id, ticket.zone_id) if r.asset_class}
    return sorted(seen, key=str.lower)


def route_snapshot(rule: RouteRule | None, org: Organization, followed: bool) -> dict:
    return {
        "rule_id": rule.id if rule else None,
        "organization": org.name,
        "asset_class": rule.asset_class if rule else None,
        "effective_from": rule.effective_from.isoformat() if rule else None,
        "approval_reference": rule.approval_reference if rule else None,
        "followed_directory": followed,
        "recorded_at": utcnow().isoformat(),
    }


# ---------------------------------------------------------------- contacts
def contacts(db: Session, org_id: int | None, *roles: str) -> list[PartnerContact]:
    if not org_id:
        return []
    q = select(PartnerContact).where(PartnerContact.organization_id == org_id, PartnerContact.active.is_(True))
    if roles:
        q = q.where(PartnerContact.role.in_(roles))
    return list(db.scalars(q.order_by(PartnerContact.id)).all())


def notify_contacts(db: Session, ticket: Ticket, template: str, people: list[PartnerContact], **extra) -> int:
    """Message partner contacts directly (they need no Nkabom Fix account)."""
    from . import notifications as notify

    body = notify.render(db, template, **notify._ctx(ticket, **extra)).strip()
    sent = 0
    for c in people:
        if c.phone:
            notify._queue(db, ticket=ticket, audience="partner", channel="whatsapp", raw_recipient=c.phone,
                          template=template, body=body)
            sent += 1
        elif c.email:
            notify._queue(db, ticket=ticket, audience="partner", channel="email", raw_recipient=c.email,
                          template=template, body=body)
            sent += 1
    return sent


# ---------------------------------------------------------------- partner review
MIN_SAMPLE = 5  # below this, rates are not shown: a handful of tickets says little and may point at people


def _hours(a: datetime, b: datetime) -> float:
    return (aware(b) - aware(a)).total_seconds() / 3600


def _rate(hits: int, total: int) -> float | None:
    return round(hits / total, 3) if total >= MIN_SAMPLE else None


def _p90(values: list[float]) -> float | None:
    if len(values) < MIN_SAMPLE:
        return None
    v = sorted(values)
    return round(v[min(len(v) - 1, int(0.9 * len(v)))], 1)


def partner_review(db: Session, date_from: datetime, date_to: datetime) -> list[dict]:
    """One row per partner, for tickets created in the window (test tickets left out)."""
    now = utcnow()
    tickets = db.scalars(select(Ticket).where(Ticket.created_at >= date_from, Ticket.created_at <= date_to,
                                              Ticket.assigned_organization_id.is_not(None),
                                              Ticket.is_test.is_(False),
                                              Ticket.merged_into_id.is_(None))).all()
    events = db.scalars(select(TicketEvent).where(TicketEvent.created_at >= date_from,
                                                  TicketEvent.created_at <= date_to,
                                                  TicketEvent.reason_code.is_not(None))).all()
    actor_org = {u.id: u.organization_id for u in db.scalars(select(User)).all()}
    rows = []
    for org in db.scalars(select(Organization).order_by(Organization.name)).all():
        mine = [t for t in tickets if t.assigned_organization_id == org.id]
        declines = Counter(e.reason_code for e in events
                           if e.event_type == "responder_declined" and actor_org.get(e.actor_id) == org.id)
        holds = Counter(e.reason_code for e in events
                        if e.to_status == S.waiting_info and actor_org.get(e.actor_id) == org.id)
        if not mine and not declines and not holds:
            continue
        with_accept = [t for t in mine if t.accept_due_at]
        accepted_on_time = sum(1 for t in with_accept
                               if t.accepted_at and aware(t.accepted_at) <= aware(t.accept_due_at))
        with_first = [t for t in mine if t.first_action_due_at]
        first_on_time = sum(1 for t in with_first
                            if t.first_action_at and aware(t.first_action_at) <= aware(t.first_action_due_at))
        closed = [t for t in mine if t.status == S.closed and t.closed_at]
        with_target = [t for t in closed if t.sla_due_at]
        repaired_on_time = sum(1 for t in with_target if aware(t.closed_at) <= aware(t.sla_due_at))
        to_close = [_hours(t.created_at, t.closed_at) for t in closed]
        open_overdue = sum(1 for t in mine if t.status not in (S.closed, S.rejected) and t.sla_due_at
                           and aware(t.sla_due_at) < now)
        fb = db.scalars(select(Feedback).where(Feedback.ticket_id.in_([t.id for t in closed]))).all() if closed else []
        n = len(mine)
        rows.append({
            "organization_id": org.id,
            "organization": org.name,
            "ready": is_ready(org),
            "tickets": n,
            "small_sample": n < MIN_SAMPLE,
            "with_partner_reference": _rate(sum(1 for t in mine if t.partner_reference), n),
            "accepted_on_time": _rate(accepted_on_time, len(with_accept)),
            "first_action_on_time": _rate(first_on_time, len(with_first)),
            "verified_closed": _rate(len(closed), n),
            "repaired_on_time": _rate(repaired_on_time, len(with_target)),
            "median_hours_to_verified_close": round(median(to_close), 1) if len(to_close) >= MIN_SAMPLE else None,
            "p90_hours_to_verified_close": _p90(to_close),
            "overdue_now": open_overdue,
            "reopened": _rate(sum(1 for t in mine if t.reopen_count > 0), n),
            "average_rating": round(sum(f.rating for f in fb) / len(fb), 2) if len(fb) >= MIN_SAMPLE else None,
            "decline_reasons": {DECLINE_REASONS.get(k, k): v for k, v in declines.most_common()},
            "hold_reasons": {HOLD_REASONS.get(k, k): v for k, v in holds.most_common()},
        })
    return rows


def default_hold_until() -> datetime:
    return utcnow() + timedelta(days=DEFAULT_HOLD_DAYS)
