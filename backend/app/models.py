"""Core data model (see docs/03_TECHNICAL_ARCHITECTURE.md).

Location is stored as plain latitude/longitude so the pilot runs on SQLite or
PostgreSQL without PostGIS. Distance checks happen in Python (haversine), which
is fine at one-zone scale; swap to PostGIS queries when expanding.
"""
import secrets
from datetime import date, datetime, timezone
from enum import StrEnum

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(StrEnum):
    admin = "admin"
    coordinator = "coordinator"
    steward = "steward"
    responder = "responder"
    verifier = "verifier"
    oversight = "oversight"
    # Independent tradesperson in the paid "Hire a fixer" lane. Never sees the ticket queue.
    fixer = "fixer"


class TicketStatus(StrEnum):
    new = "new"
    needs_review = "needs_review"
    assigned = "assigned"
    accepted = "accepted"
    in_progress = "in_progress"
    waiting_info = "waiting_info"
    resolved_pending_verification = "resolved_pending_verification"
    closed = "closed"
    reopened = "reopened"
    rejected = "rejected"


ACTIVE_STATUSES = {
    TicketStatus.new,
    TicketStatus.needs_review,
    TicketStatus.assigned,
    TicketStatus.accepted,
    TicketStatus.in_progress,
    TicketStatus.waiting_info,
    TicketStatus.resolved_pending_verification,
    TicketStatus.reopened,
}


class Track(StrEnum):
    institutional = "A"  # Track A: institutional SLA loop
    community = "B"  # Track B: community micro-fix loop


class Channel(StrEnum):
    web = "web"
    steward = "steward"
    whatsapp = "whatsapp"
    ussd = "ussd"
    sms = "sms"
    mock_messaging = "mock_messaging"


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    # municipal | utility | waste_operator | facility | zone_team | coordination
    type: Mapped[str] = mapped_column(String(50))
    contact_details: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Partner readiness checklist (services/partners.py READINESS). A partner takes real tickets only
    # once every item is ticked; until then only test tickets can be assigned to it.
    readiness: Mapped[dict] = mapped_column(JSON, default=dict)
    ready_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contacts: Mapped[list["PartnerContact"]] = relationship(back_populates="organization",
                                                           order_by="PartnerContact.id")


class PartnerContact(Base):
    """A named person at a partner: service owner, dispatch, responder, escalation or backup."""
    __tablename__ = "partner_contacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    role: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    organization: Mapped[Organization] = relationship(back_populates="contacts")


class RouteRule(Base):
    """Routing directory: who receives a category in a zone, optionally for one kind of asset.
    A ticket keeps a copy of the rule it was routed by (Ticket.route_snapshot)."""
    __tablename__ = "route_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("zones.id"))  # None = every zone
    asset_class: Mapped[str | None] = mapped_column(String(100))  # e.g. "urban water network"; None = any
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    effective_from: Mapped[date] = mapped_column(Date)
    approval_reference: Mapped[str | None] = mapped_column(String(300))  # e.g. "MOU signed 2027-01-10"
    notes: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(30))
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str] = mapped_column(String(200))
    phone_or_email: Mapped[str] = mapped_column(String(200), unique=True)
    # WhatsApp number for job alerts (new jobs, reminders, escalations). If empty and the login is a
    # phone number, alerts go to the login number; staff with neither only see alerts on the website.
    alert_phone: Mapped[str | None] = mapped_column(String(30))
    password_hash: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    organization: Mapped[Organization | None] = relationship()


