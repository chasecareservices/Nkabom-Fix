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
                      ServiceVariation, User, utcnow)
from . import notifications as notify
from .tickets import bad
from .triage import aware

SKILLS: dict[str, str] = {
    "plumbing": "Plumbing and water",
    "electrical": "Electrical and lighting",
    "masonry": "Masonry, drains and concrete",
    "carpentry": "Carpentry, doors and furniture",
    "roofing": "Roofing, gutters and damp walls",
    "painting": "Painting",
    "welding": "Welding and metal work",
    "appliance": "Appliances and electronics",
    "cleaning": "Cleaning, rubbish removal and compound clearing",
    "septic": "Septic tanks and soakaways",
    "borehole": "Boreholes, pumps and water tanks",
    "solar": "Solar, inverters and generators",
    "cooling": "Air conditioners, fridges and freezers",
    "security": "Gates, locks, CCTV and alarms",
    "pest": "Fumigation: termites, rodents and insects",
}

# Guided intake: quick self-checks shown before posting, so the fixer knows what has been ruled out and the
# customer is not sold the wrong job. inspection=True: the cause is often hidden, so a paid check comes first.
GUIDES: dict[str, dict] = {
    "plumbing": {"checks": ["Is water reaching your tank or taps from the main line?",
                            "Can you see where the water is leaking from?"],
                 "tip": "A leak on the street or the public main is free to report. Use Report a problem."},
    "electrical": {"checks": ["Have you checked the fuse box for a switch that has tripped?",
                              "Is the problem in one room only?",
                              "Do you smell burning or see sparks?"],
                   "tip": "If you smell burning or see sparks, switch off the main switch and keep away."},
    "masonry": {"checks": ["Is the blocked drain inside your compound, not the street drain?",
                           "Is there a crack that is getting wider?"],
                "tip": "Street drains are the assembly's job and free to report. Use Report a problem."},
    "carpentry": {"checks": ["Is it a door or window that will not lock?"]},
    "roofing": {"checks": ["Have the gutters and downpipes been cleared of leaves recently?",
                           "Does it leak only in heavy rain?",
                           "Is it a flat concrete roof?"],
                "tip": "Blocked gutters are often mistaken for a failed roof. Ask the fixer to check them first.",
                "inspection": True},
    "painting": {"checks": ["Are the walls damp or flaking?"],
                 "tip": "Paint will not last on a damp wall. Fix the leak first."},
    "welding": {"checks": ["Is it a gate or burglar-proof bars?"]},
    "appliance": {"checks": ["Does it switch on at all?", "Is it still under the shop's guarantee?"]},
    "cleaning": {"checks": ["Is the rubbish inside your compound?"],
                 "tip": "A full public bin or skip is free to report. Use Report a problem."},
    "septic": {"checks": ["Has the tank been emptied in the last 12 months?",
                          "Does it overflow mainly when it rains?",
                          "Does it fill up again soon after being emptied?"],
               "tip": "If the tank fills again soon after emptying, the soakaway may be the real problem. "
                      "Ask for it to be checked, not just emptied.",
               "inspection": True},
    "borehole": {"checks": ["Have you checked the pump's switch and fuse?",
                            "Does the pump make a sound when it is switched on?",
                            "Is the water tank cracked or leaking?"],
                 "tip": "A pump, switch or pipe fault costs far less than drilling again. Ask for a check first.",
                 "inspection": True},
    "solar": {"checks": ["Does the inverter show an error code or warning light?",
                         "Are the battery terminals rusty, or is the battery area very hot?",
                         "Is it the generator that will not start?"],
              "tip": "Write down any error code on the screen and add a photo of it.",
              "inspection": True},
    "cooling": {"checks": ["Has the AC filter been cleaned in the last 3 months?",
                           "Does it blow air that is not cold?",
                           "Does the outdoor unit come on?"],
                "tip": "In Harmattan, dusty filters are a common cause. A clean costs less than a repair."},
    "security": {"checks": ["Is anyone locked out right now?", "Is it an automatic gate motor?"],
                 "tip": "For locks, gates and cameras, choose a fixer with the ID-checked badge."},
    "pest": {"checks": ["Can you see termite mud tunnels or damaged wood?",
                        "Will children, pets or food be near the area treated?"],
             "tip": "Ask the fixer which chemical they use and how long to keep everyone out."},
}
ANSWERS = {"yes", "no", "not_sure"}

J = JobStatus
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

