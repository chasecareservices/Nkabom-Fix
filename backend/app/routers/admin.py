"""Pilot configuration (Week 0 setup): zones, categories, organizations, SLA policies, users, message templates.

Zones, categories, organizations and users are deactivated rather than deleted, so ticket history stays intact.
Every change is written to the audit log. User management is admin-only (prevents role escalation);
everything else is open to coordinators as well.
"""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (AuditLog, Category, MessageTemplate, Organization, PartnerContact, Role, RouteRule,
                      SLAPolicy, User, Zone)
from ..security import hash_password, normalize_phone, require_roles
from ..services.notifications import TEMPLATES, PLACEHOLDERS, validate_template
from ..services import partners
from ..services.tickets import audit
from ..services.triage import aware

router = APIRouter(prefix="/admin", tags=["admin-config"])
CONFIG = require_roles(Role.coordinator)
ADMIN = require_roles()  # admin only

ORG_TYPES = {"municipal", "utility", "waste_operator", "facility", "zone_team", "coordination"}


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _commit(db: Session, what: str):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"A {what} with that code or name already exists")


def _add(db: Session, obj, what: str):
    db.add(obj)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"A {what} with that code or name already exists")


def _changes(obj, data: dict) -> str:
    diffs = []
    for k, v in data.items():
        old = getattr(obj, k)
        if old != v:
            diffs.append(f"{k}: {old!r} → {v!r}" if k != "boundary_geometry" else "boundary updated")
            setattr(obj, k, v)
    return "; ".join(diffs) or "no change"


# ---------------------------------------------------------------- zones
def _validate_polygon(g: dict | None) -> dict | None:
    if g is None:
        return None
    try:
        assert g.get("type") in ("Polygon", "MultiPolygon")
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        assert polys
        for poly in polys:
            ring = poly[0]
            assert len(ring) >= 4 and ring[0] == ring[-1]
            for lng, lat in ring:
                assert -180 <= float(lng) <= 180 and -90 <= float(lat) <= 90
    except (AssertionError, KeyError, IndexError, TypeError, ValueError):
        raise ValueError(
            'Boundary must be a GeoJSON Polygon (or MultiPolygon): {"type":"Polygon","coordinates":[[[lng,lat],...,[first point again]]]}'
        )
    return g


class ZoneIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    population_estimate: int | None = Field(default=None, ge=0)
    boundary_geometry: dict | None = None
    active: bool = True

    @field_validator("boundary_geometry")
    @classmethod
    def _poly(cls, v):
        return _validate_polygon(v)


class ZoneAdminOut(ORM, ZoneIn):
    id: int


@router.get("/zones", response_model=list[ZoneAdminOut])
def list_zones(db: Session = Depends(get_db), _: User = Depends(CONFIG)):
    return db.scalars(select(Zone).order_by(Zone.id)).all()