class Zone(Base):
    __tablename__ = "zones"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(20), unique=True)
    population_estimate: Mapped[int | None] = mapped_column(Integer)
    # GeoJSON Polygon geometry: {"type": "Polygon", "coordinates": [[[lng, lat], ...]]}
    boundary_geometry: Mapped[dict | None] = mapped_column(JSON)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    default_severity: Mapped[int] = mapped_column(Integer, default=3)  # 1..5
    community_resolvable: Mapped[bool] = mapped_column(Boolean, default=False)
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False)  # excluded from public view
    default_organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class SLAPolicy(Base):
    __tablename__ = "sla_policies"
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    organization_type: Mapped[str | None] = mapped_column(String(50))  # None = any
    duration_hours: Mapped[int] = mapped_column(Integer)
    # {"remind_before_hours": 12, "oversight_after_overdue_hours": 48}
    escalation_rules: Mapped[dict] = mapped_column(JSON, default=dict)


def new_public_ref() -> str:
    return secrets.token_urlsafe(9)  # 12 characters


class Ticket(Base):
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    public_tracking_id: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    # Opaque id for the public issues page. Never the tracking ID: that is the reporter's private key.
    public_ref: Mapped[str] = mapped_column(String(16), unique=True, index=True, default=new_public_ref)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    description: Mapped[str] = mapped_column(Text)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    location_text: Mapped[str | None] = mapped_column(String(300))
    approximate_public_location: Mapped[str | None] = mapped_column(String(100))
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id"))
    source_channel: Mapped[str] = mapped_column(String(30))
    privacy_level: Mapped[str] = mapped_column(String(20), default="standard")  # standard | sensitive
    status: Mapped[str] = mapped_column(String(40), default=TicketStatus.new, index=True)
    severity: Mapped[int] = mapped_column(Integer, default=3)
    context_score: Mapped[float] = mapped_column(Float, default=0.0)
    priority_score: Mapped[float] = mapped_column(Float, default=0.0)
    priority_reason: Mapped[str | None] = mapped_column(Text)
    priority_overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    resolution_track: Mapped[str | None] = mapped_column(String(2))
    assigned_organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"))
    assigned_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    resolved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"))
    possible_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)  # 0 none, 1 coordinator, 2 oversight
    reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Stage clocks (Partners v2): accept or decline by, first action by; sla_due_at is the repair target.
    accept_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # by the current assignee
    first_action_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stage_alerts: Mapped[list] = mapped_column(JSON, default=list)  # stage alerts already sent
    hold_reason: Mapped[str | None] = mapped_column(String(40))  # reason code while on hold (waiting_info)
    next_update_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    partner_reference: Mapped[str | None] = mapped_column(String(100))  # the partner's own work-order number
    asset_class: Mapped[str | None] = mapped_column(String(100))
    route_snapshot: Mapped[dict | None] = mapped_column(JSON)  # the routing rule that applied at assignment
    is_test: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopen_count: Mapped[int] = mapped_column(Integer, default=0)

    category: Mapped[Category] = relationship()
    zone: Mapped[Zone] = relationship()
    assigned_organization: Mapped[Organization | None] = relationship(foreign_keys=[assigned_organization_id])
    assigned_user: Mapped[User | None] = relationship(foreign_keys=[assigned_user_id])
    reports: Mapped[list["Report"]] = relationship(back_populates="ticket", order_by="Report.created_at")
    events: Mapped[list["TicketEvent"]] = relationship(back_populates="ticket", order_by="TicketEvent.id")
    attachments: Mapped[list["Attachment"]] = relationship(back_populates="ticket")
    supports: Mapped[list["TicketSupport"]] = relationship(back_populates="ticket")


