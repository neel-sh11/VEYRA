from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_user, require_csrf
from app.database import get_db
from app.models.character import Character
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.user import User
from app.services.memory_service import VISIBLE_STATUSES
from app.schemas.chat import (
    ConversationResponse,
    ConversationSummary,
    MessagePageResponse,
    MessageResponse,
    MessageUpdateRequest,
)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)


def _owned_conversation(db: Session, user: User, conversation_id: int) -> Conversation:
    c = db.scalar(
        select(Conversation)
        .options(joinedload(Conversation.character))
        .where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    )
    if not c:
        raise HTTPException(404, "Conversation not found")
    return c


def _to_summary(conv: Conversation) -> ConversationSummary:
    return ConversationSummary(
        id=conv.id,
        character_id=conv.character_id,
        character_name=conv.character.name if conv.character else None,
        character_avatar_url=conv.character.avatar_url if conv.character else None,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        last_message_at=conv.last_message_at,
        is_archived=conv.is_archived,
    )


@router.get("", response_model=list[ConversationSummary])
def list_conversations(
    character_id: int | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ConversationSummary]:
    stmt = (
        select(Conversation)
        .options(joinedload(Conversation.character))
        .join(Character, Character.id == Conversation.character_id)
        .where(Conversation.user_id == user.id, Conversation.is_archived.is_(False))
    )
    if character_id is not None:
        stmt = stmt.where(Conversation.character_id == character_id)
    if q and q.strip():
        term = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            or_(Conversation.title.ilike(term, escape="\\"), Character.name.ilike(term, escape="\\"))
        )
    rows = db.scalars(stmt.order_by(Conversation.updated_at.desc()).offset(offset).limit(limit)).all()
    return [_to_summary(c) for c in rows]


@router.post("", response_model=ConversationSummary, status_code=201)
def create_conversation(
    character_id: int = Query(..., gt=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> ConversationSummary:
    character = db.scalar(
        select(Character).where(
            Character.id == character_id,
            or_(Character.visibility.in_(["public", "unlisted"]), Character.owner_id == user.id),
        )
    )
    if not character:
        raise HTTPException(404, "Character not found")
    c = Conversation(character_id=character_id, user_id=user.id, title="New conversation")
    db.add(c)
    db.flush()
    if character.greeting:
        db.add(Message(conversation_id=c.id, role="assistant", content=character.greeting))
    db.commit()
    db.refresh(c)
    c.character = character
    return _to_summary(c)


@router.get("/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: int,
    limit: int = Query(default=60, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ConversationResponse:
    c = _owned_conversation(db, user, conversation_id)
    rows = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == c.id, Message.status.in_(VISIBLE_STATUSES))
            .order_by(Message.id.desc())
            .limit(limit + 1)
        ).all()
    )
    has_more = len(rows) > limit
    page = list(reversed(rows[:limit]))
    return ConversationResponse(
        **_to_summary(c).model_dump(),
        summary=c.summary,
        has_more_messages=has_more,
        messages=[MessageResponse.model_validate(m) for m in page],
    )


@router.get("/{conversation_id}/messages", response_model=MessagePageResponse)
def get_conversation_messages(
    conversation_id: int,
    before_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MessagePageResponse:
    c = _owned_conversation(db, user, conversation_id)
    stmt = select(Message).where(Message.conversation_id == c.id, Message.status.in_(VISIBLE_STATUSES))
    if before_id is not None:
        stmt = stmt.where(Message.id < before_id)
    rows = list(db.scalars(stmt.order_by(Message.id.desc()).limit(limit + 1)).all())
    has_more = len(rows) > limit
    page = list(reversed(rows[:limit]))
    return MessagePageResponse(
        messages=[MessageResponse.model_validate(m) for m in page],
        has_more=has_more,
        next_before_id=page[0].id if (has_more and page) else None,
    )


@router.patch("/{conversation_id}", response_model=ConversationSummary)
def rename(
    conversation_id: int,
    payload: RenameRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> ConversationSummary:
    c = _owned_conversation(db, user, conversation_id)
    cleaned = " ".join(payload.title.split())
    if not cleaned:
        raise HTTPException(422, "Title cannot be empty")
    c.title = cleaned
    db.commit()
    db.refresh(c)
    return _to_summary(c)


@router.post("/{conversation_id}/archive", response_model=ConversationSummary)
def archive(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> ConversationSummary:
    c = _owned_conversation(db, user, conversation_id)
    c.is_archived = True
    db.commit()
    db.refresh(c)
    return _to_summary(c)


@router.delete("/{conversation_id}", status_code=204)
def delete_conv(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> None:
    c = _owned_conversation(db, user, conversation_id)
    db.delete(c)
    db.commit()


@router.patch("/{conversation_id}/messages/{message_id}", response_model=MessageResponse)
def edit_message(
    conversation_id: int,
    message_id: int,
    payload: MessageUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> Message:
    c = _owned_conversation(db, user, conversation_id)
    msg = db.scalar(
        select(Message).where(
            Message.id == message_id,
            Message.conversation_id == c.id,
            Message.role == "user",
            Message.status.in_(VISIBLE_STATUSES),
        )
    )
    if not msg:
        raise HTTPException(404, "Message not found")
    msg.content = payload.content
    db.commit()
    db.refresh(msg)
    return msg


@router.delete("/{conversation_id}/messages/{message_id}", status_code=204)
def delete_message(
    conversation_id: int,
    message_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> None:
    c = _owned_conversation(db, user, conversation_id)
    msg = db.scalar(
        select(Message).where(
            Message.id == message_id,
            Message.conversation_id == c.id,
            Message.status.in_(VISIBLE_STATUSES),
        )
    )
    if not msg:
        raise HTTPException(404, "Message not found")
    if c.memory_cursor_id == msg.id:
        c.memory_cursor_id = None
    db.delete(msg)
    db.commit()
