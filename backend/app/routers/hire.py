"""Hire a fixer: API for customers (secret job link), fixers (signed in) and coordinators.

Customers have no account. Posting a job returns a secret key; the customer's browser sends it in the
X-Job-Key header. Only a hash of the key is stored.
"""
import re
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import storage
from ..db import get_db
from ..models import (FixerPhoto, FixerProfile, JobStatus as J, Role, ServiceJob, ServiceJobPhoto, ServiceQuote, ServiceReview,
                      User, Zone)
from ..ratelimit import public_rate_limit
from ..security import (current_user, decrypt_contact, encrypt_contact, hash_password, mask_contact,
                        normalize_phone, require_roles)
from ..services import hire as svc
from ..services.tickets import audit
from ..services.triage import find_zone

router = APIRouter(prefix="/hire", tags=["hire"])
COORD = require_roles(Role.coordinator)
MAX_PHOTOS = 6
MAX_WORK_PHOTOS = 8
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def fixer_only(user: User = Depends(current_user)) -> User:
    if user.role != Role.fixer.value:
        raise HTTPException(403, "Only fixer accounts can do this")
    return user


# --- schemas -------------------------------------------------------------------------------------------

def _skills(v: list[str]) -> list[str]:
    unknown = [s for s in v if s not in svc.SKILLS]
    if unknown:
        raise ValueError(f"Unknown skill: {', '.join(unknown)}")
    if not v:
        raise ValueError("Choose at least one skill")
    return list(dict.fromkeys(v))


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _email(v: str | None) -> str | None:
    v = (v or "").strip().lower()
    if not v:
        return None
    if not _EMAIL.match(v):
        raise ValueError("Enter a valid email address, like name@example.com")
    return v


def _phone(v: str) -> str:
    phone = normalize_phone(v)
    if sum(ch.isdigit() for ch in phone) < 9:
        raise ValueError("Enter a valid phone number")
    return phone


class FixerSignupIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(max_length=30)
    password: str = Field(min_length=12, max_length=200)
    skills: list[str]
    zone_ids: list[int] = []
    area_text: str | None = Field(default=None, max_length=200)
    bio: str | None = Field(default=None, max_length=1000)
    momo_number: str | None = Field(default=None, max_length=30)
    momo_network: Literal["mtn", "telecel", "airteltigo"] | None = None
    id_type: Literal["ghana_card", "voter_id", "passport", "trade_cert"] | None = None
    id_last4: str | None = Field(default=None, pattern=r"^[A-Za-z0-9]{4}$")
    public_profile: bool = False
    email: str | None = Field(default=None, max_length=200)
    agree_terms: bool

    @field_validator("email")
    @classmethod
    def _v_email(cls, v: str | None) -> str | None:
        return _email(v)

    @field_validator("skills")
    @classmethod
    def _v_skills(cls, v: list[str]) -> list[str]:
        return _skills(v)

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v: str) -> str:
        return _phone(v)

    @field_validator("agree_terms")
    @classmethod
    def _agree(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must agree to the fixer terms")
        return v


class FixerUpdateIn(BaseModel):
    skills: list[str]
    zone_ids: list[int] = []
    area_text: str | None = Field(default=None, max_length=200)
    bio: str | None = Field(default=None, max_length=1000)
    alert_phone: str | None = Field(default=None, max_length=30)
    momo_number: str | None = Field(default=None, max_length=30)
    momo_network: Literal["mtn", "telecel", "airteltigo"] | None = None
    public_profile: bool | None = None
    years_experience: int | None = Field(default=None, ge=0, le=60)
    languages: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=200)

    @field_validator("email")
    @classmethod
    def _v_email(cls, v: str | None) -> str | None:
        return _email(v)

    @field_validator("skills")
    @classmethod
    def _v_skills(cls, v: list[str]) -> list[str]:
        return _skills(v)


