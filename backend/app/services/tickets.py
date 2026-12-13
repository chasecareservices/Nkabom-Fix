"""Ticket workflow: intake, status machine, assignment, SLA, verification, merge, escalation."""
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (
    ACTIVE_STATUSES,
    AuditLog,
    Category,
    Feedback,
    Organization,
    Report,
    Role,
    SLAPolicy,
    Ticket,
    TicketEvent,
    TicketStatus as S,
    TicketSupport,
    Track,
    User,
    Zone,
    utcnow,
)
from ..security import encrypt_contact, reporter_reference, supporter_key
from . import notifications as notify
from . import partners
from . import translation
from .triage import Candidate, aware, duplicate_candidates, find_zone, public_location, refresh_priority, zone_area

# Unambiguous alphabet (no 0/O/1/I/L). 8 chars ≈ 10^12 combinations → not enumerable.
_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def generate_tracking_id(db: Session) -> str:
    while True:
        tid = "NKF-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if not db.scalar(select(Ticket.id).where(Ticket.public_tracking_id == tid)):
            return tid


def bad(msg: str, code: int = 400):
    raise HTTPException(code, msg)


def add_event(db: Session, ticket: Ticket, event_type: str, actor: User | None = None, *,
              from_status: str | None = None, to_status: str | None = None, note: str | None = None,
              internal: bool = True, reason_code: str | None = None) -> TicketEvent:
    ev = TicketEvent(ticket_id=ticket.id, actor_id=actor.id if actor else None, event_type=event_type,
                     from_status=from_status, to_status=to_status, note=note, internal=internal,
                     reason_code=reason_code)
    db.add(ev)
    return ev


def audit(db: Session, actor: User | None, action: str, target_type: str, target_id: int | None,
          detail: str | None = None) -> None:
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action, target_type=target_type,
                    target_id=target_id, detail=detail))


# ---------------------------------------------------------------- intake
@dataclass
class NormalizedReport:
    """Channel-independent report. Every adapter produces exactly this."""

    category_code: str
    description: str
    source_channel: str
    latitude: float | None = None
    longitude: float | None = None
    location_text: str | None = None
    zone_code: str | None = None
    reporter_contact: str | None = None
    contact_preference: str | None = None
    consent_status: str = "not_recorded"
    submitted_by: User | None = None
    # Set by adapters that already translated the text; otherwise submit_report translates it.
    language: str | None = None
    original_description: str | None = None
    # Random id from the web form: a re-sent report (dropped connection, offline queue) is stored once.
    client_ref: str | None = None


@dataclass
class IntakeResult:
    ticket: Ticket
    report: Report
    attached: bool
    candidates: list[Candidate] = field(default_factory=list)


