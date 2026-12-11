"""Quota enforcement, reservation lifecycle, regeneration and message visibility."""
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.routes.chat as chat_route
from app.db_base import Base
from app.main import app
from app.models import Character, Conversation, Message, User
from app.schemas.chat import ChatRequest
from app.services.memory_service import count_messages, get_completed_messages, get_recent_messages
from test_support import TestingSession, configure_app

CHAR = {
    "name": "Aria",
    "short_description": "A helpful test character",
    "personality": "Warm and concise",
    "background": "Test background",
    "speaking_style": "Natural",
    "greeting": "Hello!",
    "visibility": "public",
}


def csrf(client: TestClient) -> str:
    return client.get("/api/auth/csrf").json()["token"]


def start(client: TestClient, email: str = "quota@example.com"):
    token = csrf(client)
    r = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Strong-pass-123!", "display_name": "Quota", "accept_terms": True},
        headers={"X-CSRF-Token": token},
    )
    assert r.status_code == 201
    cid = client.post("/api/characters", json=CHAR, headers={"X-CSRF-Token": token}).json()["id"]
    return token, cid, r.json()["id"]


def send(client, token, cid, request_id, message="hello there", conversation_id=None, retry=None):
    body = {"character_id": cid, "message": message, "request_id": request_id}
    if conversation_id:
        body["conversation_id"] = conversation_id
    if retry:
        body["retry_message_id"] = retry
    return client.post("/api/chat", json=body, headers={"X-CSRF-Token": token})


@pytest.fixture
def behavior(monkeypatch):
    """Scriptable fake AI provider: behavior['chunks'] are yielded, then behavior['raise'] raised."""
    state = {"chunks": ["Hi ", "there."], "raise": None}

    async def fake_stream(character, messages, summary=None, model=None, usage=None):
        for c in state["chunks"]:
            yield c
        if state["raise"]:
            raise state["raise"]

    monkeypatch.setattr(chat_route, "stream_response", fake_stream)
    return state


def rows(conversation_id: int, role: str | None = None):
    with TestingSession() as db:
        stmt = select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id)
        if role:
            stmt = stmt.where(Message.role == role)
        return list(db.scalars(stmt).all())


def only_conversation_id() -> int:
    with TestingSession() as db:
        return db.scalar(select(Conversation.id).order_by(Conversation.id.desc()))


# ---------------------------------------------------------------- counting rules

def _seed_user_conv() -> tuple[int, int]:
    with TestingSession() as db:
        u = User(email="count@example.com", password_hash="x", display_name="Count")
        db.add(u)
        db.flush()
        ch = Character(
            owner_id=u.id, name="C", short_description="s", personality="p", background="b",
            speaking_style="s", greeting="g", visibility="private",
        )
        db.add(ch)
        db.flush()
        conv = Conversation(character_id=ch.id, user_id=u.id, title="t")
        db.add(conv)
        db.commit()
        return u.id, conv.id


def _add(conv_id, role="assistant", status="completed", model="m", age_hours=0, content="x"):
    with TestingSession() as db:
        db.add(Message(
            conversation_id=conv_id, role=role, status=status, model=model, content=content,
            created_at=datetime.now(timezone.utc) - timedelta(hours=age_hours),
        ))
        db.commit()


def _count(user_id):
    with TestingSession() as db:
        return chat_route._count_generations(db, user_id)


def test_counts_assistant_generations_only() -> None:
    configure_app()
    uid, cid = _seed_user_conv()
    _add(cid, "user", model=None)                      # user messages are not generations
    _add(cid, "assistant", model=None)                 # greeting
    assert _count(uid) == 0
    _add(cid, "assistant", "completed")
    assert _count(uid) == 1


def test_pending_partial_superseded_counted_failed_not() -> None:
    configure_app()
    uid, cid = _seed_user_conv()
    _add(cid, status="pending")
    _add(cid, status="partial")
    _add(cid, status="superseded")
    assert _count(uid) == 3
    _add(cid, status="failed")
    assert _count(uid) == 3


