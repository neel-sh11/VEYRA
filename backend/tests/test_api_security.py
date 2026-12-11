from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
from app.models import SessionRecord, User
from test_support import TestingSession, configure_app


def csrf(client: TestClient) -> str:
    r = client.get("/api/auth/csrf")
    assert r.status_code == 200
    return r.json()["token"]


def register(client: TestClient, email: str) -> tuple[str, dict]:
    token = csrf(client)
    r = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Strong-pass-123!", "display_name": "Tester", "accept_terms": True},
        headers={"X-CSRF-Token": token},
    )
    assert r.status_code == 201, r.text
    return token, r.json()


def test_auth_profile_update_favorites_and_csrf() -> None:
    configure_app()
    with TestClient(app) as client:
        token, _ = register(client, "user1@example.com")
        updated = client.patch("/api/auth/me", json={"display_name": "Neel"}, headers={"X-CSRF-Token": token})
        assert updated.status_code == 200
        assert updated.json()["display_name"] == "Neel"

        char = client.post(
            "/api/characters",
            json={
                "name": "Aria",
                "short_description": "A helpful test character",
                "personality": "Warm and concise",
                "background": "Test background",
                "speaking_style": "Direct",
                "greeting": "Hello!",
                "visibility": "public",
            },
            headers={"X-CSRF-Token": token},
        )
        assert char.status_code == 201
        cid = char.json()["id"]

        fav = client.post(f"/api/characters/{cid}/favorite", headers={"X-CSRF-Token": token})
        assert fav.status_code == 200 and fav.json()["is_favorited"] is True

        favs = client.get("/api/characters?favorites_only=true")
        assert favs.status_code == 200 and len(favs.json()) == 1

        conv = client.post(f"/api/conversations?character_id={cid}", headers={"X-CSRF-Token": token})
        conv_id = conv.json()["id"]

        # CSRF enforced on rename, archive, delete
        assert client.patch(f"/api/conversations/{conv_id}", json={"title": "No CSRF"}).status_code == 403
        assert client.post(f"/api/conversations/{conv_id}/archive").status_code == 403
        assert client.delete(f"/api/conversations/{conv_id}").status_code == 403

        # Search conversations
        renamed = client.patch(
            f"/api/conversations/{conv_id}",
            json={"title": "Architecture Review"},
            headers={"X-CSRF-Token": token},
        )
        assert renamed.status_code == 200
        found = client.get("/api/conversations?q=Architecture")
        assert found.status_code == 200 and len(found.json()) == 1


def test_expired_session_rejected() -> None:
    configure_app()
    with TestClient(app) as client:
        register(client, "expired@example.com")
        with TestingSession() as db:
            user = db.query(User).filter_by(email="expired@example.com").one()
            sess = db.query(SessionRecord).filter_by(user_id=user.id).one()
            sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()
        assert client.get("/api/auth/me").status_code == 401


def test_register_requires_terms_acceptance() -> None:
    configure_app()
    with TestClient(app) as client:
        token = csrf(client)
        r = client.post(
            "/api/auth/register",
            json={"email": "noterms@example.com", "password": "Strong-pass-123!", "display_name": "No Terms"},
            headers={"X-CSRF-Token": token},
        )
        assert r.status_code == 422


def test_csrf_token_is_stable_across_calls() -> None:
    configure_app()
    with TestClient(app) as client:
        first = client.get("/api/auth/csrf").json()["token"]
        second = client.get("/api/auth/csrf").json()["token"]
        assert first == second


def test_export_and_delete_account() -> None:
    configure_app()
    with TestClient(app) as client:
        token, _ = register(client, "delete-me@example.com")
        exported = client.get("/api/auth/me/export")
        assert exported.status_code == 200
        assert exported.json()["account"]["email"] == "delete-me@example.com"

        wrong = client.post("/api/auth/me/delete", json={"password": "nope"}, headers={"X-CSRF-Token": token})
        assert wrong.status_code == 401
        assert client.post("/api/auth/me/delete", json={"password": "Strong-pass-123!"}).status_code == 403

        ok = client.post(
            "/api/auth/me/delete", json={"password": "Strong-pass-123!"}, headers={"X-CSRF-Token": token}
        )
        assert ok.status_code == 204
        with TestingSession() as db:
            assert db.query(User).filter_by(email="delete-me@example.com").count() == 0
        assert client.get("/api/auth/me").status_code == 401


def test_avatar_must_be_https() -> None:
    configure_app()
    with TestClient(app) as client:
        token, _ = register(client, "avatar@example.com")
        body = {
            "name": "Aria",
            "short_description": "A helpful test character",
            "personality": "Warm and concise",
            "background": "Test background",
            "speaking_style": "Direct",
            "greeting": "Hello!",
            "avatar_url": "http://example.com/a.png",
        }
        assert client.post("/api/characters", json=body, headers={"X-CSRF-Token": token}).status_code == 422
        body["avatar_url"] = "https://example.com/a.png"
        assert client.post("/api/characters", json=body, headers={"X-CSRF-Token": token}).status_code == 201
