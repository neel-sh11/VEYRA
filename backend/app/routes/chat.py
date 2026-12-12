import asyncio
import json
import logging
import threading
import time
from collections.abc import AsyncIterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select

from app.auth import get_current_user, require_csrf
from app.config import get_settings
from app.database import SessionLocal
from app.models.character import Character
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.user import User
from app.schemas.chat import ChatRequest
from app.services.ai_service import (
    AIProviderError,
    ContentModerationError,
    ModerationServiceError,
    StreamUsage,
    check_moderation,
    stream_response,
    summarize_context,
)
from app.services.memory_service import (
    VISIBLE_STATUSES,
    count_messages,
    get_completed_messages,
    get_messages_after,
    get_recent_messages,
    make_title,
)
from app.services.rate_limit import limiter

router = APIRouter(prefix="/api/chat", tags=["chat"])
logger = logging.getLogger(__name__)

SAFETY_ERROR_MESSAGE = "This message violates our content safety guidelines."
GENERATION_ERROR_MESSAGE = (
    "The character could not finish generating a response. Your message was saved; retry when ready."
)

_bg_tasks: set[asyncio.Task] = set()
_summary_locks: dict[int, asyncio.Lock] = {}


async def drain_background_tasks() -> None:
    if _bg_tasks:
        await asyncio.gather(*list(_bg_tasks), return_exceptions=True)


@dataclass
class PreparedTurn:
    character: Character
    conversation_id: int
    user_message_id: int
    recent_messages: list[Message]
    summary: str | None
    selected_model: str
    replay_content: str | None = None
    reservation_id: int = 0
    supersede_after_user_id: int | None = None


@router.get("/models")
def list_models(user: User = Depends(get_current_user)) -> dict[str, object]:
    settings = get_settings()
    return {
        "default": settings.openai_model,
        "models": settings.openai_allowed_models,
    }


# Assistant rows that represent an AI generation which consumed (or is consuming) resources.
# "failed" rows never produced output and are not counted; greetings have model IS NULL.
COUNTED_STATUSES = ("pending", "completed", "partial", "superseded")

_sqlite_user_locks: dict[int, threading.Lock] = {}
_sqlite_locks_guard = threading.Lock()


@contextmanager
def _reservation_guard(db, user_id: int):
    """Serialise "idempotency check + quota check + reservation insert" per user.

    PostgreSQL (production): lock the user's row with SELECT ... FOR UPDATE for the life of the
    reservation transaction. The lock is released by the commit that makes the pending
    reservation visible to other requests.

    Other dialects (SQLite in tests only): a per-user process-local lock. This is a test-environment
    compatibility measure and is NOT a production concurrency mechanism.
    """
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(User.id).where(User.id == user_id).with_for_update())
        yield
        return
    with _sqlite_locks_guard:
        lock = _sqlite_user_locks.setdefault(user_id, threading.Lock())
    with lock:
        yield


def _count_generations(db, user_id: int) -> int:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    return int(
        db.scalar(
            select(func.count(Message.id))
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Conversation.user_id == user_id,
                Message.role == "assistant",
                Message.model.is_not(None),
                Message.status.in_(COUNTED_STATUSES),
                Message.created_at >= since,
            )
        )
        or 0
    )


def _reclaim_stale_reservations(db, user_id: int) -> None:
    """Fail reservations whose worker died before finishing (crash, restart, never streamed).

    Without this a stuck "pending" row would count against the quota and block its request_id
    indefinitely. Reclaimed rows stop counting (no output was ever persisted for them).
    """
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=get_settings().reservation_timeout_seconds)
    stale = db.scalars(
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.user_id == user_id,
            Message.role == "assistant",
            Message.status == "pending",
            Message.created_at < cutoff,
        )
    ).all()
    for m in stale:
        m.status = "failed"
        m.request_id = None
        m.content = ""
    if stale:
        db.flush()


def _prepare_turn(payload: ChatRequest, user_id: int, selected_model: str) -> PreparedTurn:
    settings = get_settings()
    with SessionLocal() as db, _reservation_guard(db, user_id):
        try:
            return _reserve_turn(db, payload, user_id, selected_model, settings)
        except HTTPException:
            db.rollback()
            raise