def test_generations_older_than_24h_not_counted() -> None:
    configure_app()
    uid, cid = _seed_user_conv()
    _add(cid, status="completed", age_hours=25)
    _add(cid, status="completed", age_hours=1)
    assert _count(uid) == 1


# ---------------------------------------------------------------- quota over HTTP

def test_retry_and_regenerate_count_against_quota(monkeypatch, behavior) -> None:
    configure_app()
    monkeypatch.setattr(chat_route.get_settings(), "daily_message_limit", 2)
    with TestClient(app) as client:
        token, cid, _ = start(client)
        assert send(client, token, cid, "req-first-0001").status_code == 200
        conv = only_conversation_id()
        user_msg = rows(conv, "user")[0]
        assert send(client, token, cid, "req-regen-0001", conversation_id=conv, retry=user_msg.id).status_code == 200
        blocked = send(client, token, cid, "req-regen-0002", conversation_id=conv, retry=user_msg.id)
        assert blocked.status_code == 429
        # the rejected request must not have left a reservation behind
        assert [m.status for m in rows(conv, "assistant") if m.model] == ["superseded", "completed"]


def test_idempotent_replay_does_not_consume_quota(monkeypatch, behavior) -> None:
    configure_app()
    monkeypatch.setattr(chat_route.get_settings(), "daily_message_limit", 1)
    with TestClient(app) as client:
        token, cid, uid = start(client)
        first = send(client, token, cid, "req-idem-0001")
        assert first.status_code == 200
        conv = only_conversation_id()
        replay = send(client, token, cid, "req-idem-0001", conversation_id=conv)
        assert replay.status_code == 200 and "Hi there." in replay.text
        assert len([m for m in rows(conv, "assistant") if m.model]) == 1
        assert _count(uid) == 1


def test_stale_pending_reservation_is_reclaimed(monkeypatch, behavior) -> None:
    configure_app()
    monkeypatch.setattr(chat_route.get_settings(), "daily_message_limit", 1)
    with TestClient(app) as client:
        token, cid, uid = start(client)
        assert send(client, token, cid, "req-stale-0001").status_code == 200
        conv = only_conversation_id()
        with TestingSession() as db:
            reply = db.scalar(select(Message).where(Message.conversation_id == conv, Message.model.is_not(None)))
            reply.status = "pending"
            reply.created_at = datetime.now(timezone.utc) - timedelta(hours=1)
            db.commit()
        # abandoned reservation is failed, request_id freed, and the new request proceeds
        assert send(client, token, cid, "req-stale-0001", conversation_id=conv).status_code == 200
        statuses = [m.status for m in rows(conv, "assistant") if m.model]
        assert statuses == ["failed", "completed"]


# ---------------------------------------------------------------- concurrency (SQLite test fallback)

def _file_db(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'concurrency.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(chat_route, "SessionLocal", Session)
    with Session() as db:
        u = User(email="race@example.com", password_hash="x", display_name="Race")
        db.add(u)
        db.flush()
        ch = Character(
            owner_id=u.id, name="C", short_description="s", personality="p", background="b",
            speaking_style="s", greeting="g", visibility="public",
        )
        db.add(ch)
        db.flush()
        conv = Conversation(character_id=ch.id, user_id=u.id, title="t")
        db.add(conv)
        db.commit()
        return Session, u.id, ch.id, conv.id


def _race(Session, user_id, char_id, conv_id, request_ids):
    barrier = threading.Barrier(len(request_ids))
    results: list[str] = []
    lock = threading.Lock()

    def worker(rid: str) -> None:
        payload = ChatRequest(character_id=char_id, conversation_id=conv_id, message="hi", request_id=rid)
        barrier.wait()
        try:
            chat_route._prepare_turn(payload, user_id, "gpt-4o-mini")
            outcome = "accepted"
        except HTTPException as exc:
            outcome = str(exc.status_code)
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(r,)) for r in request_ids]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return results


def test_concurrent_requests_never_exceed_quota(tmp_path, monkeypatch) -> None:
    Session, uid, char_id, conv_id = _file_db(tmp_path, monkeypatch)
    monkeypatch.setattr(chat_route.get_settings(), "daily_message_limit", 3)
    results = _race(Session, uid, char_id, conv_id, [f"req-race-{i:04d}" for i in range(10)])
    assert results.count("accepted") == 3
    assert results.count("429") == 7
    with Session() as db:
        assert chat_route._count_generations(db, uid) == 3