class JobIn(BaseModel):
    skill: str
    title: str = Field(min_length=4, max_length=120)
    description: str = Field(min_length=10, max_length=2000)
    location_text: str = Field(min_length=3, max_length=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    preferred_time: str | None = Field(default=None, max_length=120)
    budget_hint: float | None = Field(default=None, gt=0, le=100000)
    digital_address: str | None = Field(default=None, max_length=20)
    job_type: Literal["repair", "inspection"] = "repair"
    intake_answers: dict[str, str] | None = None
    source_ticket: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,4}-[A-Za-z0-9]{4,10}$")
    customer_name: str = Field(min_length=2, max_length=120)
    customer_phone: str = Field(max_length=30)
    contact_preference: Literal["whatsapp", "sms"] = "whatsapp"
    agree_terms: bool

    @field_validator("customer_phone")
    @classmethod
    def _v_phone(cls, v: str) -> str:
        return _phone(v)

    @field_validator("skill")
    @classmethod
    def _skill(cls, v: str) -> str:
        if v not in svc.SKILLS:
            raise ValueError("Unknown type of work")
        return v

    @field_validator("agree_terms")
    @classmethod
    def _agree(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Please agree to share your details with the fixer you choose")
        return v

    @field_validator("digital_address")
    @classmethod
    def _gps(cls, v: str | None) -> str | None:
        if not v or not v.strip():
            return None
        code = v.strip().upper().replace(" ", "")
        if not re.fullmatch(r"[A-Z]{2}-?\d{3,4}-?\d{3,4}", code):
            raise ValueError("Enter a GhanaPost GPS address like GA-183-8164, or leave it empty")
        if "-" not in code:
            code = f"{code[:2]}-{code[2:-4]}-{code[-4:]}"
        return code

    @field_validator("intake_answers")
    @classmethod
    def _answers(cls, v: dict[str, str] | None) -> dict[str, str] | None:
        if not v:
            return None
        if len(v) > 10 or any(len(k) > 200 or a not in svc.ANSWERS for k, a in v.items()):
            raise ValueError("Answer each check with yes, no or not sure")
        return v


class QuoteIn(BaseModel):
    labour_amount: float | None = Field(default=None, gt=0, le=100000)  # labour or inspection fee
    materials_amount: float = Field(default=0, ge=0, le=100000)
    amount: float | None = Field(default=None, gt=0, le=100000)  # older clients: one total, treated as labour
    warranty_days: int = Field(default=0, ge=0, le=730)
    duration_text: str | None = Field(default=None, max_length=120)
    available_text: str = Field(min_length=2, max_length=120)
    message: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _labour(self):
        if self.labour_amount is None:
            if self.amount is None:
                raise ValueError("Enter your price for labour")
            self.labour_amount = self.amount
        if self.labour_amount + self.materials_amount > 100000:
            raise ValueError("The total price is too high")
        return self


class VariationIn(BaseModel):
    amount: float = Field(gt=0, le=100000)
    reason: str = Field(min_length=5, max_length=500)


class VariationDecisionIn(BaseModel):
    variation_id: int
    approve: bool


class BadgesIn(BaseModel):
    id_verified: bool
    references_checked: bool


class AcceptIn(BaseModel):
    quote_id: int


class ConfirmIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)
    paid: bool = True


class RateIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class OptionalNoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class ReviewIn(BaseModel):
    decision: Literal["approved", "paused", "rejected"]
    note: str | None = Field(default=None, max_length=500)


class SettleIn(BaseModel):
    outcome: Literal["completed", "cancelled"]
    note: str = Field(min_length=3, max_length=1000)


# --- serialisation -------------------------------------------------------------------------------------

def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _photos(db: Session, user_id: int, with_ids: bool = False) -> tuple[dict | None, list[dict]]:
    """The fixer's profile picture and their pictures of past work, oldest work first."""
    rows = db.scalars(select(FixerPhoto).where(FixerPhoto.user_id == user_id).order_by(FixerPhoto.id)).all()

    def card(p: FixerPhoto) -> dict:
        out = {"token": p.token, "caption": p.caption}
        return {**out, "id": p.id} if with_ids else out
    avatar = next((card(p) for p in reversed(rows) if p.kind == "avatar"), None)
    return avatar, [card(p) for p in rows if p.kind == "work"]


def _about(db: Session, user: User, profile: FixerProfile | None, with_ids: bool = False) -> dict:
    avatar, work = _photos(db, user.id, with_ids)
    return {"avatar": avatar, "work_photos": work,
            "years_experience": profile.years_experience if profile else None,
            "languages": profile.languages if profile else None}


def _fixer_card(db: Session, user: User) -> dict:
    profile = db.scalar(select(FixerProfile).where(FixerProfile.user_id == user.id))
    stats = svc.fixer_stats(db, user.id)
    stats.pop("earned", None)  # a fixer's income is their business
    return {"id": user.id, "name": user.name, "area": profile.area_text if profile else None,
            "skills": profile.skills if profile else [], "bio": profile.bio if profile else None,
            "public_profile": bool(profile and profile.public_profile),
            "id_verified": bool(profile and profile.id_verified),
            "references_checked": bool(profile and profile.references_checked),
            **_about(db, user, profile), **stats}


def _quote(q: ServiceQuote) -> dict:
    return {"id": q.id, "amount": q.amount, "labour_amount": q.labour_amount, "materials_amount": q.materials_amount,
            "warranty_days": q.warranty_days, "duration_text": q.duration_text, "available_text": q.available_text,
            "message": q.message, "status": q.status, "created_at": _iso(q.created_at)}