def _reserve_turn(db, payload: ChatRequest, user_id: int, selected_model: str, settings) -> PreparedTurn:
    character = db.scalar(
        select(Character).where(
            Character.id == payload.character_id,
            or_(Character.visibility.in_(["public", "unlisted"]), Character.owner_id == user_id),
        )
    )
    if not character:
        raise HTTPException(404, "Character not found")

    if payload.conversation_id:
        conversation = db.scalar(
            select(Conversation).where(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == user_id,
                Conversation.character_id == character.id,
            )
        )
        if not conversation:
            raise HTTPException(404, "Conversation not found")
    else:
        conversation = Conversation(
            character_id=character.id,
            user_id=user_id,
            title=make_title(payload.message),
        )
        db.add(conversation)
        db.flush()
        if character.greeting:
            db.add(Message(conversation_id=conversation.id, role="assistant", content=character.greeting))

    _reclaim_stale_reservations(db, user_id)

    if payload.retry_message_id is not None:
        user_message = db.scalar(
            select(Message).where(
                Message.id == payload.retry_message_id,
                Message.conversation_id == conversation.id,
                Message.role == "user",
                Message.status == "completed",
            )
        )
        if user_message is None:
            raise HTTPException(404, "Message not found")
    else:
        user_message = db.scalar(
            select(Message).where(
                Message.conversation_id == conversation.id,
                Message.role == "user",
                Message.request_id == payload.request_id,
            )
        )
        if user_message is None:
            user_message = Message(
                conversation_id=conversation.id,
                role="user",
                content=payload.message,
                status="completed",
                request_id=payload.request_id,
            )
            db.add(user_message)
    db.flush()

    # Idempotency: a request_id that already produced (or is producing) an answer here.
    existing = db.scalar(
        select(Message).where(
            Message.conversation_id == conversation.id,
            Message.role == "assistant",
            Message.request_id == payload.request_id,
        )
    )
    if existing is not None:
        if existing.status == "completed":
            return PreparedTurn(
                character=character,
                conversation_id=conversation.id,
                user_message_id=user_message.id,
                recent_messages=[],
                summary=conversation.summary,
                selected_model=selected_model,
                replay_content=existing.content,
            )
        if existing.status == "pending":
            raise HTTPException(409, "This message is already being processed")

    # Quota applies to every generation: new, existing, retry and regenerate.
    if settings.daily_message_limit > 0 and _count_generations(db, user_id) >= settings.daily_message_limit:
        raise HTTPException(429, "Daily message limit reached. Please try again tomorrow.")

    reservation = Message(
        conversation_id=conversation.id,
        role="assistant",
        content="",
        model=selected_model,
        status="pending",
        request_id=payload.request_id,
    )
    db.add(reservation)
    conversation.updated_at = func.now()
    conversation.last_message_at = func.now()
    db.commit()  # makes the reservation visible to other requests and releases the user lock

    recent = get_recent_messages(db, conversation.id, settings.context_messages)
    if payload.retry_message_id is not None:
        # Regenerate: answer the retried user message, not whatever came after it.
        recent = [m for m in recent if m.id <= user_message.id]
    return PreparedTurn(
        character=character,
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        recent_messages=recent,
        summary=conversation.summary,
        selected_model=selected_model,
        reservation_id=reservation.id,
        supersede_after_user_id=user_message.id if payload.retry_message_id is not None else None,
    )


def _supersede_previous_replies(db, conv: Conversation, replacement: Message, user_message_id: int) -> None:
    """Mark the replies the replacement replaces as superseded (never deleted).

    Scope: assistant replies after the retried user message and before the next user message,
    so regenerating an older turn cannot hide later turns of the conversation.
    """
    next_user_id = db.scalar(
        select(func.min(Message.id)).where(
            Message.conversation_id == conv.id,
            Message.role == "user",
            Message.id > user_message_id,
            Message.status.in_(VISIBLE_STATUSES),
        )
    )
    stmt = select(Message).where(
        Message.conversation_id == conv.id,
        Message.role == "assistant",
        Message.id > user_message_id,
        Message.id != replacement.id,
        Message.status.in_(VISIBLE_STATUSES),
    )
    if next_user_id is not None:
        stmt = stmt.where(Message.id < next_user_id)
    old = list(db.scalars(stmt).all())
    if not old:
        return
    old_ids = {m.id for m in old}
    for m in old:
        m.status = "superseded"
        m.request_id = None
    if conv.memory_cursor_id in old_ids:
        # Reposition to the last visible message before the superseded reply (or clear it).
        conv.memory_cursor_id = db.scalar(
            select(func.max(Message.id)).where(
                Message.conversation_id == conv.id,
                Message.status.in_(VISIBLE_STATUSES),
                Message.id < min(old_ids),
            )
        )