class TicketSupport(Base):
    """'This affects me too' from the public issues page: one per device per ticket, no personal data."""

    __tablename__ = "ticket_supports"
    __table_args__ = (UniqueConstraint("ticket_id", "supporter_key", name="uq_ticket_support"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    supporter_key: Mapped[str] = mapped_column(String(64))  # keyed hash of a random id kept on the device
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ticket: Mapped[Ticket] = relationship(back_populates="supports")


class Report(Base):
    """One resident/steward submission. Several reports can share one ticket."""

    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("client_ref", name="uq_reports_client_ref"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    source_channel: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(Text)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    location_text: Mapped[str | None] = mapped_column(String(300))
    # Stable, non-reversible reference (hash) for counting unique confirmations.
    reporter_reference: Mapped[str | None] = mapped_column(String(100), index=True)
    # Encrypted contact detail (phone/email) — only readable through the audited endpoint.
    reporter_contact_encrypted: Mapped[str | None] = mapped_column(Text)
    contact_preference: Mapped[str | None] = mapped_column(String(30))  # sms | whatsapp | none
    consent_status: Mapped[str] = mapped_column(String(20), default="not_recorded")  # given | declined | not_recorded
    submitted_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # steward proxy
    attached_as_confirmation: Mapped[bool] = mapped_column(Boolean, default=False)
    # Random id the web form makes per report, so a report re-sent after a dropped connection is stored once.
    client_ref: Mapped[str | None] = mapped_column(String(64))
    # Language the resident wrote in (ISO code, e.g. "ak" for Twi). `description` holds the English text
    # staff work from; `original_description` keeps the resident's own words when it was translated.
    language: Mapped[str | None] = mapped_column(String(10))
    original_description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ticket: Mapped[Ticket] = relationship(back_populates="reports")


class TicketEvent(Base):
    __tablename__ = "ticket_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    event_type: Mapped[str] = mapped_column(String(50))
    from_status: Mapped[str | None] = mapped_column(String(40))
    to_status: Mapped[str | None] = mapped_column(String(40))
    note: Mapped[str | None] = mapped_column(Text)
    reason_code: Mapped[str | None] = mapped_column(String(40))
    internal: Mapped[bool] = mapped_column(Boolean, default=True)  # internal notes never shown to residents
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ticket: Mapped[Ticket] = relationship(back_populates="events")
    actor: Mapped[User | None] = relationship()


class Attachment(Base):
    __tablename__ = "attachments"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    storage_key: Mapped[str] = mapped_column(String(300))
    original_name: Mapped[str | None] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(30), default="photo")  # photo | evidence | document
    visibility: Mapped[str] = mapped_column(String(20), default="internal")  # internal | public
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    ticket: Mapped[Ticket] = relationship(back_populates="attachments")


class MicroFixProject(Base):
    __tablename__ = "microfix_projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), unique=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id"))
    owner_team_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    budget_cap: Mapped[float] = mapped_column(Float)
    funding_source: Mapped[str] = mapped_column(String(100))  # volunteer | repair_fund | donation | sponsor
    target_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_requirements: Mapped[str] = mapped_column(Text)
    # proposed -> approved -> in_progress -> submitted -> verified -> closed
    status: Mapped[str] = mapped_column(String(30), default="proposed")
    funds_released: Mapped[bool] = mapped_column(Boolean, default=False)
    actual_cost: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Notification(Base):
    """Outbox for all outbound messages. The mock provider marks them sent."""

    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), index=True)
    audience: Mapped[str] = mapped_column(String(30))  # resident | responder | coordinator | oversight
    channel: Mapped[str] = mapped_column(String(30))
    recipient_ref: Mapped[str] = mapped_column(String(200))  # masked for residents
    template: Mapped[str] = mapped_column(String(60))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    # Why delivery failed (provider error code/message); never contains the recipient.
    error: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Feedback(Base):
    """Resident satisfaction after closure (pilot scorecard). One response per respondent per ticket."""

    __tablename__ = "feedback"
    __table_args__ = (UniqueConstraint("ticket_id", "respondent_key", name="uq_feedback_ticket_respondent"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)  # 1 (very unhappy) .. 5 (very happy)
    comment: Mapped[str | None] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(String(30))
    # Reporter's keyed hash for messaging channels; "web" for the tracking page.
    respondent_key: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MessageTemplate(Base):
    """Admin overrides of the built-in message templates (services/notifications.py TEMPLATES)."""

    __tablename__ = "message_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), unique=True)
    body: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(60))
    target_type: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ConversationSession(Base):
    """State for menu-driven messaging channels (mock WhatsApp / USSD)."""

    __tablename__ = "conversation_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel: Mapped[str] = mapped_column(String(30))
    sender_reference: Mapped[str] = mapped_column(String(100), index=True)
    step: Mapped[str] = mapped_column(String(30), default="start")
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    language: Mapped[str | None] = mapped_column(String(10))
    # WhatsApp allows free-form replies only within 24 h of the resident's last message.
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProcessedMessage(Base):
    """Provider message IDs already handled, so webhook retries are not processed twice."""

    __tablename__ = "processed_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(30))
    message_id: Mapped[str] = mapped_column(String(200))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("provider", "message_id"),)