def _job_base(job: ServiceJob) -> dict:
    return {
        "id": job.id, "code": job.code, "skill": job.skill, "skill_name": svc.SKILLS.get(job.skill, job.skill),
        "title": job.title, "description": job.description, "location_text": job.location_text,
        "preferred_time": job.preferred_time, "budget_hint": job.budget_hint, "status": job.status,
        "job_type": job.job_type or "repair", "digital_address": job.digital_address,
        "intake_answers": job.intake_answers or {}, "source_ticket": job.source_ticket,
        "variations": [{"id": v.id, "amount": v.amount, "reason": v.reason, "status": v.status,
                        "created_at": _iso(v.created_at)} for v in job.variations],
        "amount": job.amount, "platform_fee": job.platform_fee, "payment_method": job.payment_method,
        "payment_status": job.payment_status, "created_at": _iso(job.created_at),
        "assigned_at": _iso(job.assigned_at), "done_at": _iso(job.done_at), "completed_at": _iso(job.completed_at),
        "photos": [{"id": p.id, "kind": p.kind, "created_at": _iso(p.created_at)} for p in job.photos],
        "events": [{"type": e.event_type, "actor": e.actor_kind, "note": e.note, "at": _iso(e.created_at)}
                   for e in job.events],
    }


def _review(job: ServiceJob, direction: str) -> dict | None:
    r = next((r for r in job.reviews if r.direction == direction), None)
    return {"rating": r.rating, "comment": r.comment} if r else None


def customer_view(db: Session, job: ServiceJob) -> dict:
    out = _job_base(job)
    out["customer_name"] = job.customer_name
    out["quotes"] = [{**_quote(q), "fixer": _fixer_card(db, q.fixer)}
                     for q in job.quotes if q.status in ("pending", "accepted")]
    out["fixer"] = None
    if job.fixer:
        out["fixer"] = _fixer_card(db, job.fixer)
        if job.status in (J.assigned, J.in_progress, J.done, J.disputed):  # contact only once chosen
            out["fixer"]["phone"] = job.fixer.alert_phone or job.fixer.phone_or_email
    out["my_review"] = _review(job, "customer_to_fixer")
    out["auto_confirm_hours"] = svc.settings.hire_auto_confirm_hours
    return out


def fixer_view(db: Session, job: ServiceJob, fixer: User) -> dict:
    out = _job_base(job)
    mine = job.fixer_user_id == fixer.id
    quote = next((q for q in job.quotes if q.fixer_user_id == fixer.id), None)
    out["my_quote"] = _quote(quote) if quote else None
    out["quote_count"] = sum(1 for q in job.quotes if q.status in ("pending", "accepted"))
    out["assigned_to_me"] = mine
    out["earnings"] = round((job.amount or 0) - (job.platform_fee or 0), 2) if mine and job.amount else None
    if not mine:  # before the customer chooses them, fixers see the area but not who or exactly where
        out["photos"] = [p for p in out["photos"] if p["kind"] == "problem"]
        out["events"] = []
        out["amount"] = out["platform_fee"] = None
        out["variations"] = []
    if mine and job.status in (J.assigned, J.in_progress, J.done, J.disputed):
        out["customer"] = {"name": job.customer_name, "phone": decrypt_contact(job.customer_contact_encrypted),
                           "latitude": job.latitude, "longitude": job.longitude}
    elif mine:
        out["customer"] = {"name": job.customer_name}
    if not (mine and job.status in (J.assigned, J.in_progress, J.done, J.disputed)):
        out["digital_address"] = None  # a GhanaPost GPS code is an exact location: only while working on it
    out["customer_review"] = _review(job, "fixer_to_customer") if mine else None
    out["review_from_customer"] = _review(job, "customer_to_fixer") if mine else None
    return out


def staff_view(db: Session, job: ServiceJob) -> dict:
    out = _job_base(job)
    out["customer"] = {"name": job.customer_name, "phone": mask_contact(decrypt_contact(job.customer_contact_encrypted))}
    out["fixer"] = _fixer_card(db, job.fixer) if job.fixer else None
    out["quotes"] = [{"fixer": q.fixer.name, "amount": q.amount, "status": q.status} for q in job.quotes]
    out["reviews"] = [{"direction": r.direction, "rating": r.rating, "comment": r.comment} for r in job.reviews]
    return out