def _finalize_reservation(
    conversation_id: int,
    reservation_id: int,
    content: str,
    duration_ms: int,
    msg_status: str,
    usage: StreamUsage | None,
    supersede_after_user_id: int | None,
) -> bool:
    """Update the reservation row in place. Returns True if summarisation should be scheduled.

    completed/partial require non-empty output; anything else marks the reservation failed and
    leaves the previous reply untouched. The previous reply is superseded only after the
    replacement's output has been persisted, inside the same transaction.
    """
    settings = get_settings()
    with SessionLocal() as db:
        msg = db.get(Message, reservation_id)
        if msg is None or msg.status != "pending":
            return False
        text = content.strip()
        msg.duration_ms = duration_ms
        if msg_status not in ("completed", "partial") or not text:
            msg.status = "failed"
            msg.request_id = None
            msg.content = ""
            db.commit()
            return False
        conv = db.get(Conversation, conversation_id)
        msg.content = text
        msg.status = msg_status
        msg.prompt_tokens = usage.prompt_tokens if usage else None
        msg.completion_tokens = usage.completion_tokens if usage else None
        if msg_status == "partial":
            msg.request_id = None  # a partial answer is not a replayable result
        if conv is not None:
            if supersede_after_user_id is not None:
                _supersede_previous_replies(db, conv, msg, supersede_after_user_id)
            conv.updated_at = func.now()
            conv.last_message_at = func.now()
        db.commit()
        return msg_status == "completed" and count_messages(db, conversation_id) >= settings.summary_trigger_messages


def _load_summary_batch(conversation_id: int):
    settings = get_settings()
    with SessionLocal() as db:
        conv = db.get(Conversation, conversation_id)
        if not conv:
            return None, [], None, None
        character = db.get(Character, conv.character_id)
        completed = get_completed_messages(db, conversation_id)
        keep = max(1, settings.summary_keep_messages)
        summarizable = completed[:-keep] if len(completed) > keep else []
        if not summarizable:
            return None, [], None, None
        boundary_id = summarizable[-1].id
        batch = [m for m in get_messages_after(db, conversation_id, conv.memory_cursor_id) if m.id <= boundary_id]
        return character, batch, conv.summary, boundary_id


def _save_summary(conversation_id: int, summary: str, boundary_id: int) -> None:
    with SessionLocal() as db:
        conv = db.get(Conversation, conversation_id)
        if conv and (conv.memory_cursor_id is None or boundary_id > conv.memory_cursor_id):
            conv.summary = summary
            conv.memory_cursor_id = boundary_id
            db.commit()


async def _bg_summarize(conversation_id: int) -> None:
    lock = _summary_locks.setdefault(conversation_id, asyncio.Lock())
    if lock.locked():
        return
    async with lock:
        try:
            character, batch, existing, boundary_id = await asyncio.to_thread(_load_summary_batch, conversation_id)
            if not character or not batch or boundary_id is None:
                return
            new_summary = await summarize_context(character, batch, existing)
            if new_summary:
                await asyncio.to_thread(_save_summary, conversation_id, new_summary, boundary_id)
        except Exception:
            logger.exception("Conversation summarization failed: %s", conversation_id)


def _reject_turn(turn: PreparedTurn, flagged: bool) -> None:
    """Close the turn's pending reservation as failed (no second assistant row is created).

    The reservation stops counting toward the quota and is hidden from history and AI context;
    its request_id is cleared so the unique index cannot block a later request.
    When the user's message itself was flagged it is hidden too (and its request_id cleared):
    otherwise flagged text would stay in history and be sent to the model as context on the
    next turn without being moderated again. A conversation left with no visible user message
    gets its (content-derived) title reset.
    """
    with SessionLocal() as db:
        reservation = db.get(Message, turn.reservation_id)
        if reservation is not None and reservation.status == "pending":
            reservation.status = "failed"
            reservation.request_id = None
            reservation.content = ""
        if flagged:
            user_message = db.get(Message, turn.user_message_id)
            if user_message is not None and user_message.role == "user" and user_message.status == "completed":
                user_message.status = "failed"
                user_message.request_id = None
            conv = db.get(Conversation, turn.conversation_id)
            if conv is not None:
                remaining = db.scalar(
                    select(func.count(Message.id)).where(
                        Message.conversation_id == conv.id,
                        Message.role == "user",
                        Message.id != turn.user_message_id,
                        Message.status.in_(VISIBLE_STATUSES),
                    )
                )
                if not remaining:
                    conv.title = "New conversation"
        db.commit()