# --- Hire a fixer: paid private jobs (homes, shops, compounds). Public problems stay free (tickets). ---

class JobStatus(StrEnum):
    open = "open"  # posted, collecting prices
    assigned = "assigned"  # customer accepted a price
    in_progress = "in_progress"
    done = "done"  # fixer says it is finished; waiting for the customer to confirm
    completed = "completed"
    disputed = "disputed"
    cancelled = "cancelled"


class FixerProfile(Base):
    __tablename__ = "fixer_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    skills: Mapped[list] = mapped_column(JSON, default=list)  # skill codes, see services/hire.py SKILLS
    zone_ids: Mapped[list] = mapped_column(JSON, default=list)  # empty = any zone
    area_text: Mapped[str | None] = mapped_column(String(200))
    bio: Mapped[str | None] = mapped_column(Text)
    # Mobile money wallet for payouts (Stage 2). Encrypted like resident contacts.
    momo_number_encrypted: Mapped[str | None] = mapped_column(Text)
    momo_network: Mapped[str | None] = mapped_column(String(20))  # mtn | telecel | airteltigo
    id_type: Mapped[str | None] = mapped_column(String(30))  # ghana_card | voter_id | passport | trade_cert
    id_last4: Mapped[str | None] = mapped_column(String(4))  # never the full number
    # Trust badges, set by a coordinator after checking in person (the ID itself is never stored).
    id_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    references_checked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    # Listed on the public "Find a fixer" page (first name, last initial, area, skills, ratings; never contact details).
    public_profile: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    years_experience: Mapped[int | None] = mapped_column(Integer)
    languages: Mapped[str | None] = mapped_column(String(200))  # e.g. "English, Twi, Ga"
    # Optional: approval and account messages are also emailed here (fixers sign in with their phone).
    email: Mapped[str | None] = mapped_column(String(200))
    # pending -> approved | rejected; approved <-> paused
    approval_status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(foreign_keys=[user_id])