def submit_report(db: Session, data: NormalizedReport) -> IntakeResult:
    category = db.scalar(select(Category).where(Category.code == data.category_code, Category.active.is_(True)))
    if not category:
        bad(f"Unknown issue category '{data.category_code}'")
    if not data.description or not data.description.strip():
        bad("Please describe the problem")
    if data.latitude is None and not (data.location_text and data.location_text.strip()):
        bad("Please give a location: share coordinates or describe a nearby landmark")
    if (data.latitude is None) != (data.longitude is None):
        bad("Latitude and longitude must be given together")

    zone = None
    if data.zone_code:
        zone = db.scalar(select(Zone).where(Zone.code == data.zone_code, Zone.active.is_(True)))
        if not zone:
            bad(f"Unknown zone '{data.zone_code}'")
    if zone is None:
        zone = find_zone(db, data.latitude, data.longitude)
    area_unknown = False
    if zone is None and data.latitude is None:
        # A landmark alone cannot be placed on the map: file it under the pilot area (the smallest
        # active zone) and leave it in needs_review so a coordinator checks where it really is.
        active = db.scalars(select(Zone).where(Zone.active.is_(True))).all()
        zone = min(active, key=lambda z: zone_area(z.boundary_geometry), default=None)
        area_unknown = len(active) > 1
    if zone is None:
        bad("That location is outside the area we cover (Ghana and the rest of Africa)")

    description, language, original = data.description.strip(), data.language, data.original_description
    if language is None and original is None:
        english, language = translation.to_english(description)
        if language not in (None, "en"):
            description, original = english, description

    ref = reporter_reference(data.reporter_contact)
    report = Report(
        source_channel=data.source_channel,
        description=description,
        language=language,
        original_description=original,
        latitude=data.latitude,
        longitude=data.longitude,
        location_text=(data.location_text or "").strip() or None,
        reporter_reference=ref,
        reporter_contact_encrypted=encrypt_contact(data.reporter_contact),
        contact_preference=data.contact_preference,
        consent_status=data.consent_status,
        submitted_by_user_id=data.submitted_by.id if data.submitted_by else None,
        client_ref=data.client_ref,
    )

    candidates = duplicate_candidates(
        db, category_id=category.id, zone_id=zone.id, lat=data.latitude, lng=data.longitude,
        description=description, location_text=data.location_text,
    )
    best = candidates[0] if candidates else None
    if best and best.distance_m is not None and best.distance_m <= settings.auto_attach_radius_m:
        # Auto-attach as a confirmation; coordinator can detach/override later.
        ticket = best.ticket
        report.ticket_id = ticket.id
        report.attached_as_confirmation = True
        db.add(report)
        db.flush()
        db.refresh(ticket)
        refresh_priority(ticket)
        add_event(db, ticket, "confirmation_attached", data.submitted_by,
                  note=f"Report #{report.id} auto-attached ({best.reason}) via {data.source_channel}")
        notify.notify_residents(db, ticket, "report_attached", only_report_id=report.id)
        db.commit()
        return IntakeResult(ticket, report, True, candidates)

    ticket = Ticket(
        public_tracking_id=generate_tracking_id(db),
        category_id=category.id,
        description=report.description,
        latitude=data.latitude,
        longitude=data.longitude,
        location_text=report.location_text,
        approximate_public_location=public_location(data.latitude, data.longitude, report.location_text),
        zone_id=zone.id,
        source_channel=data.source_channel,
        privacy_level="sensitive" if category.sensitive else "standard",
        status=S.needs_review if candidates or area_unknown else S.new,
        possible_duplicate=bool(candidates),
        severity=category.default_severity,
    )
    db.add(ticket)
    db.flush()
    report.ticket_id = ticket.id
    db.add(report)
    db.flush()
    db.refresh(ticket)
    refresh_priority(ticket)
    note = f"Created from {data.source_channel}"
    if data.submitted_by:
        note += f" by steward {data.submitted_by.name} on behalf of a resident"
    if candidates:
        note += f"; {len(candidates)} possible duplicate(s) flagged for review"
    add_event(db, ticket, "created", data.submitted_by, to_status=ticket.status, note=note)
    notify.notify_residents(db, ticket, "report_received", only_report_id=report.id)
    db.commit()
    return IntakeResult(ticket, report, False, candidates)


# ---------------------------------------------------------------- status machine
C, R, V, ADM = Role.coordinator.value, Role.responder.value, Role.verifier.value, Role.admin.value

# (from, to) -> roles allowed. Assignment and verification have dedicated functions.
TRANSITIONS: dict[tuple[str, str], set[str]] = {
    (S.new, S.needs_review): {C},
    (S.new, S.rejected): {C},
    (S.needs_review, S.rejected): {C},
    (S.reopened, S.rejected): {C},
    (S.assigned, S.accepted): {R, C},
    (S.assigned, S.needs_review): {R, C},  # responder declines with a reason → back to coordinator
    (S.accepted, S.in_progress): {R, C},
    (S.accepted, S.waiting_info): {R, C},
    (S.in_progress, S.waiting_info): {R, C},
    (S.waiting_info, S.in_progress): {R, C},
    (S.waiting_info, S.needs_review): {C},
    (S.in_progress, S.resolved_pending_verification): {R, C},
    (S.closed, S.reopened): {C, V},
}

NOTE_REQUIRED = {S.rejected, S.needs_review, S.waiting_info, S.resolved_pending_verification, S.reopened}

