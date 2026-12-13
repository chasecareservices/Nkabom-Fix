from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Category, Organization, User, Zone
from ..ratelimit import public_rate_limit
from ..schemas import CategoryOut, LoginIn, OrganizationOut, StaffMemberOut, TokenOut, UserOut, ZoneOut
from ..security import STAFF, create_token, current_user, normalize_phone, require_roles, verify_password

router = APIRouter()


@router.post("/auth/login", response_model=TokenOut, dependencies=[Depends(public_rate_limit)], tags=["auth"])
def login(body: LoginIn, db: Session = Depends(get_db)):
    username = body.username.strip().lower()
    if "@" not in username and sum(ch.isdigit() for ch in username) >= 9:
        username = normalize_phone(username)  # "024 111 2222" signs in as 233241112222
    user = db.scalar(select(User).where(User.phone_or_email == username))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect username or password")
    if user.status == "pending":  # fixer sign-ups wait for a coordinator
        raise HTTPException(403, "Your account is waiting for approval. We will message you when it is ready.")
    if user.status != "active":
        raise HTTPException(401, "Incorrect username or password")
    return TokenOut(token=create_token(user), user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut, tags=["auth"])
def me(user: User = Depends(current_user)):
    return user


# Public configuration needed by intake forms.
@router.get("/config/categories", response_model=list[CategoryOut], tags=["config"])
def categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).where(Category.active.is_(True)).order_by(Category.id)).all()


@router.get("/config/zones", response_model=list[ZoneOut], tags=["config"])
def zones(db: Session = Depends(get_db)):
    return db.scalars(select(Zone).where(Zone.active.is_(True)).order_by(Zone.id)).all()


@router.get("/config/organizations", response_model=list[OrganizationOut], tags=["config"])
def organizations(db: Session = Depends(get_db), _: User = Depends(require_roles(*STAFF))):
    from ..services.partners import is_ready

    orgs = db.scalars(select(Organization).where(Organization.active.is_(True)).order_by(Organization.name)).all()
    return [OrganizationOut(id=o.id, name=o.name, type=o.type, active=o.active, ready=is_ready(o)) for o in orgs]


@router.get("/config/staff", response_model=list[StaffMemberOut], tags=["config"])
def staff(organization_id: int | None = None, db: Session = Depends(get_db),
          _: User = Depends(require_roles(*STAFF))):
    q = select(User).where(User.status == "active")
    if organization_id:
        q = q.where(User.organization_id == organization_id)
    return db.scalars(q.order_by(User.name)).all()
