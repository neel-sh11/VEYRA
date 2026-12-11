import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from test_support import configure_app

SECRET = "beta-invite-XYZ-123"
GOOD = {"password": "Strong-pass-123!", "display_name": "Invitee", "accept_terms": True}


def csrf(client: TestClient) -> str:
    return client.get("/api/auth/csrf").json()["token"]


def register(client: TestClient, email: str, **extra):
    return client.post(
        "/api/auth/register",
        json={"email": email, **GOOD, **extra},
        headers={"X-CSRF-Token": csrf(client)},
    )


@pytest.fixture
def invite(monkeypatch):
    monkeypatch.setattr(get_settings(), "beta_invite_code", SECRET)


def test_open_registration_when_no_code_is_configured(monkeypatch) -> None:
    configure_app()
    monkeypatch.setattr(get_settings(), "beta_invite_code", "")
    with TestClient(app) as client:
        assert register(client, "open1@example.com").status_code == 201
        # a supplied code is simply ignored when the gate is off
        assert register(client, "open2@example.com", invite_code="whatever").status_code == 201


def test_missing_invite_code_is_forbidden(invite) -> None:
    configure_app()
    with TestClient(app) as client:
        res = register(client, "a@example.com")
        assert res.status_code == 403
        assert res.json()["detail"] == "A valid invite code is required during beta"
        assert SECRET not in res.text


@pytest.mark.parametrize("code", ["wrong-code", "", "   ", SECRET.lower(), SECRET + "x", "ünïcode-€"])
def test_incorrect_invite_code_is_forbidden(invite, code) -> None:
    configure_app()
    with TestClient(app) as client:
        res = register(client, "b@example.com", invite_code=code)
        assert res.status_code == 403 and SECRET not in res.text


def test_correct_invite_code_allows_registration(invite) -> None:
    configure_app()
    with TestClient(app) as client:
        res = register(client, "c@example.com", invite_code=SECRET)
        assert res.status_code == 201 and res.json()["email"] == "c@example.com"
        assert SECRET not in res.text


def test_config_endpoint_reports_gate_without_leaking_code(monkeypatch) -> None:
    configure_app()
    with TestClient(app) as client:                         # no session: it is public
        monkeypatch.setattr(get_settings(), "beta_invite_code", "")
        assert client.get("/api/auth/config").json() == {"invite_required": False}
        monkeypatch.setattr(get_settings(), "beta_invite_code", SECRET)
        res = client.get("/api/auth/config")
        assert res.status_code == 200
        assert res.json() == {"invite_required": True}       # exactly this, nothing else
        assert SECRET not in res.text


def test_existing_validation_and_terms_still_enforced(invite) -> None:
    configure_app()
    with TestClient(app) as client:
        token = csrf(client)
        h = {"X-CSRF-Token": token}
        base = {"email": "v@example.com", "invite_code": SECRET, **GOOD}
        assert client.post("/api/auth/register", json={**base, "accept_terms": False}, headers=h).status_code == 422
        assert client.post("/api/auth/register", json={**base, "password": "short"}, headers=h).status_code == 422
        assert client.post("/api/auth/register", json={**base, "invite_code": "x" * 129}, headers=h).status_code == 422
        assert client.post("/api/auth/register", json={**base, "email": "not-an-email"}, headers=h).status_code == 422
        # CSRF is still required
        assert client.post("/api/auth/register", json=base).status_code == 403


def test_registration_rate_limits_still_apply_to_invite_guessing(invite) -> None:
    configure_app()
    with TestClient(app) as client:
        # per-IP limit: 10 attempts per hour, then 429 even before any code is checked
        for i in range(10):
            assert register(client, f"guess{i}@example.com", invite_code="nope").status_code == 403
        assert register(client, "guess10@example.com", invite_code="nope").status_code == 429


def test_per_email_rate_limit_still_applies(invite) -> None:
    configure_app()
    with TestClient(app) as client:
        for _ in range(5):
            assert register(client, "same@example.com", invite_code="nope").status_code == 403
        assert register(client, "same@example.com", invite_code=SECRET).status_code == 429
