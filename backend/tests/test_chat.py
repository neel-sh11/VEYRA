from fastapi.testclient import TestClient
from sqlalchemy import select

import app.routes.chat as chat_route
from app.main import app
from app.models import Conversation, Message
from test_support import TestingSession, configure_app


def csrf(client: TestClient) -> str:
    return client.get("/api/auth/csrf").json()["token"]


def test_chat_stream_idempotency_and_message_edit_delete(monkeypatch) -> None:
    configure_app()

    async def fake_stream(character, messages, summary=None, model=None, usage=None):
        yield "I will remember "
        yield "that."

    monkeypatch.setattr(chat_route, "stream_response", fake_stream)

    with TestClient(app) as client:
        token = csrf(client)
        assert client.post(
            "/api/auth/register",
            json={"email": "chat@example.com", "password": "Strong-pass-123!", "display_name": "Chat User", "accept_terms": True},
            headers={"X-CSRF-Token": token},
        ).status_code == 201
        char = client.post(
            "/api/characters",
            json={
                "name": "Aria",
                "short_description": "A helpful test character",
                "personality": "Warm and concise",
                "background": "Test background",
                "speaking_style": "Natural",
                "greeting": "Hello!",
                "visibility": "public",
            },
            headers={"X-CSRF-Token": token},
        )
        cid = char.json()["id"]
        payload = {"character_id": cid, "message": "My favorite drink is coffee.", "request_id": "req-12345678"}
        res = client.post("/api/chat", json=payload, headers={"X-CSRF-Token": token})
        assert res.status_code == 200
        assert "I will remember " in res.text

        with TestingSession() as db:
            conv = db.scalar(select(Conversation).order_by(Conversation.id.desc()))
            msgs = db.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id)).all()
            user_msg = [m for m in msgs if m.role == "user"][-1]
            asst_msg = [m for m in msgs if m.role == "assistant"][-1]

        # Edit user message
        edit = client.patch(
            f"/api/conversations/{conv.id}/messages/{user_msg.id}",
            json={"content": "My favorite drink is espresso."},
            headers={"X-CSRF-Token": token},
        )
        assert edit.status_code == 200 and edit.json()["content"] == "My favorite drink is espresso."

        # Delete assistant message
        dl = client.delete(
            f"/api/conversations/{conv.id}/messages/{asst_msg.id}",
            headers={"X-CSRF-Token": token},
        )
        assert dl.status_code == 204


def test_daily_message_limit(monkeypatch) -> None:
    configure_app()

    async def fake_stream(character, messages, summary=None, model=None, usage=None):
        yield "ok"

    monkeypatch.setattr(chat_route, "stream_response", fake_stream)
    monkeypatch.setattr(chat_route.get_settings(), "daily_message_limit", 1)

    with TestClient(app) as client:
        token = csrf(client)
        client.post(
            "/api/auth/register",
            json={"email": "limit@example.com", "password": "Strong-pass-123!", "display_name": "Limit", "accept_terms": True},
            headers={"X-CSRF-Token": token},
        )
        cid = client.post(
            "/api/characters",
            json={
                "name": "Aria",
                "short_description": "A helpful test character",
                "personality": "Warm and concise",
                "background": "Test background",
                "speaking_style": "Natural",
                "greeting": "Hello!",
                "visibility": "public",
            },
            headers={"X-CSRF-Token": token},
        ).json()["id"]
        first = client.post(
            "/api/chat",
            json={"character_id": cid, "message": "hello there", "request_id": "req-aaaaaaaa"},
            headers={"X-CSRF-Token": token},
        )
        assert first.status_code == 200
        second = client.post(
            "/api/chat",
            json={"character_id": cid, "message": "hello again", "request_id": "req-bbbbbbbb"},
            headers={"X-CSRF-Token": token},
        )
        assert second.status_code == 429
