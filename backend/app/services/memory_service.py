from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.message import Message

# Message lifecycle: pending (reserved, generating) -> completed | partial | failed;
# a replaced reply becomes superseded. Only completed/partial messages are part of the
# conversation as users and the model see it (history, counts, summaries, context).
VISIBLE_STATUSES = ("completed", "partial")


def get_recent_messages(
    db: Session,
    conversation_id: int,
    limit: int | None = None,
) -> list[Message]:
    row_limit = limit or get_settings().context_messages
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.status.in_(VISIBLE_STATUSES))
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(row_limit)
    ).all()
    return list(reversed(rows))


def count_messages(db: Session, conversation_id: int) -> int:
    return int(
        db.scalar(
            select(func.count(Message.id)).where(
                Message.conversation_id == conversation_id,
                Message.status.in_(VISIBLE_STATUSES),
            )
        )
        or 0
    )


def get_messages_after(
    db: Session,
    conversation_id: int,
    after_id: int | None,
    limit: int | None = None,
) -> list[Message]:
    stmt = select(Message).where(
        Message.conversation_id == conversation_id,
        Message.status.in_(VISIBLE_STATUSES),
    )
    if after_id is not None:
        stmt = stmt.where(Message.id > after_id)
    stmt = stmt.order_by(Message.created_at.asc(), Message.id.asc())
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all())


def get_completed_messages(db: Session, conversation_id: int) -> list[Message]:
    return list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.status.in_(VISIBLE_STATUSES))
            .order_by(Message.created_at.asc(), Message.id.asc())
        ).all()
    )


def make_title(message: str) -> str:
    clean = " ".join(message.strip().split())
    return clean if len(clean) <= 60 else clean[:57].rstrip() + "…"