@router.post("/zones", response_model=ZoneAdminOut)
def create_zone(body: ZoneIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    z = Zone(**body.model_dump())
    _add(db, z, "zone")
    audit(db, user, "zone_created", "zone", z.id, body.code)
    _commit(db, "zone")
    return z


@router.patch("/zones/{zone_id}", response_model=ZoneAdminOut)
def update_zone(zone_id: int, body: ZoneIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    z = db.get(Zone, zone_id) or _404("Zone")
    audit(db, user, "zone_updated", "zone", z.id, _changes(z, body.model_dump()))
    _commit(db, "zone")
    return z


# ---------------------------------------------------------------- categories
class CategoryIn(BaseModel):
    code: str = Field(min_length=2, max_length=50, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=2, max_length=200)
    default_severity: int = Field(default=3, ge=1, le=5)
    community_resolvable: bool = False
    sensitive: bool = False
    default_organization_id: int | None = None
    active: bool = True


class CategoryAdminOut(ORM, CategoryIn):
    id: int


def _check_org(db: Session, org_id: int | None):
    if org_id is not None and not db.get(Organization, org_id):
        raise HTTPException(400, "Unknown organization")


@router.get("/categories", response_model=list[CategoryAdminOut])
def list_categories(db: Session = Depends(get_db), _: User = Depends(CONFIG)):
    return db.scalars(select(Category).order_by(Category.id)).all()


@router.post("/categories", response_model=CategoryAdminOut)
def create_category(body: CategoryIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    _check_org(db, body.default_organization_id)
    c = Category(**body.model_dump())
    _add(db, c, "category")
    audit(db, user, "category_created", "category", c.id, body.code)
    _commit(db, "category")
    return c


@router.patch("/categories/{category_id}", response_model=CategoryAdminOut)
def update_category(category_id: int, body: CategoryIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    c = db.get(Category, category_id) or _404("Category")
    _check_org(db, body.default_organization_id)
    audit(db, user, "category_updated", "category", c.id, _changes(c, body.model_dump()))
    _commit(db, "category")
    return c


# ---------------------------------------------------------------- organizations
class OrganizationIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    type: str
    contact_details: str | None = Field(default=None, max_length=1000)
    active: bool = True

    @field_validator("type")
    @classmethod
    def _type(cls, v):
        if v not in ORG_TYPES:
            raise ValueError("type must be one of: " + ", ".join(sorted(ORG_TYPES)))
        return v


class OrganizationIn2(OrganizationIn):
    # Readiness checklist, one tick per item (services/partners.py READINESS). Missing = not ticked.
    readiness: dict[str, bool] = {}

    @field_validator("readiness")
    @classmethod
    def _keys(cls, v):
        unknown = set(v) - set(partners.READINESS)
        if unknown:
            raise ValueError("Unknown readiness item: " + ", ".join(sorted(unknown)))
        return v


class OrganizationAdminOut(BaseModel):
    id: int
    name: str
    type: str
    contact_details: str | None
    active: bool
    readiness: dict[str, bool]
    ready: bool
    ready_since: datetime | None


def _org_out(o: Organization) -> OrganizationAdminOut:
    return OrganizationAdminOut(id=o.id, name=o.name, type=o.type, contact_details=o.contact_details, active=o.active,
                                readiness={k: bool((o.readiness or {}).get(k)) for k in partners.READINESS},
                                ready=partners.is_ready(o), ready_since=aware(o.ready_since))


@router.get("/organizations/readiness-items")
def readiness_items(_: User = Depends(CONFIG)):
    return partners.READINESS


@router.get("/organizations", response_model=list[OrganizationAdminOut])
def list_orgs(db: Session = Depends(get_db), _: User = Depends(CONFIG)):
    return [_org_out(o) for o in db.scalars(select(Organization).order_by(Organization.name)).all()]


@router.post("/organizations", response_model=OrganizationAdminOut)
def create_org(body: OrganizationIn2, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    o = Organization(**body.model_dump(exclude={"readiness"}), readiness={})
    partners.set_readiness(o, body.readiness)  # a new partner starts "not ready" unless every item is ticked
    _add(db, o, "organization")
    audit(db, user, "organization_created", "organization", o.id, body.name)
    _commit(db, "organization")
    return _org_out(o)


@router.patch("/organizations/{org_id}", response_model=OrganizationAdminOut)
def update_org(org_id: int, body: OrganizationIn2, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    o = db.get(Organization, org_id) or _404("Organization")
    detail = _changes(o, body.model_dump(exclude={"readiness"}))
    before = partners.is_ready(o)
    old = dict(o.readiness or {})
    partners.set_readiness(o, body.readiness)
    ticked = [k for k in partners.READINESS if o.readiness.get(k) and not old.get(k)]
    unticked = [k for k in partners.READINESS if old.get(k) and not o.readiness.get(k)]
    if ticked or unticked:
        detail = "; ".join(x for x in (detail if detail != "no change" else "",
                                        f"ticked {', '.join(ticked)}" if ticked else "",
                                        f"unticked {', '.join(unticked)}" if unticked else "") if x)
    if before != partners.is_ready(o):
        detail += "; now READY" if partners.is_ready(o) else "; now NOT READY"
    audit(db, user, "organization_updated", "organization", o.id, detail)
    _commit(db, "organization")
    return _org_out(o)


# ---------------------------------------------------------------- partner contacts
class ContactIn(BaseModel):
    organization_id: int
    role: str
    name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=200)
    active: bool = True

    @field_validator("role")
    @classmethod
    def _role(cls, v):
        if v not in partners.CONTACT_ROLES:
            raise ValueError("role must be one of: " + ", ".join(partners.CONTACT_ROLES))
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        return _alert_phone(v)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = (v or "").strip()
        if v and ("@" not in v or " " in v or "." not in v.split("@")[-1]):
            raise ValueError("Enter a valid email address")
        return v or None


class ContactOut(ORM, ContactIn):
    id: int


def _check_contact(db: Session, body: ContactIn):
    if not db.get(Organization, body.organization_id):
        raise HTTPException(400, "Unknown organization")
    if not body.phone and not body.email:
        raise HTTPException(400, "Give a phone number or an email address, so the contact can be reached")


@router.get("/partner-contacts", response_model=list[ContactOut])
def list_contacts(db: Session = Depends(get_db), _: User = Depends(CONFIG)):
    return db.scalars(select(PartnerContact).order_by(PartnerContact.organization_id, PartnerContact.id)).all()


@router.post("/partner-contacts", response_model=ContactOut)
def create_contact(body: ContactIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    _check_contact(db, body)
    c = PartnerContact(**body.model_dump())
    _add(db, c, "contact")
    audit(db, user, "partner_contact_created", "partner_contact", c.id, f"{body.role}: {body.name}")
    _commit(db, "contact")
    return c


@router.patch("/partner-contacts/{contact_id}", response_model=ContactOut)
def update_contact(contact_id: int, body: ContactIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    c = db.get(PartnerContact, contact_id) or _404("Contact")
    _check_contact(db, body)
    audit(db, user, "partner_contact_updated", "partner_contact", c.id, _changes(c, body.model_dump()))
    _commit(db, "contact")
    return c


@router.delete("/partner-contacts/{contact_id}", status_code=204)
def delete_contact(contact_id: int, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    c = db.get(PartnerContact, contact_id) or _404("Contact")
    audit(db, user, "partner_contact_deleted", "partner_contact", c.id, f"{c.role}: {c.name}")
    db.delete(c)
    db.commit()


# ---------------------------------------------------------------- routing directory
class RouteIn(BaseModel):
    category_id: int
    zone_id: int | None = None  # empty = every zone
    asset_class: str | None = Field(default=None, max_length=100)
    organization_id: int
    effective_from: date
    approval_reference: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=2000)
    active: bool = True

    @field_validator("asset_class", "approval_reference", "notes")
    @classmethod
    def _blank(cls, v):
        return (v or "").strip() or None


class RouteOut(ORM, RouteIn):
    id: int


def _check_route(db: Session, body: RouteIn):
    if not db.get(Category, body.category_id):
        raise HTTPException(400, "Unknown category")
    if body.zone_id is not None and not db.get(Zone, body.zone_id):
        raise HTTPException(400, "Unknown zone")
    if not db.get(Organization, body.organization_id):
        raise HTTPException(400, "Unknown organization")


@router.get("/routes", response_model=list[RouteOut])
def list_routes(db: Session = Depends(get_db), _: User = Depends(CONFIG)):
    return db.scalars(select(RouteRule).order_by(RouteRule.category_id, RouteRule.zone_id, RouteRule.id)).all()


@router.post("/routes", response_model=RouteOut)
def create_route(body: RouteIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    _check_route(db, body)
    r = RouteRule(**body.model_dump())
    _add(db, r, "route")
    audit(db, user, "route_created", "route_rule", r.id, body.model_dump_json())
    _commit(db, "route")
    return r


@router.patch("/routes/{route_id}", response_model=RouteOut)
def update_route(route_id: int, body: RouteIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    """Tickets already assigned keep the copy of the rule they were routed by."""
    r = db.get(RouteRule, route_id) or _404("Route")
    _check_route(db, body)
    audit(db, user, "route_updated", "route_rule", r.id, _changes(r, body.model_dump()))
    _commit(db, "route")
    return r


# ---------------------------------------------------------------- SLA policies
class SLAIn(BaseModel):
    category_id: int
    organization_type: str | None = None  # None = default for any organization type
    duration_hours: int = Field(ge=1, le=24 * 90)
    remind_before_hours: int = Field(default=12, ge=0, le=24 * 30)
    oversight_after_overdue_hours: int | None = Field(default=48, ge=0, le=24 * 90)
    accept_within_hours: int | None = Field(default=48, ge=1, le=24 * 30)  # empty = no accept clock
    first_action_within_hours: int | None = Field(default=None, ge=1, le=24 * 90)  # empty = no first-action clock

    @field_validator("organization_type")
    @classmethod
    def _type(cls, v):
        if v in (None, ""):
            return None
        if v not in ORG_TYPES:
            raise ValueError("organization_type must be empty or one of: " + ", ".join(sorted(ORG_TYPES)))
        return v


class SLAOut(BaseModel):
    id: int
    category_id: int
    organization_type: str | None
    duration_hours: int
    remind_before_hours: int
    oversight_after_overdue_hours: int | None
    accept_within_hours: int | None
    first_action_within_hours: int | None


def _sla_out(p: SLAPolicy) -> SLAOut:
    r = p.escalation_rules or {}
    return SLAOut(id=p.id, category_id=p.category_id, organization_type=p.organization_type,
                  duration_hours=p.duration_hours, remind_before_hours=r.get("remind_before_hours", 12),
                  oversight_after_overdue_hours=r.get("oversight_after_overdue_hours"),
                  accept_within_hours=r.get("accept_within_hours", 48),
                  first_action_within_hours=r.get("first_action_within_hours"))


def _apply_sla(db: Session, p: SLAPolicy, body: SLAIn, exclude_id: int | None = None) -> None:
    if not db.get(Category, body.category_id):
        raise HTTPException(400, "Unknown category")
    clash = db.scalar(select(SLAPolicy).where(SLAPolicy.category_id == body.category_id,
                                              SLAPolicy.organization_type.is_(None) if body.organization_type is None
                                              else SLAPolicy.organization_type == body.organization_type))
    if clash and clash.id != exclude_id:
        raise HTTPException(409, "A policy for this category and organization type already exists; edit it instead")
    p.category_id = body.category_id
    p.organization_type = body.organization_type
    p.duration_hours = body.duration_hours
    p.escalation_rules = {"remind_before_hours": body.remind_before_hours,
                          "oversight_after_overdue_hours": body.oversight_after_overdue_hours,
                          "accept_within_hours": body.accept_within_hours,
                          "first_action_within_hours": body.first_action_within_hours}


@router.get("/sla-policies", response_model=list[SLAOut])
def list_sla(db: Session = Depends(get_db), _: User = Depends(CONFIG)):
    return [_sla_out(p) for p in db.scalars(select(SLAPolicy).order_by(SLAPolicy.category_id, SLAPolicy.id)).all()]


@router.post("/sla-policies", response_model=SLAOut)
def create_sla(body: SLAIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    p = SLAPolicy()
    _apply_sla(db, p, body)
    db.add(p)
    db.flush()
    audit(db, user, "sla_created", "sla_policy", p.id, body.model_dump_json())
    db.commit()
    return _sla_out(p)


@router.patch("/sla-policies/{policy_id}", response_model=SLAOut)
def update_sla(policy_id: int, body: SLAIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    p = db.get(SLAPolicy, policy_id) or _404("SLA policy")
    before = _sla_out(p).model_dump_json()
    _apply_sla(db, p, body, exclude_id=p.id)
    audit(db, user, "sla_updated", "sla_policy", p.id, f"{before} → {body.model_dump_json()}")
    db.commit()
    return _sla_out(p)


@router.delete("/sla-policies/{policy_id}", status_code=204)
def delete_sla(policy_id: int, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    p = db.get(SLAPolicy, policy_id) or _404("SLA policy")
    audit(db, user, "sla_deleted", "sla_policy", p.id, _sla_out(p).model_dump_json())
    db.delete(p)
    db.commit()


# ---------------------------------------------------------------- users (admin only)
def _alert_phone(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    if not all(ch.isdigit() or ch in "+ -()" for ch in v) or not 9 <= sum(ch.isdigit() for ch in v) <= 15:
        raise ValueError("WhatsApp number must be a phone number, e.g. +233 24 400 0000")
    return normalize_phone(v)


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    phone_or_email: str = Field(min_length=3, max_length=200)
    alert_phone: str | None = Field(default=None, max_length=30)
    role: Role
    organization_id: int | None = None
    password: str = Field(min_length=12, max_length=200)

    @field_validator("alert_phone")
    @classmethod
    def _phone(cls, v):
        return _alert_phone(v)


class UserUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    alert_phone: str | None = Field(default=None, max_length=30)
    role: Role
    organization_id: int | None = None

    @field_validator("alert_phone")
    @classmethod
    def _phone(cls, v):
        return _alert_phone(v)
    status: str = Field(pattern="^(active|disabled)$")
    new_password: str | None = Field(default=None, min_length=12, max_length=200)


class UserAdminOut(ORM):
    id: int
    name: str
    phone_or_email: str
    alert_phone: str | None
    role: str
    organization_id: int | None
    status: str
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def _tz(cls, v):
        return aware(v)


def _check_user_org(db: Session, role: Role, org_id: int | None):
    _check_org(db, org_id)
    if role == Role.responder and org_id is None:
        raise HTTPException(400, "Responders must belong to an organization")


@router.get("/users", response_model=list[UserAdminOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(ADMIN)):
    return db.scalars(select(User).order_by(User.name)).all()


@router.post("/users", response_model=UserAdminOut)
def create_user(body: UserCreate, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    _check_user_org(db, body.role, body.organization_id)
    u = User(name=body.name, phone_or_email=body.phone_or_email.strip().lower(), alert_phone=body.alert_phone,
             role=body.role.value,
             organization_id=body.organization_id, password_hash=hash_password(body.password))
    _add(db, u, "user")
    audit(db, user, "user_created", "user", u.id, f"{u.phone_or_email} as {u.role}")
    _commit(db, "user")
    return u


@router.patch("/users/{user_id}", response_model=UserAdminOut)
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db), user: User = Depends(ADMIN)):
    u = db.get(User, user_id) or _404("User")
    _check_user_org(db, body.role, body.organization_id)
    if u.id == user.id and (body.role != Role.admin or body.status != "active"):
        raise HTTPException(400, "You cannot remove your own admin access")
    detail = _changes(u, {"name": body.name, "role": body.role.value, "organization_id": body.organization_id,
                          "status": body.status, "alert_phone": body.alert_phone})
    if body.new_password:
        u.password_hash = hash_password(body.new_password)
        detail += "; password reset"
    audit(db, user, "user_updated", "user", u.id, detail)
    db.commit()
    return u


# ---------------------------------------------------------------- message templates
class TemplateOut(BaseModel):
    key: str
    body: str
    default_body: str
    customized: bool


class TemplateIn(BaseModel):
    body: str = Field(min_length=3, max_length=1000)


@router.get("/templates", response_model=list[TemplateOut])
def list_templates(db: Session = Depends(get_db), _: User = Depends(CONFIG)):
    overrides = {t.key: t.body for t in db.scalars(select(MessageTemplate)).all()}
    return [TemplateOut(key=k, body=overrides.get(k, v), default_body=v, customized=k in overrides)
            for k, v in TEMPLATES.items()]


@router.get("/templates/placeholders", response_model=list[str])
def placeholders(_: User = Depends(CONFIG)):
    return sorted(PLACEHOLDERS)


@router.put("/templates/{key}", response_model=TemplateOut)
def save_template(key: str, body: TemplateIn, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    if key not in TEMPLATES:
        _404("Template")
    try:
        validate_template(body.body)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    t = db.scalar(select(MessageTemplate).where(MessageTemplate.key == key))
    if t is None:
        t = MessageTemplate(key=key, body=body.body, updated_by=user.id)
        db.add(t)
    else:
        t.body, t.updated_by = body.body, user.id
    audit(db, user, "template_updated", "template", None, f"{key}: {body.body}")
    db.commit()
    return TemplateOut(key=key, body=t.body, default_body=TEMPLATES[key], customized=True)


@router.delete("/templates/{key}", response_model=TemplateOut)
def reset_template(key: str, db: Session = Depends(get_db), user: User = Depends(CONFIG)):
    if key not in TEMPLATES:
        _404("Template")
    t = db.scalar(select(MessageTemplate).where(MessageTemplate.key == key))
    if t:
        db.delete(t)
        audit(db, user, "template_reset", "template", None, key)
        db.commit()
    return TemplateOut(key=key, body=TEMPLATES[key], default_body=TEMPLATES[key], customized=False)


# ---------------------------------------------------------------- audit log
class AuditOut(BaseModel):
    id: int
    actor_name: str | None
    action: str
    target_type: str
    target_id: int | None
    detail: str | None
    created_at: datetime


@router.get("/audit-log", response_model=list[AuditOut])
def audit_log(action: str | None = None, limit: int = 200, db: Session = Depends(get_db),
              _: User = Depends(ADMIN)):
    q = select(AuditLog, User.name).outerjoin(User, User.id == AuditLog.actor_id)
    if action:
        q = q.where(AuditLog.action == action)
    rows = db.execute(q.order_by(AuditLog.id.desc()).limit(min(limit, 1000))).all()
    return [AuditOut(id=a.id, actor_name=name, action=a.action, target_type=a.target_type, target_id=a.target_id,
                     detail=a.detail, created_at=aware(a.created_at)) for a, name in rows]


def _404(what: str):
    raise HTTPException(404, f"{what} not found")
