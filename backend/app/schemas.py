"""API shapes. Staff and public schemas are separate so private fields cannot leak into public views."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth / config ----------
class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(ORM):
    id: int
    name: str
    role: str
    organization_id: int | None
    phone_or_email: str


class TokenOut(BaseModel):
    token: str
    user: UserOut


class CategoryOut(ORM):
    id: int
    code: str
    name: str
    default_severity: int
    community_resolvable: bool
    sensitive: bool
    default_organization_id: int | None = None


class ZoneOut(ORM):
    id: int
    name: str
    code: str
    population_estimate: int | None
    boundary_geometry: dict | None


class OrganizationOut(ORM):
    id: int
    name: str
    type: str
    active: bool
    ready: bool = True  # passed the partner readiness checklist


class StaffMemberOut(ORM):
    id: int
    name: str
    role: str
    organization_id: int | None


# ---------- intake ----------
class ReportIn(BaseModel):
    category_code: str
    description: str = Field(min_length=3, max_length=2000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    location_text: str | None = Field(default=None, max_length=300)
    reporter_contact: str | None = Field(default=None, max_length=200)
    contact_preference: str | None = Field(default=None, pattern="^(sms|whatsapp|email|none)$")
    zone_code: str | None = Field(default=None, max_length=20)  # the area, when no coordinates are shared
    consent_given: bool = False
    # Random id made by the form; sending the same report twice (offline queue, dropped connection) stores it once.
    client_ref: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class StewardReportIn(ReportIn):
    zone_code: str
    consent_recorded: str = Field(default="not_recorded", pattern="^(given|declined|not_recorded)$")


class IntakeOut(BaseModel):
    tracking_id: str
    attached_to_existing: bool
    status: str
    message: str


class MessageIn(BaseModel):
    sender: str = Field(min_length=3, max_length=50)
    text: str = Field(max_length=2000)
    channel: str = Field(default="mock_messaging", pattern="^(mock_messaging|whatsapp|ussd|sms)$")


class MessageOut(BaseModel):
    reply: str


# ---------- staff ticket views ----------
class ReportOut(ORM):
    id: int
    source_channel: str
    description: str
    language: str | None = None
    original_description: str | None = None
    latitude: float | None
    longitude: float | None
    location_text: str | None
    consent_status: str
    contact_preference: str | None
    has_contact: bool
    submitted_by_user_id: int | None
    attached_as_confirmation: bool
    created_at: datetime


class EventOut(ORM):
    id: int
    event_type: str
    from_status: str | None
    to_status: str | None
    note: str | None
    internal: bool
    actor_name: str | None
    created_at: datetime
    reason_code: str | None = None
    reason_label: str | None = None


class AttachmentOut(ORM):
    id: int
    original_name: str | None
    content_type: str
    kind: str
    visibility: str
    created_at: datetime


class TicketSummary(ORM):
    id: int
    public_tracking_id: str
    category: CategoryOut
    description: str
    location_text: str | None
    latitude: float | None
    longitude: float | None
    zone_id: int
    source_channel: str
    status: str
    priority_score: float
    resolution_track: str | None
    assigned_organization_id: int | None
    assigned_organization_name: str | None
    assigned_user_id: int | None
    sla_due_at: datetime | None
    sla_state: str  # none | on_track | due_soon | overdue | met | missed
    escalation_level: int
    possible_duplicate: bool
    confirmations: int
    created_at: datetime
    updated_at: datetime
    partner_reference: str | None = None
    is_test: bool = False
    stage_alerts: list[str] = []  # partner stages missed: accept, first_action, hold
    affected: int = 0  # "affects me too" taps from the public issues page


class TicketDetail(TicketSummary):
    severity: int
    context_score: float
    priority_reason: str | None
    priority_overridden: bool
    privacy_level: str
    merged_into_id: int | None
    closed_at: datetime | None
    reopen_count: int
    reports: list[ReportOut]
    attachments: list[AttachmentOut]
    allowed_transitions: list[str]
    # Partners v2
    accept_due_at: datetime | None = None
    accepted_at: datetime | None = None
    first_action_due_at: datetime | None = None
    first_action_at: datetime | None = None
    hold_reason: str | None = None
    hold_reason_label: str | None = None
    next_update_at: datetime | None = None
    asset_class: str | None = None
    route_snapshot: dict | None = None
    reason_options: dict[str, dict[str, str]] = {}  # to_status -> {reason code: label}
    microfix: "MicroFixOut | None" = None
    feedback: list["FeedbackOut"] = []


class TransitionIn(BaseModel):
    to_status: str
    note: str | None = Field(default=None, max_length=2000)
    reason_code: str | None = Field(default=None, max_length=40)
    next_update_at: datetime | None = None  # when putting a ticket on hold


class PartnerReferenceIn(BaseModel):
    partner_reference: str | None = Field(default=None, max_length=100)


class ReferPrivateIn(BaseModel):
    note: str = Field(min_length=3, max_length=500)
    skill: str | None = Field(default=None, max_length=30)  # Hire a fixer skill code; default from the category


class AssignIn(BaseModel):
    organization_id: int
    user_id: int | None = None
    resolution_track: str = Field(pattern="^(A|B)$")
    sla_hours: int | None = Field(default=None, ge=1, le=24 * 90)
    note: str | None = Field(default=None, max_length=2000)
    asset_class: str | None = Field(default=None, max_length=100)
    test_assignment: bool = False  # allowed for a partner that has not finished its readiness checklist


class NoteIn(BaseModel):
    note: str = Field(min_length=1, max_length=2000)
    internal: bool = True


class PriorityIn(BaseModel):
    severity: int | None = Field(default=None, ge=1, le=5)
    context_score: float | None = Field(default=None, ge=0, le=5)
    override_score: float | None = None
    reason: str | None = Field(default=None, max_length=500)
    clear_override: bool = False


class VerifyIn(BaseModel):
    decision: str = Field(pattern="^(accept|more_evidence|reopen)$")
    note: str = Field(min_length=1, max_length=2000)


class MergeIn(BaseModel):
    source_ticket_id: int
    target_ticket_id: int
    note: str | None = None


class DuplicateOut(BaseModel):
    ticket_id: int
    tracking_id: str
    status: str
    description: str
    distance_m: float | None
    text_similarity: float
    score: float
    reason: str


class ContactOut(BaseModel):
    report_id: int
    contact: str | None
    note: str = "Access to this contact has been logged."


# ---------- micro-fix ----------
class MicroFixIn(BaseModel):
    owner_team_id: int
    budget_cap: float = Field(gt=0)
    funding_source: str = Field(pattern="^(volunteer|repair_fund|donation|sponsor)$")
    target_date: datetime | None = None
    verification_requirements: str = Field(min_length=3, max_length=2000)


class MicroFixOut(ORM):
    id: int
    ticket_id: int
    owner_team_id: int
    budget_cap: float
    funding_source: str
    target_date: datetime | None
    verification_requirements: str
    status: str
    funds_released: bool
    actual_cost: float | None


class MicroFixTransitionIn(BaseModel):
    to_status: str
    actual_cost: float | None = Field(default=None, ge=0)


# ---------- notifications ----------
class NotificationOut(ORM):
    id: int
    ticket_id: int | None
    audience: str
    channel: str
    recipient_ref: str
    template: str
    body: str
    status: str
    error: str | None = None
    created_at: datetime


# ---------- public (anonymized) ----------
class PublicIssue(BaseModel):
    # No tracking ID: it is the reporter's private key for checking status, reopening and rating.
    category: str
    category_code: str
    approximate_location: str | None
    zone: str
    status: str
    status_code: str
    reported_on: str
    confirmations: int
    ref: str  # opaque public id, used only for "affects me too"
    affected: int
    is_open: bool


class AffectedIn(BaseModel):
    # Random id the browser keeps for this purpose only; stored as a keyed hash.
    device_id: str = Field(min_length=16, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    affected: bool = True


class AffectedOut(BaseModel):
    affected: int
    changed: bool


class PublicTrack(BaseModel):
    tracking_id: str
    category: str
    category_code: str
    status: str
    status_label: str
    reported_on: str
    last_update: str
    history: list[dict]
    can_rate: bool = False
    rated: bool = False
    confirmations: int = 1
    affected: int = 0  # neighbours who said "this affects me too"


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackOut(ORM):
    id: int
    rating: int
    comment: str | None
    channel: str
    created_at: datetime


TicketDetail.model_rebuild()