RESIDENT_TEMPLATES = {
    S.in_progress: "ticket_in_progress",
    S.waiting_info: "ticket_waiting_info",
    S.resolved_pending_verification: "ticket_resolved",
    S.reopened: "ticket_reopened",
    S.rejected: "ticket_rejected",
}


def can_act_on(user: User, ticket: Ticket) -> bool:
    if user.role in (ADM, C, V):
        return True
    if user.role == R:
        return ticket.assigned_organization_id is not None and ticket.assigned_organization_id == user.organization_id
    return False


def allowed_transitions(user: User, ticket: Ticket) -> list[str]:
    if not can_act_on(user, ticket):
        return []
    out = [to for (frm, to), roles in TRANSITIONS.items()
           if frm == ticket.status and (user.role in roles or user.role == ADM)]
    return out


def transition(db: Session, ticket: Ticket, to_status: str, actor: User, note: str | None,
               reason_code: str | None = None, next_update_at: datetime | None = None) -> Ticket:
    try:
        to = S(to_status)
    except ValueError:
        bad(f"Unknown status '{to_status}'")
    frm = ticket.status
    roles = TRANSITIONS.get((frm, to))
    if roles is None:
        bad(f"Cannot move a ticket from '{frm}' to '{to}'", 409)
    if actor.role != ADM and actor.role not in roles:
        bad("Your role cannot make this change", 403)
    if not can_act_on(actor, ticket):
        bad("This ticket is not assigned to your organization", 403)
    if to in NOTE_REQUIRED and not (note and note.strip()):
        bad("A note explaining this change is required")
    reasons = partners.reasons_for(to, frm)
    if reasons is not None:
        if reason_code not in reasons:
            bad("Choose a reason: " + ", ".join(reasons))
    else:
        reason_code = None
    if next_update_at is not None and to != S.waiting_info:
        bad("A next-update date only applies when putting a ticket on hold")
    if to == S.resolved_pending_verification:
        if not any(a.kind == "evidence" for a in ticket.attachments):
            bad("Upload at least one evidence photo or document before marking resolved")
        ticket.resolved_by_user_id = actor.id

    event_type = "status_changed"
    if frm == S.assigned and to == S.needs_review:
        event_type = "responder_declined"
        ticket.assigned_organization_id = None
        ticket.assigned_user_id = None
        ticket.sla_due_at = None
        ticket.accept_due_at = ticket.first_action_due_at = None
    if to == S.accepted and ticket.first_response_at is None:
        ticket.first_response_at = utcnow()
    if to == S.accepted and ticket.accepted_at is None:
        ticket.accepted_at = utcnow()
    if to in (S.in_progress, S.waiting_info) and ticket.first_action_at is None and ticket.assigned_organization_id:
        ticket.first_action_at = utcnow()
    if to == S.waiting_info:
        due = aware(next_update_at) if next_update_at else partners.default_hold_until()
        if due <= utcnow():
            bad("The next-update date must be in the future")
        ticket.hold_reason, ticket.next_update_at = reason_code, due
        ticket.stage_alerts = [a for a in (ticket.stage_alerts or []) if a != "hold"]
    elif frm == S.waiting_info:
        ticket.hold_reason = ticket.next_update_at = None
    if to == S.reopened:
        ticket.reopen_count += 1
        ticket.closed_at = None
    if to == S.rejected:
        ticket.closed_at = utcnow()

    ticket.status = to
    add_event(db, ticket, event_type, actor, from_status=frm, to_status=to, note=note, reason_code=reason_code)
    template = RESIDENT_TEMPLATES.get(to)
    if template:
        reason = partners.HOLD_REASONS.get(reason_code or "", "") if to == S.waiting_info else ""
        notify.notify_residents(db, ticket, template, note=note or "", reason=reason.lower() or "details to follow")
    db.commit()
    db.refresh(ticket)
    return ticket


# Public category -> the Hire a fixer skill that usually handles the same fault inside a compound.
CATEGORY_SKILL = {"water_leak": "plumbing", "drainage": "masonry", "solid_waste": "cleaning",
                  "streetlight": "electrical"}
REFERRABLE_FROM = {S.new, S.needs_review, S.reopened, S.waiting_info}


