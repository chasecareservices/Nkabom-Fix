from datetime import timedelta

from ..models import ACTIVE_STATUSES, MicroFixProject, Ticket, TicketStatus as S, User, utcnow
from ..schemas import (AttachmentOut, CategoryOut, EventOut, FeedbackOut, MicroFixOut, ReportOut, TicketDetail,
                       TicketSummary)
from ..services.tickets import allowed_transitions
from ..services.triage import aware, unique_confirmations

DUE_SOON = timedelta(hours=24)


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


def _summary_fields(t: Ticket) -> dict:
    return dict(
        id=t.id,
        public_tracking_id=t.public_tracking_id,
        category=CategoryOut.model_validate(t.category),
        description=t.description,
        location_text=t.location_text,
        latitude=t.latitude,
        longitude=t.longitude,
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
    )


def ticket_summary(t: Ticket) -> TicketSummary:
    return TicketSummary(**_summary_fields(t))


def ticket_detail(t: Ticket, user: User, microfix: MicroFixProject | None, feedback=()) -> TicketDetail:
    reports = [
        ReportOut(
            id=r.id, source_channel=r.source_channel, description=r.description, language=r.language,
            original_description=r.original_description, latitude=r.latitude,
            longitude=r.longitude, location_text=r.location_text, consent_status=r.consent_status,
            contact_preference=r.contact_preference, has_contact=bool(r.reporter_contact_encrypted),
            submitted_by_user_id=r.submitted_by_user_id, attached_as_confirmation=r.attached_as_confirmation,
            created_at=aware(r.created_at),
        )
        for r in t.reports
    ]
    return TicketDetail(
        **_summary_fields(t),
        severity=t.severity,
        context_score=t.context_score,
        priority_reason=t.priority_reason,
        priority_overridden=t.priority_overridden,
        privacy_level=t.privacy_level,
        merged_into_id=t.merged_into_id,
        closed_at=aware(t.closed_at),
        reopen_count=t.reopen_count,
        reports=reports,
        attachments=[AttachmentOut.model_validate(a) for a in t.attachments],
        allowed_transitions=allowed_transitions(user, t),
        microfix=MicroFixOut.model_validate(microfix) if microfix else None,
        feedback=[FeedbackOut(id=f.id, rating=f.rating, comment=f.comment, channel=f.channel,
                              created_at=aware(f.created_at)) for f in feedback],
    )


def event_out(e) -> EventOut:
    return EventOut(
        id=e.id, event_type=e.event_type, from_status=e.from_status, to_status=e.to_status, note=e.note,
        internal=e.internal, actor_name=e.actor.name if e.actor else None, created_at=aware(e.created_at),
    )
