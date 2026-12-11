import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2 import Type as Argon2Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Cookie, Depends, Header, HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.session import SessionRecord
from app.models.user import User

COOKIE_NAME = "persona_session"
CSRF_COOKIE = "persona_csrf"
LEGACY_PBKDF2_ITERATIONS = 600_000

# Argon2id parameters (RFC 9106 "low memory" profile, within OWASP guidance):
#   memory_cost=65536 KiB (64 MiB), time_cost=3 passes, parallelism=4 lanes,
#   16-byte random salt, 32-byte tag. Each hash uses 64 MiB of RAM while computing, which is
#   acceptable because login/register are rate limited. Raise time_cost/memory_cost over time:
#   check_needs_rehash() then upgrades stored hashes transparently at the next login.
_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Argon2Type.ID,
)


def hash_password(password: str) -> str:
    """Hash a new password with Argon2id."""
    return _hasher.hash(password)


def hash_password_legacy_pbkdf2(password: str) -> str:
    """Old format. Kept only so tests can create legacy hashes; never used for new passwords."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, LEGACY_PBKDF2_ITERATIONS)
    return (
        f"pbkdf2_sha256${LEGACY_PBKDF2_ITERATIONS}$"
        f"{base64.urlsafe_b64encode(salt).decode()}$"
        f"{base64.urlsafe_b64encode(digest).decode()}"
    )


_DUMMY_HASH = hash_password("constant-time-login-dummy-sentinel")


def _verify_legacy_pbkdf2(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_b64, digest_b64 = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            base64.urlsafe_b64decode(salt_b64),
            int(iterations),
        )
        return hmac.compare_digest(actual, base64.urlsafe_b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("$argon2"):
        try:
            return _hasher.verify(stored, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
    return _verify_legacy_pbkdf2(password, stored)


def password_needs_rehash(stored: str) -> bool:
    """True for legacy PBKDF2 hashes and for Argon2 hashes with outdated parameters."""
    if not stored.startswith("$argon2"):
        return True
    try:
        return _hasher.check_needs_rehash(stored)
    except InvalidHashError:
        return True


def verify_dummy_password(password: str) -> None:
    verify_password(password, _DUMMY_HASH)


def _hash_token(token: str) -> str:
    return hmac.new(get_settings().auth_secret.encode(), token.encode(), hashlib.sha256).hexdigest()


def create_session(db: Session, user_id: int) -> str:
    token = secrets.token_urlsafe(48)
    expires = datetime.now(timezone.utc) + timedelta(days=get_settings().session_days)
    db.add(SessionRecord(user_id=user_id, token_hash=_hash_token(token), expires_at=expires))
    db.commit()
    return token


def _find_user(token: str, db: Session) -> User | None:
    record = db.scalar(
        select(SessionRecord).where(
            SessionRecord.token_hash == _hash_token(token),
            SessionRecord.revoked_at.is_(None),
        )
    )
    if not record:
        return None
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        db.delete(record)
        db.commit()
        return None
    user = db.get(User, record.user_id)
    if not user or not user.is_active:
        return None
    return user


def set_session_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        secure=s.cookie_secure,
        samesite=s.cookie_samesite,
        max_age=s.session_days * 86400,
        path="/",
    )


def get_current_user(
    session_cookie: str | None = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User:
    user = _find_user(session_cookie, db) if session_cookie else None
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return user


def get_optional_user(
    session_cookie: str | None = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User | None:
    return _find_user(session_cookie, db) if session_cookie else None


def logout_session(response: Response, session_cookie: str | None, db: Session) -> None:
    if session_cookie:
        db.execute(
            update(SessionRecord)
            .where(SessionRecord.token_hash == _hash_token(session_cookie))
            .values(revoked_at=datetime.now(timezone.utc))
        )
        db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")


def revoke_all_sessions(db: Session, user_id: int) -> None:
    db.execute(
        update(SessionRecord)
        .where(SessionRecord.user_id == user_id, SessionRecord.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    db.commit()


def issue_csrf_token(response: Response, existing: str | None = None) -> str:
    s = get_settings()
    # Reuse a well-formed existing token so several tabs don't invalidate each other.
    token = existing if existing and 20 <= len(existing) <= 128 else secrets.token_urlsafe(32)
    response.set_cookie(
        CSRF_COOKIE,
        token,
        httponly=False,
        secure=s.cookie_secure,
        samesite=s.cookie_samesite,
        max_age=s.session_days * 86400,
        path="/",
    )
    return token


def require_csrf(
    token_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE),
    token_header: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> None:
    if not token_cookie or not token_header or not hmac.compare_digest(token_cookie, token_header):
        raise HTTPException(status_code=403, detail="CSRF validation failed")