def refer_private(db: Session, ticket: Ticket, actor: User, note: str, skill: str | None) -> Ticket:
    """The fault is inside a home or compound: close the public report and send the resident a ready-made
    Hire a fixer link, so the problem still gets fixed."""
    from urllib.parse import urlencode

    from .hire import SKILLS

    if actor.role not in (C, ADM):
        bad("Only a coordinator can do this", 403)
    if ticket.status not in REFERRABLE_FROM:
        bad("Only a report that is not yet assigned can be sent to Hire a fixer", 409)
    skill = skill or CATEGORY_SKILL.get(ticket.category.code if ticket.category else "")
    if skill and skill not in SKILLS:
        bad("Unknown type of work")
    params = {"from": ticket.public_tracking_id, **({"skill": skill} if skill else {})}
    hire_link = f"{settings.public_url}/hire?{urlencode(params)}"
    frm = ticket.status
    ticket.status = S.rejected
    ticket.closed_at = utcnow()
    add_event(db, ticket, "referred_private", actor, from_status=frm, to_status=S.rejected,
              note=f"Private property: {note}", reason_code="private_property")
    notify.notify_residents(db, ticket, "ticket_private", note=note, hire_link=hire_link)
    db.commit()
    db.refresh(ticket)
    return ticket


# ---------------------------------------------------------------- assignment & SLA
ASSIGNABLE_FROM = {S.new, S.needs_review, S.reopened, S.waiting_info, S.assigned}
DEFAULT_ACCEPT_HOURS = 48  # accept or decline within 2 days unless the SLA policy says otherwise


def sla_policy_for(db: Session, category_id: int, org_type: str) -> SLAPolicy | None:
    exact = db.scalar(select(SLAPolicy).where(SLAPolicy.category_id == category_id,
                                              SLAPolicy.organization_type == org_type))
    return exact or db.scalar(select(SLAPolicy).where(SLAPolicy.category_id == category_id,
                                                      SLAPolicy.organization_type.is_(None)))


def assign(db: Session, ticket: Ticket, *, organization_id: int, user_id: int | None, track: str,
           actor: User, note: str | None, sla_hours: int | None = None, asset_class: str | None = None,
           test_assignment: bool = False) -> Ticket:
    if ticket.status not in ASSIGNABLE_FROM:
        bad(f"A ticket in '{ticket.status}' cannot be assigned", 409)
    org = db.get(Organization, organization_id)
    if not org or not org.active:
        bad("Unknown or inactive organization")
    if not partners.is_ready(org) and not test_assignment:
        bad(f"{org.name} has not finished the partner readiness checklist. "
            "Tick every item in Settings → Organizations, or send it a test ticket.", 409)
    asset_class = (asset_class or "").strip() or None
    rule = partners.suggest_route(db, ticket, asset_class)
    followed = rule is None or rule.organization_id == org.id
    if not followed and not (note and note.strip()):
        bad("The routing directory sends this to a different organization. Add a note saying why.")
    try:
        track = Track(track).value
    except ValueError:
        bad("Resolution track must be 'A' (institutional) or 'B' (community micro-fix)")
    if track == Track.community and not ticket.category.community_resolvable:
        bad("This category is not eligible for the community micro-fix track")
    if user_id is not None:
        u = db.get(User, user_id)
        if not u or u.organization_id != org.id:
            bad("That person is not a member of the selected organization")

    policy = sla_policy_for(db, ticket.category_id, org.type)
    if sla_hours is None:
        if not policy:
            bad("No SLA policy is configured for this category; set one or give sla_hours")
        sla_hours = policy.duration_hours
    rules = (policy.escalation_rules if policy else {}) or {}
    accept_hours = rules.get("accept_within_hours", DEFAULT_ACCEPT_HOURS)
    first_action_hours = rules.get("first_action_within_hours")

    frm = ticket.status
    now = utcnow()
    ticket.assigned_organization_id = org.id
    ticket.assigned_user_id = user_id
    ticket.resolution_track = track
    ticket.sla_due_at = now + timedelta(hours=sla_hours)
    ticket.accept_due_at = now + timedelta(hours=accept_hours) if accept_hours else None
    ticket.first_action_due_at = now + timedelta(hours=first_action_hours) if first_action_hours else None
    ticket.first_action_at = None
    ticket.accepted_at = None
    ticket.stage_alerts = []
    ticket.hold_reason = ticket.next_update_at = None
    ticket.asset_class = asset_class
    ticket.route_snapshot = partners.route_snapshot(rule, org, followed)
    ticket.is_test = bool(test_assignment) and not partners.is_ready(org)
    ticket.escalation_level = 0
    ticket.reminder_sent = False
    ticket.possible_duplicate = False
    ticket.status = S.assigned
    db.flush()
    db.refresh(ticket)
    add_event(db, ticket, "assigned", actor, from_status=frm, to_status=S.assigned,
              note=f"Assigned to {org.name} (Track {track}, repair target {sla_hours}h"
              + (f", accept within {accept_hours}h" if accept_hours else "")
              + (f", first action within {first_action_hours}h" if first_action_hours else "") + ")"
              + (". TEST TICKET: partner not ready yet" if ticket.is_test else "")
              + ("" if followed else ". Not the organization in the routing directory")
              + (f". {note}" if note else ""))
    notify.notify_residents(db, ticket, "ticket_assigned")
    notify.notify_staff(db, ticket, "responder_assigned", "responder", notify.responders_for(db, ticket))
    db.commit()
    db.refresh(ticket)
    return ticket