def test_duplicate_concurrent_request_id_is_reserved_once(tmp_path, monkeypatch) -> None:
    Session, uid, char_id, conv_id = _file_db(tmp_path, monkeypatch)
    monkeypatch.setattr(chat_route.get_settings(), "daily_message_limit", 50)
    results = _race(Session, uid, char_id, conv_id, ["req-dupe-0001"] * 6)
    assert results.count("accepted") == 1
    assert results.count("409") == 5
    with Session() as db:
        pending = db.scalars(select(Message).where(Message.status == "pending")).all()
        assert len(pending) == 1


# ---------------------------------------------------------------- lifecycle & disconnect

def test_interrupted_stream_keeps_partial_on_original_reservation(behavior) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, _ = start(client)
        behavior["chunks"] = ["Half an answer"]
        behavior["raise"] = RuntimeError("provider dropped")
        res = send(client, token, cid, "req-part-0001")
        assert res.status_code == 200 and '"type": "error"' in res.text
        conv = only_conversation_id()
        gens = [m for m in rows(conv, "assistant") if m.model]
        assert len(gens) == 1                       # same row, no second assistant row
        assert gens[0].status == "partial" and gens[0].content == "Half an answer"
        assert gens[0].request_id is None


def test_settle_interrupted_marks_partial_then_counts(tmp_path, monkeypatch) -> None:
    Session, uid, char_id, conv_id = _file_db(tmp_path, monkeypatch)
    payload = ChatRequest(character_id=char_id, conversation_id=conv_id, message="hi", request_id="req-disc-0001")
    turn = chat_route._prepare_turn(payload, uid, "gpt-4o-mini")
    chat_route._settle_interrupted(turn, "some text", time.perf_counter(), None)
    with Session() as db:
        msg = db.get(Message, turn.reservation_id)
        assert msg.status == "partial" and msg.content == "some text"
        assert chat_route._count_generations(db, uid) == 1


def test_failed_generation_marks_reservation_failed_and_allows_retry(behavior) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, uid = start(client)
        behavior["chunks"] = []
        behavior["raise"] = RuntimeError("boom")
        assert send(client, token, cid, "req-fail-0001").status_code == 200
        conv = only_conversation_id()
        failed = [m for m in rows(conv, "assistant") if m.model][0]
        assert failed.status == "failed" and failed.request_id is None and failed.content == ""
        assert _count(uid) == 0                      # no output, no quota used
        behavior["raise"] = None
        behavior["chunks"] = ["Recovered."]
        user_msg = rows(conv, "user")[0]
        ok = send(client, token, cid, "req-fail-0001", conversation_id=conv, retry=user_msg.id)
        assert ok.status_code == 200 and "Recovered." in ok.text


# ---------------------------------------------------------------- visibility

def test_pending_failed_superseded_hidden_partial_visible(behavior) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, _ = start(client)
        assert send(client, token, cid, "req-vis-00001").status_code == 200
        conv = only_conversation_id()
        for status in ("pending", "failed", "superseded", "partial"):
            _add(conv, "assistant", status, model="m", content=f"{status}-content")
        detail = client.get(f"/api/conversations/{conv}").json()
        page = client.get(f"/api/conversations/{conv}/messages").json()
        for payload in (detail["messages"], page["messages"]):
            texts = [m["content"] for m in payload]
            assert "partial-content" in texts
            for hidden in ("pending-content", "failed-content", "superseded-content"):
                assert hidden not in texts
        with TestingSession() as db:
            ctx = [m.content for m in get_recent_messages(db, conv, 50)]
            assert "partial-content" in ctx and "pending-content" not in ctx
            assert "failed-content" not in ctx and "superseded-content" not in ctx
            assert count_messages(db, conv) == len(get_completed_messages(db, conv))


# ---------------------------------------------------------------- regeneration

def _regenerate(client, token, cid, conv, user_msg_id, request_id):
    return send(client, token, cid, request_id, conversation_id=conv, retry=user_msg_id)