class FixerPhoto(Base):
    """A fixer's profile picture ('avatar') or a picture of past work ('work').

    Re-encoded on upload (no EXIF/GPS) and served by an unguessable token, only while the fixer is approved.
    """
    __tablename__ = "fixer_photos"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # avatar | work
    storage_key: Mapped[str] = mapped_column(String(200))
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    caption: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ServiceJob(Base):
    __tablename__ = "service_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    skill: Mapped[str] = mapped_column(String(30), index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    location_text: Mapped[str] = mapped_column(String(300))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("zones.id"))
    preferred_time: Mapped[str | None] = mapped_column(String(120))
    budget_hint: Mapped[float | None] = mapped_column(Float)
    digital_address: Mapped[str | None] = mapped_column(String(20))  # GhanaPost GPS, e.g. GA-183-8164
    job_type: Mapped[str] = mapped_column(String(20), default="repair", server_default="repair")  # repair | inspection
    intake_answers: Mapped[dict | None] = mapped_column(JSON)  # self-check answers {question: yes|no|not_sure}
    source_ticket: Mapped[str | None] = mapped_column(String(20))  # public report sent here as private work
    customer_name: Mapped[str] = mapped_column(String(120))
    customer_contact_encrypted: Mapped[str] = mapped_column(Text)
    customer_contact_preference: Mapped[str] = mapped_column(String(20), default="whatsapp")  # whatsapp | sms
    # The customer manages the job through a secret link; only its hash is stored.
    manage_token_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default=JobStatus.open, index=True)
    accepted_quote_id: Mapped[int | None] = mapped_column(Integer)  # service_quotes.id (no FK: tables refer to each other)
    fixer_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    amount: Mapped[float | None] = mapped_column(Float)  # agreed price, GHS
    platform_fee: Mapped[float | None] = mapped_column(Float)
    payment_method: Mapped[str | None] = mapped_column(String(20))  # cash (Stage 1) | mobile_money (Stage 2)
    # unpaid | paid_cash | cash_unconfirmed | held | released | refunded
    payment_status: Mapped[str] = mapped_column(String(20), default="unpaid")
    payment_reference: Mapped[str | None] = mapped_column(String(100))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    fixer: Mapped[User | None] = relationship(foreign_keys=[fixer_user_id])
    quotes: Mapped[list["ServiceQuote"]] = relationship(
        back_populates="job", foreign_keys="ServiceQuote.job_id", order_by="ServiceQuote.amount")
    events: Mapped[list["ServiceJobEvent"]] = relationship(back_populates="job", order_by="ServiceJobEvent.id")
    photos: Mapped[list["ServiceJobPhoto"]] = relationship(back_populates="job", order_by="ServiceJobPhoto.id")
    reviews: Mapped[list["ServiceReview"]] = relationship(back_populates="job")
    variations: Mapped[list["ServiceVariation"]] = relationship(back_populates="job", order_by="ServiceVariation.id")


class ServiceQuote(Base):
    __tablename__ = "service_quotes"
    __table_args__ = (UniqueConstraint("job_id", "fixer_user_id", name="uq_quote_job_fixer"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("service_jobs.id"), index=True)
    fixer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[float] = mapped_column(Float)
    available_text: Mapped[str] = mapped_column(String(120))  # "Today 3pm"
    # Itemised price: amount = labour + materials
    labour_amount: Mapped[float | None] = mapped_column(Float)
    materials_amount: Mapped[float | None] = mapped_column(Float)
    warranty_days: Mapped[int | None] = mapped_column(Integer)  # workmanship guarantee; 0 = none
    duration_text: Mapped[str | None] = mapped_column(String(120))  # "2 days"
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | accepted | declined | withdrawn
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    job: Mapped[ServiceJob] = relationship(back_populates="quotes", foreign_keys=[job_id])
    fixer: Mapped[User] = relationship()


class ServiceJobEvent(Base):
    __tablename__ = "service_job_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("service_jobs.id"), index=True)
    actor_kind: Mapped[str] = mapped_column(String(20))  # customer | fixer | staff | system
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    event_type: Mapped[str] = mapped_column(String(40))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    job: Mapped[ServiceJob] = relationship(back_populates="events")


class ServiceJobPhoto(Base):
    __tablename__ = "service_job_photos"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("service_jobs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # problem | before | after
    storage_key: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    uploaded_by_kind: Mapped[str] = mapped_column(String(20))  # customer | fixer
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    job: Mapped[ServiceJob] = relationship(back_populates="photos")


class ServiceReview(Base):
    """Ratings both ways: the customer rates the fixer, the fixer rates the customer."""

    __tablename__ = "service_reviews"
    __table_args__ = (UniqueConstraint("job_id", "direction", name="uq_review_job_direction"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("service_jobs.id"), index=True)
    direction: Mapped[str] = mapped_column(String(20))  # customer_to_fixer | fixer_to_customer
    fixer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)  # 1..5
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    job: Mapped[ServiceJob] = relationship(back_populates="reviews")


class ServiceVariation(Base):
    """Extra work found after the fixer arrives. It must be approved by the customer before it is done."""

    __tablename__ = "service_variations"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("service_jobs.id"), index=True)
    fixer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | approved | declined
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    job: Mapped[ServiceJob] = relationship(back_populates="variations")