# ---------------------------------------------------------------- verification
def verify_closure(db: Session, ticket: Ticket, *, decision: str, actor: User, note: str | None) -> Ticket:
    if ticket.status != S.resolved_pending_verification:
        bad("Only tickets awaiting verification can be verified", 409)
    if actor.role not in (C, V, ADM):
        bad("Only coordinators or verifiers can verify closure", 403)
    if not (note and note.strip()):
        bad("A verification note is required")
    if actor.id == ticket.resolved_by_user_id:
        bad("The person who marked the work resolved cannot also verify it", 403)

    frm = ticket.status
    if decision == "accept":
        ticket.status = S.closed
        ticket.closed_at = utcnow()
        add_event(db, ticket, "closure_verified", actor, from_status=frm, to_status=S.closed, note=note)
        notify.notify_residents(db, ticket, "ticket_closed")
    elif decision == "more_evidence":
        ticket.status = S.in_progress
        add_event(db, ticket, "more_evidence_requested", actor, from_status=frm, to_status=S.in_progress, note=note)
    elif decision == "reopen":
        ticket.status = S.reopened
        ticket.reopen_count += 1
        add_event(db, ticket, "verification_failed", actor, from_status=frm, to_status=S.reopened, note=note)
        notify.notify_residents(db, ticket, "ticket_reopened")
    else:
        bad("decision must be one of: accept, more_evidence, reopen")
    db.commit()
    db.refresh(ticket)
    return ticket


def resident_reopen(db: Session, ticket: Ticket, reason: str) -> Ticket:
    if ticket.status != S.closed:
        bad("Only closed tickets can be reopened", 409)
    if not reason.strip():
        bad("Please say why the problem is not fixed")
    ticket.status = S.reopened
    ticket.reopen_count += 1
    ticket.closed_at = None
    add_event(db, ticket, "resident_reopen_request", None, from_status=S.closed, to_status=S.reopened,
              note=reason.strip()[:1000])
    notify.notify_staff(db, ticket, "coordinator_reopen_request", "coordinator",
                        notify.users_with_role(db, Role.coordinator))
    db.commit()
    db.refresh(ticket)
    return ticket


def record_feedback(db: Session, ticket: Ticket, *, rating: int, comment: str | None, channel: str,
                    respondent_key: str) -> Feedback:
    """Store or update one resident's satisfaction rating for a closed ticket."""
    if ticket.status != S.closed:
        bad("Feedback can be given once the problem is verified as fixed", 409)
    if not 1 <= rating <= 5:
        bad("Rating must be a number from 1 to 5")
    comment = (comment or "").strip()[:1000] or None
    fb = db.scalar(select(Feedback).where(Feedback.ticket_id == ticket.id, Feedback.respondent_key == respondent_key))
    if fb is None:
        fb = Feedback(ticket_id=ticket.id, rating=rating, comment=comment, channel=channel,
                      respondent_key=respondent_key)
        db.add(fb)
    else:
        fb.rating, fb.comment, fb.channel = rating, comment, channel
    add_event(db, ticket, "feedback_received", None, note=f"Resident rated {rating}/5 via {channel}"
              + (f": {comment}" if comment else ""))
    db.commit()
    return fb