def _settle_interrupted(turn: PreparedTurn, text: str, started: float, usage: StreamUsage | None) -> None:
    _finalize_reservation(
        turn.conversation_id,
        turn.reservation_id,
        text,
        int((time.perf_counter() - started) * 1000),
        "partial" if text.strip() else "failed",
        usage,
        turn.supersede_after_user_id,
    )


@router.post("")
async def chat(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
) -> StreamingResponse:
    settings = get_settings()
    limiter.check(f"chat:{user.id}", settings.rate_limit_per_minute)
    if len(payload.message) > settings.max_message_length:
        raise HTTPException(422, "Message is too long")

    selected_model = payload.model or settings.openai_model
    if selected_model not in settings.openai_allowed_models:
        raise HTTPException(422, "Selected model is not enabled")

    turn = await asyncio.to_thread(_prepare_turn, payload, user.id, selected_model)
    headers = {
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
        "X-Conversation-Id": str(turn.conversation_id),
    }

    if turn.replay_content is not None:
        async def replay() -> AsyncIterator[str]:
            yield f"data: {json.dumps({'type': 'started', 'conversation_id': turn.conversation_id, 'user_message_id': turn.user_message_id})}\n\n"
            yield f"data: {json.dumps({'type': 'delta', 'content': turn.replay_content}, ensure_ascii=False)}\n\n"
            yield 'data: {"type":"done"}\n\n'

        return StreamingResponse(replay(), media_type="text/event-stream", headers=headers)

    started = time.perf_counter()

    async def generate() -> AsyncIterator[str]:
        full: list[str] = []
        usage = StreamUsage()
        try:
            yield f"data: {json.dumps({'type': 'started', 'conversation_id': turn.conversation_id, 'user_message_id': turn.user_message_id})}\n\n"

            # Moderation gate: runs after the reservation exists and before any generation.
            try:
                await check_moderation(payload.message)
            except ContentModerationError:
                await asyncio.to_thread(_reject_turn, turn, True)
                yield f"data: {json.dumps({'type': 'error', 'message': SAFETY_ERROR_MESSAGE})}\n\n"
                return
            except ModerationServiceError:
                # Permanent moderation failure: fail safe (no generation), never fail open, and do
                # not describe it as a policy violation.
                logger.error("Moderation unavailable for conversation %s; request not processed", turn.conversation_id)
                await asyncio.to_thread(_reject_turn, turn, False)
                yield f"data: {json.dumps({'type': 'error', 'message': GENERATION_ERROR_MESSAGE})}\n\n"
                return

            async for delta in stream_response(
                turn.character,
                turn.recent_messages,
                turn.summary,
                model=turn.selected_model,
                usage=usage,
                user_local_time=payload.user_local_time,
            ):
                full.append(delta)
                yield f"data: {json.dumps({'type': 'delta', 'content': delta}, ensure_ascii=False)}\n\n"

            answer = "".join(full).strip()
            if not answer:
                raise AIProviderError("Empty AI response")

            should_summarize = await asyncio.to_thread(
                _finalize_reservation,
                turn.conversation_id,
                turn.reservation_id,
                answer,
                int((time.perf_counter() - started) * 1000),
                "completed",
                usage,
                turn.supersede_after_user_id,
            )
            if should_summarize:
                task = asyncio.create_task(_bg_summarize(turn.conversation_id))
                _bg_tasks.add(task)
                task.add_done_callback(_bg_tasks.discard)

            yield 'data: {"type":"done"}\n\n'
        except asyncio.CancelledError:
            # Client disconnected: keep whatever was generated as a partial reply on the same
            # reservation row (the quota stays consumed); with no output the row is marked failed.
            await asyncio.to_thread(_settle_interrupted, turn, "".join(full), started, usage)
            raise
        except Exception:
            logger.exception("AI generation failed for conversation %s", turn.conversation_id)
            try:
                await asyncio.to_thread(_settle_interrupted, turn, "".join(full), started, usage)
            except Exception:
                logger.exception("Could not settle reservation %s", turn.reservation_id)
            yield f"data: {json.dumps({'type': 'error', 'message': GENERATION_ERROR_MESSAGE})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream", headers=headers)