def profile_view(db: Session, user: User, profile: FixerProfile) -> dict:
    return {
        "id": user.id, "name": user.name, "phone": user.phone_or_email, "alert_phone": user.alert_phone,
        "status": profile.approval_status, "skills": profile.skills or [], "zone_ids": profile.zone_ids or [],
        "area_text": profile.area_text, "bio": profile.bio, "momo_network": profile.momo_network,
        "momo_number": mask_contact(decrypt_contact(profile.momo_number_encrypted))
        if profile.momo_number_encrypted else None,
        "id_type": profile.id_type, "id_last4": profile.id_last4, "review_note": profile.review_note,
        "id_verified": bool(profile.id_verified), "references_checked": bool(profile.references_checked),
        "public_profile": bool(profile.public_profile), **_about(db, user, profile, with_ids=True),
        "email": profile.email,
        "created_at": _iso(profile.created_at), **svc.fixer_stats(db, user.id),
    }


# --- helpers -------------------------------------------------------------------------------------------

def _job_by_code(db: Session, code: str, key: str | None) -> ServiceJob:
    job = db.scalar(select(ServiceJob).where(ServiceJob.code == code.strip().upper()))
    if job is None or not svc.token_ok(job, key):
        raise HTTPException(404, "Job not found. Check the link you were sent.")
    return job


