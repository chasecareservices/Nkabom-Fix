"""Hire a fixer: residents pay approved local tradespeople for private jobs.

Public problems (a burst public pipe, a dark streetlight) stay free and go through tickets. This lane is
for jobs at someone's own home, shop or compound.

Flow: the customer posts a job -> approved fixers with the right skill send prices -> the customer accepts
one -> the fixer starts, adds before/after photos and marks it done -> the customer confirms and rates
(or reports a problem, which a coordinator settles). Stage 1 records cash payments; mobile money that is
held until the customer confirms is Stage 2 (see docs/HIRE_A_FIXER.md).
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (FixerProfile, JobStatus, Role, ServiceJob, ServiceJobEvent, ServiceQuote, ServiceReview,
                      User, utcnow)
from . import notifications as notify
from .tickets import bad
from .triage import aware

SKILLS: dict[str, str] = {
    "plumbing": "Plumbing and water",
    "electrical": "Electrical and lighting",
    "masonry": "Masonry, drains and concrete",
    "carpentry": "Carpentry, doors and furniture",
    "roofing": "Roofing and ceilings",
    "painting": "Painting",
    "welding": "Welding and metal work",
    "appliance": "Appliance and electronics repair",
    "cleaning": "Cleaning and waste clearing",
}

J = JobStatus
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

TEMPLATES = {
    "job_posted": ("Your job {code} is posted. Fixers nearby will send prices. "
                   "Keep this link to see prices and choose one: {link}"),
    "new_quote": "{fixer} offered GH₵{amount} for your job {code} ({when}). See all prices: {link}",
    "job_offer": "New paid job {code}: {title} ({skill}) at {location}. Send your price: {link}",
    "quote_accepted": ("Your price for job {code} was accepted: GH₵{amount}. "
                       "Customer details and location: {link}"),
    "quote_not_chosen": "Job {code} went to another fixer. Thank you for your price.",
    "job_started": "{fixer} has started your job {code}.",
    "job_done": ("{fixer} says job {code} is finished. Please check it, confirm and rate: {link} "
                 "If you do nothing it is confirmed automatically in {hours} hours."),
    "job_completed_fixer": "Job {code} is confirmed complete. Rating: {rating}/5. Well done.",
    "job_cancelled_fixer": "The customer cancelled job {code}. You do not need to go.",
    "job_disputed": "Problem reported on paid job {code}: {reason}. Please review: {link}",
    "dispute_settled": "The problem on job {code} has been settled by a coordinator: {note}",
    "fixer_signup": "New fixer sign-up: {name} ({skills}). Review and approve: {link}",
    "fixer_approved": "Welcome to Nkabom Fix! Your fixer account is approved. Sign in to see paid jobs: {link}",
    "fixer_status": "Your Nkabom Fix fixer account is now {status}. {note}",
}


# --- helpers -------------------------------------------------------------------------------------------

def new_code(db: Session) -> str:
    while True:
        code = "HF-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        if not db.scalar(select(ServiceJob.id).where(ServiceJob.code == code)):
            return code


def new_manage_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(24)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def token_ok(job: ServiceJob, token: str | None) -> bool:
    return bool(token) and hmac.compare_digest(job.manage_token_hash, hash_token(token))


def customer_link(job: ServiceJob, token: str | None = None) -> str:
    # The key travels in the #fragment, which browsers never send to the server or put in logs.
    base = f"{settings.public_url}/hire/job/{job.code}"
    return f"{base}#k={token}" if token else base


def fixer_link(job: ServiceJob) -> str:
    return f"{settings.public_url}/fixer/jobs/{job.id}"


def money(value: float | None) -> str:
    return "-" if value is None else (f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}")


def add_event(db: Session, job: ServiceJob, event_type: str, actor_kind: str, actor: User | None = None,
              note: str | None = None) -> None:
    db.add(ServiceJobEvent(job_id=job.id, actor_kind=actor_kind, actor_id=actor.id if actor else None,
                           event_type=event_type, note=note))


def _send(db: Session, template: str, *, audience: str, channel: str, recipient: str | None, **ctx) -> None:
    if not recipient:
        return
    body = TEMPLATES[template].format(**ctx).strip()
    notify._queue(db, ticket=None, audience=audience, channel=channel, raw_recipient=recipient,
                  template=f"hire_{template}", body=body)


def tell_customer(db: Session, job: ServiceJob, template: str, **ctx) -> None:
    from ..security import decrypt_contact

    _send(db, template, audience="resident", channel=job.customer_contact_preference,
          recipient=decrypt_contact(job.customer_contact_encrypted), code=job.code, **ctx)


def tell_user(db: Session, user: User, template: str, audience: str = "fixer", **ctx) -> None:
    channel, recipient = notify.staff_alert_route(user)
    _send(db, template, audience=audience, channel=channel, recipient=recipient, **ctx)


def tell_coordinators(db: Session, template: str, **ctx) -> None:
    for u in notify.users_with_role(db, Role.coordinator) + notify.users_with_role(db, Role.admin):
        tell_user(db, u, template, audience="coordinator", **ctx)


# --- fixers --------------------------------------------------------------------------------------------

def profile_for(db: Session, user: User) -> FixerProfile:
    profile = db.scalar(select(FixerProfile).where(FixerProfile.user_id == user.id))
    if profile is None:  # e.g. an admin created the fixer account under Settings -> Users
        profile = FixerProfile(user_id=user.id, skills=[], zone_ids=[],
                               approval_status="approved" if user.status == "active" else "pending")
        db.add(profile)
        db.flush()
    return profile


def require_approved(db: Session, user: User) -> FixerProfile:
    profile = profile_for(db, user)
    if profile.approval_status != "approved":
        bad("Your fixer account is paused. Contact the coordinator.", 403)
    return profile


def fixer_stats(db: Session, user_id: int) -> dict:
    completed = db.scalar(select(func.count(ServiceJob.id)).where(
        ServiceJob.fixer_user_id == user_id, ServiceJob.status == J.completed)) or 0
    avg, count = db.execute(select(func.avg(ServiceReview.rating), func.count(ServiceReview.id)).where(
        ServiceReview.fixer_user_id == user_id, ServiceReview.direction == "customer_to_fixer")).one()
    earned = db.scalar(select(func.sum(ServiceJob.amount - func.coalesce(ServiceJob.platform_fee, 0))).where(
        ServiceJob.fixer_user_id == user_id, ServiceJob.status == J.completed)) or 0
    return {"jobs_completed": completed, "rating": round(float(avg), 1) if avg is not None else None,
            "ratings": count, "earned": round(float(earned), 2)}


def matches(profile: FixerProfile, job: ServiceJob) -> bool:
    if job.skill not in (profile.skills or []):
        return False
    zones = profile.zone_ids or []
    return not zones or job.zone_id is None or job.zone_id in zones


def matching_fixers(db: Session, job: ServiceJob) -> list[User]:
    rows = db.execute(select(FixerProfile, User).join(User, User.id == FixerProfile.user_id).where(
        FixerProfile.approval_status == "approved", User.status == "active", User.role == Role.fixer.value)).all()
    return [u for p, u in rows if matches(p, job)][:50]


def review_fixer(db: Session, profile: FixerProfile, decision: str, actor: User, note: str | None) -> None:
    user = profile.user
    first_approval = profile.approval_status == "pending" and decision == "approved"
    if decision not in {"approved", "paused", "rejected"}:
        bad("Decision must be approved, paused or rejected")
    profile.approval_status = decision
    profile.reviewed_by = actor.id
    profile.reviewed_at = utcnow()
    profile.review_note = note
    user.status = "disabled" if decision == "rejected" else "active"
    if first_approval:
        tell_user(db, user, "fixer_approved", link=f"{settings.public_url}/login")
    else:
        tell_user(db, user, "fixer_status", status=decision, note=note or "")


# --- jobs ----------------------------------------------------------------------------------------------

def announce_job(db: Session, job: ServiceJob, token: str) -> None:
    tell_customer(db, job, "job_posted", link=customer_link(job, token))
    location = job.location_text
    for u in matching_fixers(db, job):
        tell_user(db, u, "job_offer", code=job.code, title=job.title, skill=SKILLS.get(job.skill, job.skill),
                  location=location, link=fixer_link(job))


def submit_quote(db: Session, job: ServiceJob, fixer: User, *, amount: float, available_text: str,
                 message: str | None) -> ServiceQuote:
    profile = require_approved(db, fixer)
    if job.status != J.open:
        bad("This job is no longer taking prices")
    if not matches(profile, job):
        bad("This job needs a skill or area you have not listed on your profile")
    quote = db.scalar(select(ServiceQuote).where(ServiceQuote.job_id == job.id,
                                                 ServiceQuote.fixer_user_id == fixer.id))
    is_new = quote is None or quote.status == "withdrawn"
    if quote is None:
        quote = ServiceQuote(job_id=job.id, fixer_user_id=fixer.id, amount=amount, available_text=available_text)
        db.add(quote)
    quote.amount, quote.available_text, quote.message, quote.status = amount, available_text, message, "pending"
    db.flush()
    add_event(db, job, "quote_sent" if is_new else "quote_updated", "fixer", fixer,
              f"{fixer.name}: GH₵{money(amount)}, {available_text}")
    if is_new:
        tell_customer(db, job, "new_quote", fixer=fixer.name, amount=money(amount), when=available_text,
                      link=customer_link(job))
    return quote


def withdraw_quote(db: Session, job: ServiceJob, fixer: User) -> None:
    quote = db.scalar(select(ServiceQuote).where(ServiceQuote.job_id == job.id,
                                                 ServiceQuote.fixer_user_id == fixer.id))
    if quote is None or quote.status != "pending" or job.status != J.open:
        bad("There is no open price to withdraw")
    quote.status = "withdrawn"
    add_event(db, job, "quote_withdrawn", "fixer", fixer)


def accept_quote(db: Session, job: ServiceJob, quote_id: int) -> ServiceJob:
    if job.status != J.open:
        bad("A price has already been chosen for this job")
    quote = next((q for q in job.quotes if q.id == quote_id), None)
    if quote is None or quote.status != "pending":
        bad("That price is no longer available")
    fixer = quote.fixer
    profile = db.scalar(select(FixerProfile).where(FixerProfile.user_id == fixer.id))
    if fixer.status != "active" or profile is None or profile.approval_status != "approved":
        bad("That fixer is not taking jobs right now. Please choose another price.")
    for q in job.quotes:
        if q.id != quote.id and q.status == "pending":
            q.status = "declined"
            tell_user(db, q.fixer, "quote_not_chosen", code=job.code)
    quote.status = "accepted"
    job.accepted_quote_id = quote.id
    job.fixer_user_id = fixer.id
    job.amount = quote.amount
    job.platform_fee = round(quote.amount * settings.hire_platform_fee_percent / 100, 2)
    job.payment_method = "cash"
    job.status = J.assigned
    job.assigned_at = utcnow()
    add_event(db, job, "quote_accepted", "customer", note=f"{fixer.name} for GH₵{money(quote.amount)}")
    tell_user(db, fixer, "quote_accepted", code=job.code, amount=money(quote.amount), link=fixer_link(job))
    return job


def start_job(db: Session, job: ServiceJob, fixer: User) -> None:
    _own(job, fixer)
    if job.status != J.assigned:
        bad("Only an accepted job can be started")
    job.status = J.in_progress
    add_event(db, job, "started", "fixer", fixer)
    tell_customer(db, job, "job_started", fixer=fixer.name)


def finish_job(db: Session, job: ServiceJob, fixer: User, note: str | None) -> None:
    _own(job, fixer)
    if job.status not in (J.assigned, J.in_progress):
        bad("Only a job you are working on can be marked done")
    if not any(p.kind == "after" for p in job.photos):
        bad("Add at least one 'after' photo first, so the customer can see the finished work")
    job.status = J.done
    job.done_at = utcnow()
    add_event(db, job, "done", "fixer", fixer, note)
    tell_customer(db, job, "job_done", fixer=fixer.name, link=customer_link(job),
                  hours=settings.hire_auto_confirm_hours)


def confirm_job(db: Session, job: ServiceJob, *, rating: int, comment: str | None, paid: bool) -> None:
    if job.status != J.done:
        bad("You can confirm once the fixer marks the job as done")
    job.status = J.completed
    job.completed_at = utcnow()
    job.payment_status = "paid_cash" if paid else "cash_unconfirmed"
    db.add(ServiceReview(job_id=job.id, direction="customer_to_fixer", fixer_user_id=job.fixer_user_id,
                         rating=rating, comment=comment))
    add_event(db, job, "confirmed", "customer", note=f"Rated {rating}/5" + ("; paid in cash" if paid else ""))
    if job.fixer:
        tell_user(db, job.fixer, "job_completed_fixer", code=job.code, rating=rating)


def rate_customer(db: Session, job: ServiceJob, fixer: User, *, rating: int, comment: str | None) -> None:
    _own(job, fixer)
    if job.status != J.completed:
        bad("You can rate the customer once the job is completed")
    if any(r.direction == "fixer_to_customer" for r in job.reviews):
        bad("You have already rated this customer")
    db.add(ServiceReview(job_id=job.id, direction="fixer_to_customer", fixer_user_id=fixer.id, rating=rating,
                         comment=comment))
    add_event(db, job, "customer_rated", "fixer", fixer, f"Rated the customer {rating}/5")


def dispute_job(db: Session, job: ServiceJob, reason: str) -> None:
    if job.status not in (J.assigned, J.in_progress, J.done):
        bad("A problem can be reported while the job is under way or waiting for your confirmation")
    job.status = J.disputed
    add_event(db, job, "disputed", "customer", note=reason)
    tell_coordinators(db, "job_disputed", code=job.code, reason=reason[:200],
                      link=f"{settings.public_url}/staff/hire")
    if job.fixer:
        tell_user(db, job.fixer, "job_disputed", code=job.code, reason=reason[:200], link=fixer_link(job))


def cancel_job(db: Session, job: ServiceJob, reason: str | None) -> None:
    if job.status not in (J.open, J.assigned):
        bad("A job can only be cancelled before work starts")
    was_assigned = job.status == J.assigned
    job.status = J.cancelled
    for q in job.quotes:
        if q.status == "pending":
            q.status = "declined"
    add_event(db, job, "cancelled", "customer", note=reason)
    if was_assigned and job.fixer:
        tell_user(db, job.fixer, "job_cancelled_fixer", code=job.code)


def settle_dispute(db: Session, job: ServiceJob, *, outcome: str, note: str, actor: User) -> None:
    if job.status != J.disputed:
        bad("This job has no open problem to settle")
    if outcome == "completed":
        job.status = J.completed
        job.completed_at = utcnow()
        job.payment_status = "cash_unconfirmed" if job.payment_status == "unpaid" else job.payment_status
    elif outcome == "cancelled":
        job.status = J.cancelled
    else:
        bad("Outcome must be completed or cancelled")
    add_event(db, job, "dispute_settled", "staff", actor, f"{outcome}: {note}")
    tell_customer(db, job, "dispute_settled", note=note)
    if job.fixer:
        tell_user(db, job.fixer, "dispute_settled", code=job.code, note=note)


def auto_confirm(db: Session, now: datetime | None = None) -> int:
    """Complete jobs the customer neither confirmed nor disputed in time. Runs with the SLA check."""
    now = aware(now) if now else utcnow()
    cutoff = now - timedelta(hours=settings.hire_auto_confirm_hours)
    count = 0
    for job in db.scalars(select(ServiceJob).where(ServiceJob.status == J.done)).all():
        if job.done_at and aware(job.done_at) <= cutoff:
            job.status = J.completed
            job.completed_at = now
            job.payment_status = "cash_unconfirmed"
            add_event(db, job, "auto_confirmed", "system",
                      note=f"No reply from the customer within {settings.hire_auto_confirm_hours} hours")
            count += 1
    return count


def _own(job: ServiceJob, fixer: User) -> None:
    if job.fixer_user_id != fixer.id:
        bad("This job is not assigned to you", 403)
