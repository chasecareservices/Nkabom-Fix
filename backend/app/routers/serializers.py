from datetime import timedelta

from ..config import settings
from ..models import ACTIVE_STATUSES, MicroFixProject, Role, Ticket, TicketStatus as S, User, utcnow
from ..schemas import (AttachmentOut, CategoryOut, EventOut, FeedbackOut, MicroFixOut, ReportOut, TicketDetail,
                       TicketSummary)
from ..services import partners
from ..services.tickets import allowed_transitions
from ..services.triage import affected_count, aware, unique_confirmations

DUE_SOON = timedelta(hours=24)
HIDDEN = "Hidden: oversight users see problem type, area and progress, not what residents wrote."


def residents_hidden(user: User | None) -> bool:
    """Oversight follows performance, not individual residents: no free text, landmarks or resident photos."""
    return user is not None and user.role == Role.oversight.value


def _area(value: float | None) -> float | None:
    return round(value, settings.public_location_decimals) if value is not None else None


def sla_state(t: Ticket) -> str:
    if not t.sla_due_at:
        return "none"
    due = aware(t.sla_due_at)
    if t.status == S.closed and t.closed_at:
        return "met" if aware(t.closed_at) <= due else "missed"
    if t.status not in ACTIVE_STATUSES:
        return "none"
    now = utcnow()
    if now > due:
        return "overdue"
    if due - now <= DUE_SOON:
        return "due_soon"
    return "on_track"


def _summary_fields(t: Ticket, user: User | None = None) -> dict:
    hide = residents_hidden(user)
    return dict(
        id=t.id,
        public_tracking_id=t.public_tracking_id,
        category=CategoryOut.model_validate(t.category),
        description=HIDDEN if hide else t.description,
        location_text=None if hide else t.location_text,
        latitude=_area(t.latitude) if hide else t.latitude,
        longitude=_area(t.longitude) if hide else t.longitude,
        zone_id=t.zone_id,
        source_channel=t.source_channel,
        status=t.status,
        priority_score=t.priority_score,
        resolution_track=t.resolution_track,
        assigned_organization_id=t.assigned_organization_id,
        assigned_organization_name=t.assigned_organization.name if t.assigned_organization else None,
        assigned_user_id=t.assigned_user_id,
        sla_due_at=aware(t.sla_due_at),
        sla_state=sla_state(t),
        escalation_level=t.escalation_level,
        possible_duplicate=t.possible_duplicate,
        confirmations=unique_confirmations(t),
        created_at=aware(t.created_at),
        updated_at=aware(t.updated_at),
        partner_reference=t.partner_reference,
        is_test=bool(t.is_test),
        stage_alerts=list(t.stage_alerts or []),
        affected=affected_count(t),
    )


def ticket_summary(t: Ticket, user: User | None = None) -> TicketSummary:
    return TicketSummary(**_summary_fields(t, user))


def ticket_detail(t: Ticket, user: User, microfix: MicroFixProject | None, feedback=()) -> TicketDetail:
    hide = residents_hidden(user)
    reports = [
        ReportOut(
            id=r.id, source_channel=r.source_channel, description=HIDDEN if hide else r.description,
            language=r.language, original_description=None if hide else r.original_description,
            latitude=_area(r.latitude) if hide else r.latitude, longitude=_area(r.longitude) if hide else r.longitude,
            location_text=None if hide else r.location_text, consent_status=r.consent_status,
            contact_preference=r.contact_preference, has_contact=bool(r.reporter_contact_encrypted),
            submitted_by_user_id=r.submitted_by_user_id, attached_as_confirmation=r.attached_as_confirmation,
            created_at=aware(r.created_at),
        )
        for r in t.reports
    ]
    return TicketDetail(
        **_summary_fields(t, user),
        severity=t.severity,
        context_score=t.context_score,
        priority_reason=t.priority_reason,
        priority_overridden=t.priority_overridden,
        privacy_level=t.privacy_level,
        merged_into_id=t.merged_into_id,
        closed_at=aware(t.closed_at),
        reopen_count=t.reopen_count,
        reports=reports,
        attachments=[AttachmentOut.model_validate(a) for a in t.attachments if not hide or a.kind == "evidence"],
        allowed_transitions=(allowed := allowed_transitions(user, t)),
        accept_due_at=aware(t.accept_due_at),
        accepted_at=aware(t.accepted_at),
        first_action_due_at=aware(t.first_action_due_at),
        first_action_at=aware(t.first_action_at),
        hold_reason=t.hold_reason,
        hold_reason_label=partners.HOLD_REASONS.get(t.hold_reason) if t.hold_reason else None,
        next_update_at=aware(t.next_update_at),
        asset_class=t.asset_class,
        route_snapshot=t.route_snapshot,
        reason_options={to: r for to in allowed if (r := partners.reasons_for(to, t.status)) is not None},
        microfix=MicroFixOut.model_validate(microfix) if microfix else None,
        feedback=[FeedbackOut(id=f.id, rating=f.rating, comment=None if hide else f.comment, channel=f.channel,
                              created_at=aware(f.created_at)) for f in feedback],
    )


def event_out(e) -> EventOut:
    return EventOut(
        id=e.id, event_type=e.event_type, from_status=e.from_status, to_status=e.to_status, note=e.note,
        internal=e.internal, actor_name=e.actor.name if e.actor else None, created_at=aware(e.created_at),
        reason_code=e.reason_code, reason_label=partners.reason_label(e.reason_code, e.event_type, e.to_status),
    )