def _job_by_id(db: Session, job_id: int) -> ServiceJob:
    job = db.get(ServiceJob, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


def _fixer_can_see(db: Session, job: ServiceJob, fixer: User) -> None:
    if job.fixer_user_id == fixer.id or any(q.fixer_user_id == fixer.id for q in job.quotes):
        return
    profile = svc.profile_for(db, fixer)
    if job.status == J.open and profile.approval_status == "approved" and svc.matches(profile, job):
        return
    raise HTTPException(404, "Job not found")


def _store_photo(db: Session, job: ServiceJob, file: UploadFile, kind: str, by_kind: str,
                 user: User | None) -> ServiceJobPhoto:
    if len(job.photos) >= MAX_PHOTOS * 2:
        raise HTTPException(400, "This job already has the maximum number of photos")
    data, ctype = storage.validate_upload(file)
    if ctype not in IMAGE_TYPES:
        raise HTTPException(400, "Please upload a photo (JPEG, PNG or WebP)")
    key = f"hire-{svc.secrets.token_hex(16)}{storage.ALLOWED[ctype]}"
    storage.backend.put(key, data, ctype)
    photo = ServiceJobPhoto(job_id=job.id, kind=kind, storage_key=key, content_type=ctype,
                            uploaded_by_kind=by_kind, uploaded_by=user.id if user else None)
    db.add(photo)
    svc.add_event(db, job, "photo_added", by_kind, user, f"{kind} photo")
    return photo


def _photo_response(photo: ServiceJobPhoto) -> Response:
    return Response(storage.read_file(photo.storage_key), media_type=photo.content_type,
                    headers={"Cache-Control": "private, no-store"})


def _validate_zones(db: Session, zone_ids: list[int]) -> list[int]:
    if not zone_ids:
        return []
    found = set(db.scalars(select(Zone.id).where(Zone.id.in_(zone_ids))).all())
    if found != set(zone_ids):
        raise HTTPException(400, "Unknown zone")
    return sorted(found)


# --- public --------------------------------------------------------------------------------------------

@router.get("/skills")
def skills():
    return [{"code": k, "name": v, "checks": svc.GUIDES.get(k, {}).get("checks", []),
             "tip": svc.GUIDES.get(k, {}).get("tip"), "inspection": bool(svc.GUIDES.get(k, {}).get("inspection"))}
            for k, v in svc.SKILLS.items()]


def _public_name(name: str) -> str:
    """'Kojo Mensah Boateng' -> 'Kojo B.': enough to recognise, not enough to look someone up."""
    parts = name.split()
    return parts[0] if len(parts) == 1 else f"{parts[0]} {parts[-1][0].upper()}."


def _public_fixers(db: Session):
    return (select(FixerProfile, User).join(User, User.id == FixerProfile.user_id)
            .where(FixerProfile.approval_status == "approved", FixerProfile.public_profile.is_(True),
                   User.status == "active", User.role == Role.fixer.value))


def _public_card(db: Session, user: User, profile: FixerProfile, reviews: int) -> dict:
    stats = svc.fixer_stats(db, user.id)
    recent = db.scalars(select(ServiceReview).where(
        ServiceReview.fixer_user_id == user.id, ServiceReview.direction == "customer_to_fixer",
        ServiceReview.comment.is_not(None), ServiceReview.comment != "")
        .order_by(ServiceReview.created_at.desc()).limit(reviews)).all() if reviews else []
    return {
        "id": user.id, "name": _public_name(user.name), "area": profile.area_text, "bio": profile.bio,
        "skills": [{"code": c, "name": svc.SKILLS[c]} for c in (profile.skills or []) if c in svc.SKILLS],
        "id_verified": bool(profile.id_verified), "references_checked": bool(profile.references_checked),
        "jobs_completed": stats["jobs_completed"], "rating": stats["rating"], "ratings": stats["ratings"],
        **_about(db, user, profile),
        "member_since": profile.created_at.strftime("%B %Y") if profile.created_at else None,
        "reviews": [{"rating": r.rating, "comment": r.comment, "month": r.created_at.strftime("%B %Y")}
                    for r in recent],
    }


@router.get("/fixers")
def public_fixers(skill: str | None = None, db: Session = Depends(get_db)):
    """Approved fixers who chose to be listed. No phone numbers: residents hire through a posted job."""
    rows = db.execute(_public_fixers(db)).all()
    cards = [_public_card(db, u, p, 1) for p, u in rows if not skill or skill in (p.skills or [])]
    # Most trusted first: checks done, then jobs completed, then rating
    cards.sort(key=lambda c: (-(c["id_verified"] + c["references_checked"]), -c["jobs_completed"],
                              -(c["rating"] or 0), c["name"]))
    return cards


@router.get("/fixers/{user_id}")
def public_fixer(user_id: int, db: Session = Depends(get_db)):
    row = db.execute(_public_fixers(db).where(User.id == user_id)).first()
    if row is None:
        raise HTTPException(404, "This fixer is not listed")
    return _public_card(db, row[1], row[0], 10)


@router.get("/photos/{token}")
def fixer_photo_public(token: str, db: Session = Depends(get_db)):
    """Fixer profile and work pictures. Re-encoded on upload, so they carry no location data.

    Served by an unguessable token; nothing is served for a fixer who was turned down or whose account is off.
    """
    photo = db.scalar(select(FixerPhoto).where(FixerPhoto.token == token))
    profile = db.scalar(select(FixerProfile).where(FixerProfile.user_id == photo.user_id)) if photo else None
    if photo is None or profile is None or profile.approval_status == "rejected" or profile.user.status != "active":
        raise HTTPException(404, "Photo not found")
    return Response(storage.read_file(photo.storage_key), media_type="image/webp",
                    headers={"Cache-Control": "public, max-age=3600"})


@router.post("/fixers/signup", status_code=201, dependencies=[Depends(public_rate_limit)])
def fixer_signup(body: FixerSignupIn, db: Session = Depends(get_db)):
    if db.scalar(select(User.id).where(User.phone_or_email == body.phone)):
        raise HTTPException(409, "An account with this phone number already exists. Try signing in.")
    zones = _validate_zones(db, body.zone_ids)
    momo = normalize_phone(body.momo_number) if body.momo_number else None
    user = User(role=Role.fixer.value, name=body.name.strip(), phone_or_email=body.phone,
                password_hash=hash_password(body.password), status="pending")
    db.add(user)
    db.flush()
    db.add(FixerProfile(user_id=user.id, skills=body.skills, zone_ids=zones, area_text=body.area_text,
                        bio=body.bio, momo_number_encrypted=encrypt_contact(momo), momo_network=body.momo_network,
                        id_type=body.id_type, id_last4=body.id_last4.upper() if body.id_last4 else None,
                        public_profile=body.public_profile, email=body.email))
    audit(db, None, "fixer_signup", "user", user.id, f"{body.name} ({', '.join(body.skills)})")
    svc.tell_coordinators(db, "fixer_signup", name=user.name,
                          skills=", ".join(svc.SKILLS[s] for s in body.skills),
                          link=f"{svc.settings.public_url}/staff/hire")
    db.commit()
    return {"status": "pending",
            "message": "Thank you! A coordinator will check your details. We will message you when you are approved."}


@router.post("/jobs", status_code=201, dependencies=[Depends(public_rate_limit)])
def post_job(body: JobIn, db: Session = Depends(get_db)):
    zone = find_zone(db, body.latitude, body.longitude)
    token, token_hash = svc.new_manage_token()
    job = ServiceJob(code=svc.new_code(db), skill=body.skill, title=body.title.strip(),
                     description=body.description.strip(), location_text=body.location_text.strip(),
                     latitude=body.latitude, longitude=body.longitude, zone_id=zone.id if zone else None,
                     preferred_time=body.preferred_time, budget_hint=body.budget_hint,
                     digital_address=body.digital_address, job_type=body.job_type,
                     intake_answers=body.intake_answers,
                     source_ticket=body.source_ticket.upper() if body.source_ticket else None,
                     customer_name=body.customer_name.strip(),
                     customer_contact_encrypted=encrypt_contact(body.customer_phone),
                     customer_contact_preference=body.contact_preference, manage_token_hash=token_hash)
    db.add(job)
    db.flush()
    svc.add_event(db, job, "posted", "customer")
    svc.announce_job(db, job, token)
    db.commit()
    return {"code": job.code, "key": token, "link": svc.customer_link(job, token)}


@router.get("/jobs/{code}")
def get_job(code: str, x_job_key: str | None = Header(default=None), db: Session = Depends(get_db)):
    return customer_view(db, _job_by_code(db, code, x_job_key))


@router.post("/jobs/{code}/photos", status_code=201)
def customer_photo(code: str, file: UploadFile = File(...), x_job_key: str | None = Header(default=None),
                   db: Session = Depends(get_db)):
    job = _job_by_code(db, code, x_job_key)
    if job.status in (J.completed, J.cancelled):
        raise HTTPException(400, "This job is closed")
    _store_photo(db, job, file, "problem", "customer", None)
    return _done(db, job)


@router.get("/jobs/{code}/photos/{photo_id}")
def customer_photo_file(code: str, photo_id: int, x_job_key: str | None = Header(default=None),
                        db: Session = Depends(get_db)):
    job = _job_by_code(db, code, x_job_key)
    photo = next((p for p in job.photos if p.id == photo_id), None)
    if photo is None:
        raise HTTPException(404, "Photo not found")
    return _photo_response(photo)


def _done(db: Session, job: ServiceJob) -> dict:
    db.commit()
    db.refresh(job)
    return customer_view(db, job)


@router.post("/jobs/{code}/accept")
def accept(code: str, body: AcceptIn, x_job_key: str | None = Header(default=None), db: Session = Depends(get_db)):
    job = _job_by_code(db, code, x_job_key)
    svc.accept_quote(db, job, body.quote_id)
    return _done(db, job)


@router.post("/jobs/{code}/variation")
def decide_variation(code: str, body: VariationDecisionIn, x_job_key: str | None = Header(default=None),
                     db: Session = Depends(get_db)):
    job = _job_by_code(db, code, x_job_key)
    svc.decide_variation(db, job, body.variation_id, body.approve)
    return _done(db, job)


@router.post("/jobs/{code}/confirm")
def confirm(code: str, body: ConfirmIn, x_job_key: str | None = Header(default=None),
            db: Session = Depends(get_db)):
    job = _job_by_code(db, code, x_job_key)
    svc.confirm_job(db, job, rating=body.rating, comment=body.comment, paid=body.paid)
    return _done(db, job)


@router.post("/jobs/{code}/dispute")
def dispute(code: str, body: ReasonIn, x_job_key: str | None = Header(default=None),
            db: Session = Depends(get_db)):
    job = _job_by_code(db, code, x_job_key)
    svc.dispute_job(db, job, body.reason)
    return _done(db, job)


@router.post("/jobs/{code}/cancel")
def cancel(code: str, body: OptionalNoteIn, x_job_key: str | None = Header(default=None),
           db: Session = Depends(get_db)):
    job = _job_by_code(db, code, x_job_key)
    svc.cancel_job(db, job, body.note)
    return _done(db, job)


# --- fixers --------------------------------------------------------------------------------------------

@router.get("/fixer/me")
def my_profile(db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    profile = svc.profile_for(db, user)
    db.commit()
    return profile_view(db, user, profile)


@router.put("/fixer/me")
def update_profile(body: FixerUpdateIn, db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    profile = svc.profile_for(db, user)
    profile.skills = body.skills
    profile.zone_ids = _validate_zones(db, body.zone_ids)
    profile.area_text, profile.bio = body.area_text, body.bio
    user.alert_phone = _phone(body.alert_phone) if body.alert_phone else None
    if body.momo_number:
        profile.momo_number_encrypted = encrypt_contact(normalize_phone(body.momo_number))
    if body.momo_network:
        profile.momo_network = body.momo_network
    if body.public_profile is not None:
        profile.public_profile = body.public_profile
    profile.years_experience = body.years_experience
    profile.languages = (body.languages or "").strip() or None
    profile.email = body.email
    db.commit()
    return profile_view(db, user, profile)


def _remove_photo(db: Session, photo: FixerPhoto) -> None:
    storage.backend.delete(photo.storage_key)
    db.delete(photo)


@router.post("/fixer/me/photos", status_code=201)
def add_my_photo(kind: Literal["avatar", "work"] = Form(...), caption: str | None = Form(default=None, max_length=200),
                 file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    profile = svc.profile_for(db, user)
    existing = db.scalars(select(FixerPhoto).where(FixerPhoto.user_id == user.id, FixerPhoto.kind == kind)).all()
    if kind == "work" and len(existing) >= MAX_WORK_PHOTOS:
        raise HTTPException(400, f"You can show up to {MAX_WORK_PHOTOS} work photos. Remove one to add another.")
    data, ctype = storage.validate_upload(file)
    if ctype not in IMAGE_TYPES:
        raise HTTPException(400, "Please upload a photo (JPEG, PNG or WebP)")
    data = storage.clean_image(data, 600 if kind == "avatar" else 1400)
    key = f"fixer-{svc.secrets.token_hex(16)}.webp"
    storage.backend.put(key, data, "image/webp")
    if kind == "avatar":  # one profile picture: the new one replaces the old
        for old in existing:
            _remove_photo(db, old)
    db.add(FixerPhoto(user_id=user.id, kind=kind, storage_key=key, token=svc.secrets.token_urlsafe(24),
                      caption=(caption or "").strip() or None if kind == "work" else None))
    db.commit()
    return profile_view(db, user, profile)


@router.delete("/fixer/me/photos/{photo_id}")
def delete_my_photo(photo_id: int, db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    photo = db.get(FixerPhoto, photo_id)
    if photo is None or photo.user_id != user.id:
        raise HTTPException(404, "Photo not found")
    _remove_photo(db, photo)
    db.commit()
    return profile_view(db, user, svc.profile_for(db, user))


@router.get("/fixer/jobs/open")
def open_jobs(db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    profile = svc.require_approved(db, user)
    jobs = db.scalars(select(ServiceJob).where(ServiceJob.status == J.open,
                                               ServiceJob.skill.in_(profile.skills or ["-"]))
                      .order_by(ServiceJob.created_at.desc()).limit(100)).all()
    return [fixer_view(db, j, user) for j in jobs if svc.matches(profile, j)]


@router.get("/fixer/jobs/mine")
def my_jobs(db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    quoted = select(ServiceQuote.job_id).where(ServiceQuote.fixer_user_id == user.id)
    jobs = db.scalars(select(ServiceJob).where((ServiceJob.fixer_user_id == user.id) | ServiceJob.id.in_(quoted))
                      .order_by(ServiceJob.updated_at.desc()).limit(200)).all()
    return [fixer_view(db, j, user) for j in jobs]


@router.get("/fixer/jobs/{job_id}")
def fixer_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    job = _job_by_id(db, job_id)
    _fixer_can_see(db, job, user)
    return fixer_view(db, job, user)


@router.post("/fixer/jobs/{job_id}/quote")
def quote(job_id: int, body: QuoteIn, db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    job = _job_by_id(db, job_id)
    svc.submit_quote(db, job, user, labour=round(body.labour_amount, 2),
                     materials=round(body.materials_amount, 2), warranty_days=body.warranty_days,
                     duration_text=body.duration_text, available_text=body.available_text, message=body.message)
    db.commit()
    db.refresh(job)
    return fixer_view(db, job, user)


@router.post("/fixer/jobs/{job_id}/withdraw")
def withdraw(job_id: int, db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    job = _job_by_id(db, job_id)
    svc.withdraw_quote(db, job, user)
    db.commit()
    return fixer_view(db, job, user)


@router.post("/fixer/jobs/{job_id}/start")
def start(job_id: int, db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    job = _job_by_id(db, job_id)
    svc.start_job(db, job, user)
    db.commit()
    return fixer_view(db, job, user)


@router.post("/fixer/jobs/{job_id}/variation")
def request_variation(job_id: int, body: VariationIn, db: Session = Depends(get_db),
                      user: User = Depends(fixer_only)):
    job = _job_by_id(db, job_id)
    svc.request_variation(db, job, user, amount=round(body.amount, 2), reason=body.reason.strip())
    db.commit()
    db.refresh(job)
    return fixer_view(db, job, user)


@router.post("/fixer/jobs/{job_id}/done")
def done(job_id: int, body: OptionalNoteIn, db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    job = _job_by_id(db, job_id)
    svc.finish_job(db, job, user, body.note)
    db.commit()
    return fixer_view(db, job, user)


@router.post("/fixer/jobs/{job_id}/rate-customer")
def rate_customer(job_id: int, body: RateIn, db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    job = _job_by_id(db, job_id)
    svc.rate_customer(db, job, user, rating=body.rating, comment=body.comment)
    db.commit()
    db.refresh(job)
    return fixer_view(db, job, user)


@router.post("/fixer/jobs/{job_id}/photos", status_code=201)
def fixer_photo(job_id: int, kind: Literal["before", "after"] = Form(...), file: UploadFile = File(...),
                db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    job = _job_by_id(db, job_id)
    if job.fixer_user_id != user.id or job.status not in (J.assigned, J.in_progress, J.done, J.disputed):
        raise HTTPException(403, "You can add photos to jobs you are working on")
    _store_photo(db, job, file, kind, "fixer", user)
    db.commit()
    db.refresh(job)
    return fixer_view(db, job, user)


@router.get("/fixer/jobs/{job_id}/photos/{photo_id}")
def fixer_photo_file(job_id: int, photo_id: int, db: Session = Depends(get_db), user: User = Depends(fixer_only)):
    job = _job_by_id(db, job_id)
    _fixer_can_see(db, job, user)
    photo = next((p for p in job.photos if p.id == photo_id), None)
    if photo is None or (job.fixer_user_id != user.id and photo.kind != "problem"):
        raise HTTPException(404, "Photo not found")
    return _photo_response(photo)


# --- coordinators --------------------------------------------------------------------------------------

@router.get("/admin/fixers")
def list_fixers(status: str | None = None, db: Session = Depends(get_db), _: User = Depends(COORD)):
    q = select(FixerProfile, User).join(User, User.id == FixerProfile.user_id).order_by(FixerProfile.created_at.desc())
    if status:
        q = q.where(FixerProfile.approval_status == status)
    return [profile_view(db, u, p) for p, u in db.execute(q).all()]


@router.post("/admin/fixers/{user_id}/review")
def review_fixer(user_id: int, body: ReviewIn, db: Session = Depends(get_db), user: User = Depends(COORD)):
    profile = db.scalar(select(FixerProfile).where(FixerProfile.user_id == user_id))
    if profile is None:
        raise HTTPException(404, "Fixer not found")
    svc.review_fixer(db, profile, body.decision, user, body.note)
    audit(db, user, f"fixer_{body.decision}", "user", user_id, body.note)
    db.commit()
    return profile_view(db, profile.user, profile)


@router.post("/admin/fixers/{user_id}/badges")
def fixer_badges(user_id: int, body: BadgesIn, db: Session = Depends(get_db), user: User = Depends(COORD)):
    profile = db.scalar(select(FixerProfile).where(FixerProfile.user_id == user_id))
    if profile is None:
        raise HTTPException(404, "Fixer not found")
    svc.set_badges(db, profile, id_verified=body.id_verified, references_checked=body.references_checked, actor=user)
    audit(db, user, "fixer_badges", "user", user_id,
          f"ID checked: {body.id_verified}; references checked: {body.references_checked}")
    db.commit()
    return profile_view(db, profile.user, profile)


@router.delete("/admin/fixers/{user_id}/photos/{photo_id}")
def remove_fixer_photo(user_id: int, photo_id: int, db: Session = Depends(get_db), user: User = Depends(COORD)):
    """Take down a picture that is not suitable (not their work, a face that is not theirs, contact details...)."""
    photo = db.get(FixerPhoto, photo_id)
    profile = db.scalar(select(FixerProfile).where(FixerProfile.user_id == user_id))
    if photo is None or profile is None or photo.user_id != user_id:
        raise HTTPException(404, "Photo not found")
    _remove_photo(db, photo)
    audit(db, user, "fixer_photo_removed", "user", user_id, photo.kind)
    db.commit()
    return profile_view(db, profile.user, profile)


@router.get("/admin/jobs")
def list_jobs(status: str | None = None, db: Session = Depends(get_db), _: User = Depends(COORD)):
    q = select(ServiceJob).order_by(ServiceJob.updated_at.desc()).limit(300)
    if status:
        q = q.where(ServiceJob.status == status)
    return [staff_view(db, j) for j in db.scalars(q).all()]


@router.post("/admin/jobs/{job_id}/settle")
def settle(job_id: int, body: SettleIn, db: Session = Depends(get_db), user: User = Depends(COORD)):
    job = _job_by_id(db, job_id)
    svc.settle_dispute(db, job, outcome=body.outcome, note=body.note, actor=user)
    audit(db, user, "hire_dispute_settled", "service_job", job.id, f"{body.outcome}: {body.note}")
    db.commit()
    return staff_view(db, job)


@router.get("/admin/jobs/{job_id}/photos/{photo_id}")
def staff_photo_file(job_id: int, photo_id: int, db: Session = Depends(get_db), _: User = Depends(COORD)):
    job = _job_by_id(db, job_id)
    photo = next((p for p in job.photos if p.id == photo_id), None)
    if photo is None:
        raise HTTPException(404, "Photo not found")
    return _photo_response(photo)