TEMPLATES = {
    "job_posted": ("Your job {code} is posted. Fixers nearby will send prices. "
                   "Keep this link to see prices and choose one: {link}"),
    "new_quote": "{fixer} offered GH₵{amount} for your job {code} ({when}). See all prices: {link}",
    "variation_requested": ("{fixer} asks for GH₵{amount} more on job {code}: {reason}. "
                            "Nothing extra is done until you approve. Approve or decline: {link}"),
    "variation_decided": "The customer {decision} your extra cost of GH₵{amount} on job {code}.",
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


# Fixer messages that are also emailed when the fixer gave an email address and email is set up.
EMAIL_COPY = {"fixer_approved", "fixer_status", "job_offer", "quote_accepted", "job_cancelled_fixer", "dispute_settled"}


def tell_user(db: Session, user: User, template: str, audience: str = "fixer", **ctx) -> None:
    channel, recipient = notify.staff_alert_route(user)
    _send(db, template, audience=audience, channel=channel, recipient=recipient, **ctx)
    if audience == "fixer" and template in EMAIL_COPY and settings.email_enabled and channel != "email":
        profile = db.scalar(select(FixerProfile).where(FixerProfile.user_id == user.id))
        if profile and profile.email:
            _send(db, template, audience=audience, channel="email", recipient=profile.email, **ctx)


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


def submit_quote(db: Session, job: ServiceJob, fixer: User, *, labour: float, materials: float = 0,
                 warranty_days: int = 0, duration_text: str | None = None, available_text: str,
                 message: str | None) -> ServiceQuote:
    if job.job_type == "inspection" and materials:
        bad("For an inspection, send only the inspection fee. Price the repair after you have seen it.")
    amount = round(labour + (materials or 0), 2)
    if job.job_type == "inspection":
        warranty_days = 0  # a guarantee belongs to repair work, not to a check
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
    quote.labour_amount, quote.materials_amount = labour, materials or 0
    quote.warranty_days, quote.duration_text = warranty_days, duration_text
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
    if any(v.status == "pending" for v in job.variations):
        bad("Wait for the customer to answer your extra-cost request first")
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


def request_variation(db: Session, job: ServiceJob, fixer: User, *, amount: float, reason: str) -> ServiceVariation:
    """Extra work found on site. It is added to the price only if the customer approves."""
    _own(job, fixer)
    if job.status not in (J.assigned, J.in_progress):
        bad("Extra costs can be asked for while the job is under way")
    if any(v.status == "pending" for v in job.variations):
        bad("You already have an extra-cost request waiting for the customer")
    variation = ServiceVariation(job_id=job.id, fixer_user_id=fixer.id, amount=amount, reason=reason)
    db.add(variation)
    db.flush()
    add_event(db, job, "variation_requested", "fixer", fixer, f"GH₵{money(amount)}: {reason}")
    tell_customer(db, job, "variation_requested", fixer=fixer.name, amount=money(amount), reason=reason[:160],
                  link=customer_link(job))
    return variation


def decide_variation(db: Session, job: ServiceJob, variation_id: int, approve: bool) -> None:
    variation = next((v for v in job.variations if v.id == variation_id), None)
    if variation is None or variation.status != "pending":
        bad("That extra-cost request is no longer waiting for an answer")
    if job.status not in (J.assigned, J.in_progress, J.disputed):
        bad("This job is closed")
    variation.status = "approved" if approve else "declined"
    variation.decided_at = utcnow()
    if approve:
        job.amount = round((job.amount or 0) + variation.amount, 2)
        job.platform_fee = round(job.amount * settings.hire_platform_fee_percent / 100, 2)
    add_event(db, job, f"variation_{variation.status}", "customer", note=f"GH₵{money(variation.amount)}")
    if job.fixer:
        tell_user(db, job.fixer, "variation_decided", decision=variation.status, amount=money(variation.amount),
                  code=job.code)


def set_badges(db: Session, profile: FixerProfile, *, id_verified: bool, references_checked: bool,
               actor: User) -> None:
    if (id_verified or references_checked) and profile.approval_status != "approved":
        bad("Approve the fixer before adding badges")
    profile.id_verified, profile.references_checked = id_verified, references_checked
    profile.reviewed_by, profile.reviewed_at = actor.id, utcnow()


def _own(job: ServiceJob, fixer: User) -> None:
    if job.fixer_user_id != fixer.id:
        bad("This job is not assigned to you", 403)