def _first_turn(client, token, cid, behavior):
    behavior["chunks"] = ["First answer."]
    assert send(client, token, cid, "req-turn-0001").status_code == 200
    conv = only_conversation_id()
    return conv, rows(conv, "user")[0]


def test_successful_regeneration_supersedes_and_keeps_history(behavior) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, _ = start(client)
        conv, user_msg = _first_turn(client, token, cid, behavior)
        behavior["chunks"] = ["Second answer."]
        assert _regenerate(client, token, cid, conv, user_msg.id, "req-turn-0002").status_code == 200

        gens = [m for m in rows(conv, "assistant") if m.model]
        assert [m.status for m in gens] == ["superseded", "completed"]
        assert gens[0].content == "First answer."          # history is stored, not deleted
        assert gens[0].request_id is None

        for payload in (
            client.get(f"/api/conversations/{conv}").json()["messages"],
            client.get(f"/api/conversations/{conv}/messages").json()["messages"],
        ):
            assistant = [m["content"] for m in payload if m["role"] == "assistant"]
            assert "Second answer." in assistant and "First answer." not in assistant
        with TestingSession() as db:
            ctx = [m.content for m in get_recent_messages(db, conv, 50)]
            assert "First answer." not in ctx and "Second answer." in ctx


@pytest.mark.parametrize("mode", ["provider_error", "empty_output"])
def test_failed_or_empty_regeneration_preserves_previous_reply(behavior, mode) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, _ = start(client)
        conv, user_msg = _first_turn(client, token, cid, behavior)
        behavior["chunks"] = []
        behavior["raise"] = RuntimeError("boom") if mode == "provider_error" else None
        _regenerate(client, token, cid, conv, user_msg.id, "req-turn-0003")
        gens = [m for m in rows(conv, "assistant") if m.model]
        assert [m.status for m in gens] == ["completed", "failed"]
        assert gens[0].content == "First answer."
        visible = client.get(f"/api/conversations/{conv}/messages").json()["messages"]
        assert "First answer." in [m["content"] for m in visible]


def test_interrupted_regeneration_with_output_keeps_partial_and_supersedes(behavior) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, _ = start(client)
        conv, user_msg = _first_turn(client, token, cid, behavior)
        behavior["chunks"] = ["Partial new"]
        behavior["raise"] = RuntimeError("dropped")
        _regenerate(client, token, cid, conv, user_msg.id, "req-turn-0004")
        gens = [m for m in rows(conv, "assistant") if m.model]
        assert [m.status for m in gens] == ["superseded", "partial"]
        visible = [m["content"] for m in client.get(f"/api/conversations/{conv}/messages").json()["messages"]]
        assert "Partial new" in visible and "First answer." not in visible


def test_memory_cursor_stays_valid_after_regeneration(behavior) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, _ = start(client)
        conv, user_msg = _first_turn(client, token, cid, behavior)
        old_reply = [m for m in rows(conv, "assistant") if m.model][0]
        with TestingSession() as db:
            c = db.get(Conversation, conv)
            c.memory_cursor_id = old_reply.id
            db.commit()
        behavior["chunks"] = ["Second answer."]
        assert _regenerate(client, token, cid, conv, user_msg.id, "req-turn-0005").status_code == 200
        with TestingSession() as db:
            cursor = db.get(Conversation, conv).memory_cursor_id
            assert cursor is not None and cursor != old_reply.id
            target = db.get(Message, cursor)
            assert target is not None and target.status in ("completed", "partial")


def test_failed_regeneration_does_not_touch_memory_cursor(behavior) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, _ = start(client)
        conv, user_msg = _first_turn(client, token, cid, behavior)
        old_reply = [m for m in rows(conv, "assistant") if m.model][0]
        with TestingSession() as db:
            db.get(Conversation, conv).memory_cursor_id = old_reply.id
            db.commit()
        behavior["chunks"] = []
        behavior["raise"] = RuntimeError("boom")
        _regenerate(client, token, cid, conv, user_msg.id, "req-turn-0006")
        with TestingSession() as db:
            assert db.get(Conversation, conv).memory_cursor_id == old_reply.id