# ---------------------------------------------------------------- merge
def merge(db: Session, source: Ticket, target: Ticket, actor: User, note: str | None) -> Ticket:
    if source.id == target.id:
        bad("Cannot merge a ticket into itself")
    if target.status not in ACTIVE_STATUSES:
        bad("The target ticket is not active", 409)
    if source.category_id != target.category_id:
        bad("Only tickets of the same category can be merged")
    moved = 0
    for r in list(source.reports):
        r.ticket_id = target.id
        r.attached_as_confirmation = True
        moved += 1
    # "Affects me too" taps follow the reports; a device that backed both counts once.
    have = {sp.supporter_key for sp in target.supports}
    for sp in list(source.supports):
        if sp.supporter_key in have:
            db.delete(sp)
        else:
            sp.ticket_id = target.id
            have.add(sp.supporter_key)
    frm = source.status
    source.status = S.rejected
    source.merged_into_id = target.id
    source.closed_at = utcnow()
    add_event(db, source, "merged", actor, from_status=frm, to_status=S.rejected, reason_code="duplicate",
              note=f"Merged into {target.public_tracking_id}" + (f". {note}" if note else ""))
    db.flush()
    db.refresh(target)
    refresh_priority(target)
    add_event(db, target, "merge_received", actor,
              note=f"{moved} report(s) merged from {source.public_tracking_id}")
    db.commit()
    db.refresh(target)
    notify.notify_residents(db, target, "report_attached")
    db.commit()
    return target


# ---------------------------------------------------------------- "affects me too"
def report_by_client_ref(db: Session, client_ref: str | None) -> Report | None:
    if not client_ref:
        return None
    return db.scalar(select(Report).where(Report.client_ref == client_ref))


def set_affected(db: Session, ticket: Ticket, device_id: str, affected: bool = True) -> bool:
    """Record or withdraw one device's "this affects me too". Returns True if anything changed."""
    if ticket.status not in ACTIVE_STATUSES:
        bad("This problem is no longer open, so it can't be backed.", 409)
    key = supporter_key(device_id)
    existing = db.scalar(select(TicketSupport).where(TicketSupport.ticket_id == ticket.id,
                                                     TicketSupport.supporter_key == key))
    if affected == (existing is not None):
        return False
    if affected:
        db.add(TicketSupport(ticket_id=ticket.id, supporter_key=key))
    else:
        db.delete(existing)
    db.flush()
    db.refresh(ticket)
    refresh_priority(ticket)
    db.commit()
    return True


