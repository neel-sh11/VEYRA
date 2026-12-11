import hmac
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.auth import (
    COOKIE_NAME,
    CSRF_COOKIE,
    create_session,
    get_current_user,
    hash_password,
    password_needs_rehash,
    issue_csrf_token,
    logout_session,
    require_csrf,
    revoke_all_sessions,
    set_session_cookie,
    verify_dummy_password,
    verify_password,
)
from app.database import get_db
from app.models.character import Character
from app.models.conversation import Conversation
from app.models.favorite import CharacterFavorite
from app.models.message import Message
from app.models.user import User
from app.services.memory_service import VISIBLE_STATUSES
from app.config import get_settings
from app.schemas.auth import (
    AuthConfigResponse,
    DeleteAccountRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    UserResponse,
)
from app.services.rate_limit import limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/csrf")
def csrf(
    response: Response,
    existing: str | None = Cookie(default=None, alias=CSRF_COOKIE),
) -> dict[str, str]:
    return {"token": issue_csrf_token(response, existing)}


@router.get("/config", response_model=AuthConfigResponse)
def auth_config() -> AuthConfigResponse:
    """Public, read-only registration settings. Never returns the invite code itself."""
    return AuthConfigResponse(invite_required=bool(get_settings().beta_invite_code))


def _require_valid_invite(supplied: str | None) -> None:
    """Closed-beta gate. Runs after the registration rate limits, so codes cannot be guessed freely.

    With no BETA_INVITE_CODE configured registration stays open and any supplied code is ignored.
    The configured code is never logged or echoed.
    """
    expected = get_settings().beta_invite_code
    if not expected:
        return
    if not supplied or not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(403, "A valid invite code is required during beta")


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _csrf: None = Depends(require_csrf),
) -> User:
    email = payload.email.lower()
    limiter.check(f"register:ip:{_client_ip(request)}", 10, 3600)
    limiter.check(f"register:email:{email}", 5, 3600)
    _require_valid_invite(payload.invite_code)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Unable to create account with those details")
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        terms_accepted_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    token = create_session(db, user.id)
    db.refresh(user)
    set_session_cookie(response, token)
    return user


def _upgrade_password_hash(db: Session, user: User, password: str) -> None:
    """Transparently move legacy/outdated hashes to current Argon2id parameters.

    Runs only after a successful password check. The UPDATE is compare-and-set on the old
    hash, so a concurrent login or credential change is never overwritten. A failure here must
    never block the login itself.
    """
    old_hash = user.password_hash
    if not password_needs_rehash(old_hash):
        return
    try:
        result = db.execute(
            update(User)
            .where(User.id == user.id, User.password_hash == old_hash)
            .values(password_hash=hash_password(password))
        )
        db.commit()
        if result.rowcount:
            db.refresh(user)
    except Exception:
        db.rollback()
        logger.warning("Password hash upgrade skipped for user id=%s", user.id)


@router.post("/login", response_model=UserResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _csrf: None = Depends(require_csrf),
) -> User:
    email = payload.email.lower()
    limiter.check(f"login:ip:{_client_ip(request)}", 30, 900)
    limiter.check(f"login:email:{email}", 10, 900)
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        verify_dummy_password(payload.password)
        raise HTTPException(401, "Invalid email or password")
    if not verify_password(payload.password, user.password_hash) or not user.is_active:
        raise HTTPException(401, "Invalid email or password")
    _upgrade_password_hash(db, user, payload.password)
    token = create_session(db, user.id)
    set_session_cookie(response, token)
    return user


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    session_cookie: str | None = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db),
    _csrf: None = Depends(require_csrf),
) -> None:
    logout_session(response, session_cookie, db)


@router.post("/logout-all", status_code=204)
def logout_all(
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(require_csrf),
) -> None:
    revoke_all_sessions(db, user.id)
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("/me", response_model=UserResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(require_csrf),
) -> User:
    user.display_name = payload.display_name
    db.commit()
    db.refresh(user)
    return user


@router.post("/me/delete", status_code=204)
def delete_account(
    payload: DeleteAccountRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _csrf: None = Depends(require_csrf),
) -> None:
    """Permanently delete the account after re-confirming the password.

    Conversations, messages, favorites and sessions are removed by cascade. Private
    characters are deleted; public/unlisted characters are kept but anonymised
    (owner_id becomes NULL) so other people's conversations with them survive.
    """
    limiter.check(f"delete-account:{user.id}", 5, 3600)
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Password is incorrect")
    db.execute(delete(Character).where(Character.owner_id == user.id, Character.visibility == "private"))
    db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me/export")
def export_account(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Machine-readable copy of everything the platform stores about the user."""
    limiter.check(f"export:{user.id}", 5, 3600)
    characters = db.scalars(select(Character).where(Character.owner_id == user.id)).all()
    favorites = db.scalars(select(CharacterFavorite).where(CharacterFavorite.user_id == user.id)).all()
    conversations = db.scalars(select(Conversation).where(Conversation.user_id == user.id)).all()
    conv_ids = [c.id for c in conversations]
    messages = (
        db.scalars(
            select(Message)
            .where(Message.conversation_id.in_(conv_ids), Message.status.in_(VISIBLE_STATUSES))
            .order_by(Message.id)
        ).all()
        if conv_ids
        else []
    )
    by_conv: dict[int, list[Message]] = {}
    for m in messages:
        by_conv.setdefault(m.conversation_id, []).append(m)
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "account": {
            "email": user.email,
            "display_name": user.display_name,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "terms_accepted_at": user.terms_accepted_at.isoformat() if user.terms_accepted_at else None,
        },
        "characters": [
            {
                "id": c.id,
                "name": c.name,
                "visibility": c.visibility,
                "short_description": c.short_description,
                "long_description": c.long_description,
                "personality": c.personality,
                "background": c.background,
                "speaking_style": c.speaking_style,
                "greeting": c.greeting,
                "example_dialogue": c.example_dialogue,
                "system_instructions": c.system_instructions,
                "category": c.category,
                "tags": c.tags,
            }
            for c in characters
        ],
        "favorite_character_ids": [f.character_id for f in favorites],
        "conversations": [
            {
                "id": c.id,
                "character_id": c.character_id,
                "title": c.title,
                "summary": c.summary,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "messages": [
                    {
                        "role": m.role,
                        "content": m.content,
                        "model": m.model,
                        "created_at": m.created_at.isoformat() if m.created_at else None,
                    }
                    for m in by_conv.get(c.id, [])
                ],
            }
            for c in conversations
        ],
    }
