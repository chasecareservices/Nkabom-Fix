import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import Role, User

# ---------- Passwords (PBKDF2-SHA256, stdlib) ----------
_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_b64, digest_b64 = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iterations))
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except ValueError:
        return False


# ---------- Tokens ----------
def create_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_ttl_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


_bearer = HTTPBearer(auto_error=False)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required")
    try:
        payload = jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    user = db.get(User, int(payload["sub"]))
    if user is None or user.status != "active":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not active")
    return user


def require_roles(*roles: Role):
    allowed = {r.value for r in roles} | {Role.admin.value}

    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role cannot perform this action")
        return user

    return checker


STAFF = (Role.coordinator, Role.steward, Role.responder, Role.verifier, Role.oversight)


# ---------- Reporter contact privacy ----------
def _fernet() -> Fernet:
    key = settings.contact_encryption_key
    if not key:
        # Dev fallback: derive a key from the JWT secret. Set CONTACT_ENCRYPTION_KEY in real deployments.
        key = base64.urlsafe_b64encode(hashlib.sha256(("contact:" + settings.jwt_secret).encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt_contact(value: str | None) -> str | None:
    return _fernet().encrypt(value.encode()).decode() if value else None


def decrypt_contact(value: str | None) -> str | None:
    return _fernet().decrypt(value.encode()).decode() if value else None


def normalize_phone(value: str) -> str:
    """International digits only, no '+': '+233 24 400 0000' and '0244000000' both become '233244000000'.

    This is also the WhatsApp ID format, so a resident is the same person on the web form and on WhatsApp.
    """
    digits = "".join(ch for ch in value if ch.isdigit())
    if value.strip().startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = settings.default_country_code + digits[1:]
    return digits


def normalize_contact(contact: str) -> str:
    contact = contact.strip()
    return contact.lower() if "@" in contact else normalize_phone(contact)


def reporter_reference(contact: str | None) -> str | None:
    """Keyed hash so unique confirmations can be counted without storing the raw number in clear."""
    if not contact:
        return None
    normalized = normalize_contact(contact)
    return hmac.new(settings.jwt_secret.encode(), normalized.encode(), hashlib.sha256).hexdigest()[:32]


def supporter_key(device_id: str) -> str:
    """Keyed hash of the random id a browser keeps for "affects me too", so the raw id is never stored."""
    return hmac.new(settings.jwt_secret.encode(), f"support:{device_id}".encode(), hashlib.sha256).hexdigest()[:40]


def mask_contact(contact: str | None) -> str:
    if not contact:
        return "(none)"
    if "@" in contact:
        name, _, domain = contact.partition("@")
        return f"{name[:1]}***@{domain}"
    return f"***{contact[-3:]}"