# ---------------------------------------------------------------- escalation job
def run_escalations(db: Session, now: datetime | None = None) -> dict:
    """Send SLA reminders and escalate overdue tickets. Idempotent per level."""
    now = now or utcnow()
    counts = {"reminders": 0, "coordinator_escalations": 0, "oversight_escalations": 0}
    working = [S.assigned, S.accepted, S.in_progress, S.waiting_info]
    tickets = db.scalars(select(Ticket).where(Ticket.status.in_([s.value for s in working]),
                                              Ticket.sla_due_at.is_not(None))).all()
    counts.update(stage_alerts(db, now))
    for t in tickets:
        due = aware(t.sla_due_at)
        policy = sla_policy_for(db, t.category_id, t.assigned_organization.type if t.assigned_organization else "")
        rules = (policy.escalation_rules if policy else {}) or {}
        remind_before = rules.get("remind_before_hours", 12)
        oversight_after = rules.get("oversight_after_overdue_hours")

        if not t.reminder_sent and now >= due - timedelta(hours=remind_before) and now < due:
            notify.notify_staff(db, t, "sla_reminder", "responder", notify.responders_for(db, t))
            t.reminder_sent = True
            add_event(db, t, "sla_reminder", note="Deadline approaching; responder reminded")
            counts["reminders"] += 1
        if now >= due and t.escalation_level < 1:
            notify.notify_staff(db, t, "sla_overdue_responder", "responder", notify.responders_for(db, t))
            notify.notify_staff(db, t, "sla_overdue_coordinator", "coordinator",
                                notify.users_with_role(db, Role.coordinator))
            partners.notify_contacts(db, t, "partner_escalation", partners.contacts(
                db, t.assigned_organization_id, "escalation"))
            t.escalation_level = 1
            add_event(db, t, "escalated", note="Overdue: escalated to coordinator and partner escalation contact")
            counts["coordinator_escalations"] += 1
        if (oversight_after is not None and t.escalation_level < 2
                and now >= due + timedelta(hours=oversight_after)):
            notify.notify_staff(db, t, "sla_overdue_oversight", "oversight",
                                notify.users_with_role(db, Role.oversight))
            partners.notify_contacts(db, t, "partner_escalation_owner", partners.contacts(
                db, t.assigned_organization_id, "service_owner"))
            t.escalation_level = 2
            add_event(db, t, "escalated", note=f"Overdue by {oversight_after}h+: escalated to oversight")
            counts["oversight_escalations"] += 1
    from .hire import auto_confirm  # paid jobs left unconfirmed by the customer

    counts["hire_auto_confirmed"] = auto_confirm(db, now)
    db.commit()
    return counts


def stage_alerts(db: Session, now: datetime) -> dict:
    """Alert the coordinator (and the partner's escalation contact) once per missed stage:
    not accepted in time, no first action in time, a hold past its next-update date."""
    counts = {"accept_alerts": 0, "first_action_alerts": 0, "hold_alerts": 0}
    rows = db.scalars(select(Ticket).where(Ticket.status.in_([S.assigned.value, S.accepted.value,
                                                              S.waiting_info.value]))).all()
    coordinators = notify.users_with_role(db, Role.coordinator)
    for t in rows:
        sent = list(t.stage_alerts or [])
        escalation = partners.contacts(db, t.assigned_organization_id, "escalation")
        if (t.status == S.assigned and t.accept_due_at and "accept" not in sent
                and now >= aware(t.accept_due_at)):
            notify.notify_staff(db, t, "stage_accept_overdue", "coordinator", coordinators)
            partners.notify_contacts(db, t, "stage_accept_overdue", escalation)
            sent.append("accept")
            add_event(db, t, "stage_missed", note="Not accepted or declined in time")
            counts["accept_alerts"] += 1
        if (t.status in (S.assigned, S.accepted) and t.first_action_due_at and t.first_action_at is None
                and "first_action" not in sent and now >= aware(t.first_action_due_at)):
            notify.notify_staff(db, t, "stage_first_action_overdue", "coordinator", coordinators)
            partners.notify_contacts(db, t, "stage_first_action_overdue", escalation)
            sent.append("first_action")
            add_event(db, t, "stage_missed", note="No first action in time")
            counts["first_action_alerts"] += 1
        if (t.status == S.waiting_info and t.next_update_at and "hold" not in sent
                and now >= aware(t.next_update_at)):
            notify.notify_staff(db, t, "hold_update_due", "coordinator", coordinators,
                                reason=partners.HOLD_REASONS.get(t.hold_reason or "", "on hold"))
            sent.append("hold")
            add_event(db, t, "stage_missed", note="On hold past its next-update date")
            counts["hold_alerts"] += 1
        if sent != list(t.stage_alerts or []):
            t.stage_alerts = sent
    return counts


def set_partner_reference(db: Session, ticket: Ticket, actor: User, reference: str | None) -> Ticket:
    if not can_act_on(actor, ticket) or actor.role not in (C, R, ADM):
        bad("Only the coordinator or the assigned team can set the partner reference", 403)
    reference = (reference or "").strip()[:100] or None
    if reference == ticket.partner_reference:
        return ticket
    old = ticket.partner_reference
    ticket.partner_reference = reference
    add_event(db, ticket, "partner_reference", actor,
              note=f"Partner reference: {old or '—'} → {reference or '—'}")
    db.commit()
    db.refresh(ticket)
    return ticket
