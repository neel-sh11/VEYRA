import re
from typing import Literal

import anyio.from_thread
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_optional_user, require_csrf
from app.database import get_db
from app.models.character import Character
from app.models.conversation import Conversation
from app.models.favorite import CharacterFavorite
from app.models.user import User
from app.services.ai_service import ContentModerationError, ModerationServiceError, check_moderation
from app.schemas.character import (
    CharacterCreate,
    CharacterDetailResponse,
    CharacterPublicResponse,
    CharacterUpdate,
)

router = APIRouter(prefix="/api/characters", tags=["characters"])


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:130] or "character"


def unique_slug(db: Session, name: str, current_id: int | None = None) -> str:
    base = slugify(name)
    slug = base
    i = 2
    while db.scalar(
        select(Character.id).where(
            Character.slug == slug,
            Character.id != current_id if current_id is not None else True,
        )
    ):
        slug = f"{base}-{i}"
        i += 1
    return slug


def _enrich_characters(
    db: Session,
    characters: list[Character],
    user: User | None,
    include_private_fields: bool = False,
) -> list[CharacterPublicResponse | CharacterDetailResponse]:
    if not characters:
        return []
    char_ids = [c.id for c in characters]
    counts_rows = db.execute(
        select(Conversation.character_id, func.count(Conversation.id))
        .where(Conversation.character_id.in_(char_ids))
        .group_by(Conversation.character_id)
    ).all()
    counts = {cid: int(cnt) for cid, cnt in counts_rows}

    fav_ids: set[int] = set()
    if user:
        fav_ids = set(
            db.scalars(
                select(CharacterFavorite.character_id).where(
                    CharacterFavorite.user_id == user.id,
                    CharacterFavorite.character_id.in_(char_ids),
                )
            ).all()
        )

    results: list[CharacterPublicResponse | CharacterDetailResponse] = []
    for c in characters:
        schema_cls = (
            CharacterDetailResponse
            if include_private_fields or (user and c.owner_id == user.id)
            else CharacterPublicResponse
        )
        item = schema_cls.model_validate(c)
        item.conversation_count = counts.get(c.id, 0)
        item.is_favorited = c.id in fav_ids
        results.append(item)
    return results


@router.get("", response_model=list[CharacterPublicResponse])
def list_characters(
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=80),
    sort: Literal["recent", "popular", "trending"] = Query(default="popular"),
    favorites_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    conv_count_subq = (
        select(
            Conversation.character_id.label("cid"),
            func.count(Conversation.id).label("conv_count"),
            func.max(Conversation.last_message_at).label("last_activity"),
        )
        .group_by(Conversation.character_id)
        .subquery()
    )

    if favorites_only:
        if not user:
            return []
        stmt = (
            select(Character)
            .join(CharacterFavorite, CharacterFavorite.character_id == Character.id)
            .outerjoin(conv_count_subq, conv_count_subq.c.cid == Character.id)
            .where(
                CharacterFavorite.user_id == user.id,
                or_(Character.visibility.in_(["public", "unlisted"]), Character.owner_id == user.id),
            )
        )
    else:
        stmt = (
            select(Character)
            .outerjoin(conv_count_subq, conv_count_subq.c.cid == Character.id)
            .where(Character.visibility == "public")
        )

    if q:
        term = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            or_(
                Character.name.ilike(term, escape="\\"),
                Character.short_description.ilike(term, escape="\\"),
                Character.personality.ilike(term, escape="\\"),
                Character.tags.ilike(term, escape="\\"),
            )
        )
    if category:
        stmt = stmt.where(Character.category == category)

    if sort == "popular":
        stmt = stmt.order_by(
            func.coalesce(conv_count_subq.c.conv_count, 0).desc(),
            Character.updated_at.desc(),
        )
    elif sort == "trending":
        stmt = stmt.order_by(
            conv_count_subq.c.last_activity.desc().nullslast(),
            func.coalesce(conv_count_subq.c.conv_count, 0).desc(),
            Character.updated_at.desc(),
        )
    else:
        stmt = stmt.order_by(Character.created_at.desc(), Character.id.desc())

    rows = list(db.scalars(stmt.offset(offset).limit(limit)).all())
    return _enrich_characters(db, rows, user, include_private_fields=False)


@router.get("/mine", response_model=list[CharacterDetailResponse])
def my_characters(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = list(
        db.scalars(
            select(Character)
            .where(Character.owner_id == user.id)
            .order_by(Character.updated_at.desc())
        ).all()
    )
    return _enrich_characters(db, rows, user, include_private_fields=True)


@router.get("/{character_id}", response_model=CharacterDetailResponse | CharacterPublicResponse)
def get_character(
    character_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    c = db.get(Character, character_id)
    is_owner = bool(c and user and c.owner_id == user.id)
    if not c or (c.visibility == "private" and not is_owner):
        raise HTTPException(404, "Character not found")
    return _enrich_characters(db, [c], user, include_private_fields=is_owner)[0]


MODERATED_PUBLIC_FIELDS = (
    "name",
    "short_description",
    "long_description",
    "personality",
    "background",
    "greeting",
)


def _moderate_public_character(effective: dict[str, object]) -> None:
    """Moderate the final, effective public content of a character (HTTP 400 if flagged).

    Runs the async moderation call on the application's event loop (the route is a sync handler
    executing in a worker thread). Nothing is persisted before this succeeds.
    """
    text = "\n\n".join(f"[{field}]\n{effective.get(field) or ''}" for field in MODERATED_PUBLIC_FIELDS)
    try:
        anyio.from_thread.run(check_moderation, text)
    except ContentModerationError:
        raise HTTPException(400, "This character violates our content safety guidelines.") from None
    except ModerationServiceError:
        raise HTTPException(503, "The content safety check is temporarily unavailable. Please try again shortly.") from None


@router.post("", response_model=CharacterDetailResponse, status_code=201)
def create_character(
    payload: CharacterCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
):
    data = payload.model_dump()
    data["avatar_url"] = str(data["avatar_url"]) if data["avatar_url"] else None
    if data["visibility"] == "public":
        _moderate_public_character(data)
    c = Character(owner_id=user.id, slug=unique_slug(db, data["name"]), **data)
    db.add(c)
    db.commit()
    db.refresh(c)
    return _enrich_characters(db, [c], user, include_private_fields=True)[0]


@router.patch("/{character_id}", response_model=CharacterDetailResponse)
def update_character(
    character_id: int,
    payload: CharacterUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
):
    c = db.scalar(select(Character).where(Character.id == character_id, Character.owner_id == user.id))
    if not c:
        raise HTTPException(404, "Character not found")
    data = payload.model_dump()
    data["avatar_url"] = str(data["avatar_url"]) if data["avatar_url"] else None
    # Moderate what will actually be public: existing values overlaid with the submitted ones.
    effective = {field: getattr(c, field) for field in MODERATED_PUBLIC_FIELDS}
    effective.update({k: v for k, v in payload.model_dump(exclude_unset=True).items() if k in effective})
    resulting_visibility = data.get("visibility", c.visibility)
    if resulting_visibility == "public":
        _moderate_public_character(effective)
    for key, value in data.items():
        setattr(c, key, value)
    c.slug = unique_slug(db, c.name, c.id)
    db.commit()
    db.refresh(c)
    return _enrich_characters(db, [c], user, include_private_fields=True)[0]


@router.delete("/{character_id}", status_code=204)
def delete_character(
    character_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> None:
    c = db.scalar(select(Character).where(Character.id == character_id, Character.owner_id == user.id))
    if not c:
        raise HTTPException(404, "Character not found")
    db.delete(c)
    db.commit()


@router.post("/{character_id}/favorite", status_code=status.HTTP_200_OK)
def add_favorite(
    character_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> dict[str, bool]:
    c = db.get(Character, character_id)
    if not c or (c.visibility == "private" and c.owner_id != user.id):
        raise HTTPException(404, "Character not found")
    existing = db.scalar(
        select(CharacterFavorite).where(
            CharacterFavorite.user_id == user.id,
            CharacterFavorite.character_id == character_id,
        )
    )
    if not existing:
        db.add(CharacterFavorite(user_id=user.id, character_id=character_id))
        db.commit()
    return {"is_favorited": True}


@router.delete("/{character_id}/favorite", status_code=status.HTTP_200_OK)
def remove_favorite(
    character_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> dict[str, bool]:
    db.execute(
        delete(CharacterFavorite).where(
            CharacterFavorite.user_id == user.id,
            CharacterFavorite.character_id == character_id,
        )
    )
    db.commit()
    return {"is_favorited": False}
