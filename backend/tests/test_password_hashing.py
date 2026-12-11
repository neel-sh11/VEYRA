from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import (
    _hasher,
    hash_password,
    hash_password_legacy_pbkdf2,
    password_needs_rehash,
    verify_password,
)
from app.main import app
from app.models import User
from app.routes.auth import _upgrade_password_hash
from test_support import TestingSession, configure_app

PW = "Strong-pass-123!"


def _login(client: TestClient, email: str, password: str):
    token = client.get("/api/auth/csrf").json()["token"]
    return client.post(
        "/api/auth/login", json={"email": email, "password": password}, headers={"X-CSRF-Token": token}
    )


def _make_user(email: str, stored_hash: str) -> None:
    with TestingSession() as db:
        db.add(User(email=email, password_hash=stored_hash, display_name="Hash Test"))
        db.commit()


def _stored(email: str) -> str:
    with TestingSession() as db:
        return db.scalar(select(User.password_hash).where(User.email == email))


def test_new_hashes_are_argon2id_with_explicit_parameters() -> None:
    h = hash_password(PW)
    assert h.startswith("$argon2id$")
    assert "m=65536,t=3,p=4" in h
    assert not password_needs_rehash(h)
    assert _hasher.time_cost == 3 and _hasher.memory_cost == 65536 and _hasher.parallelism == 4


def test_argon2_verify_and_reject() -> None:
    h = hash_password(PW)
    assert verify_password(PW, h)
    assert not verify_password("wrong-password", h)
    assert not verify_password(PW, "$argon2id$garbage")


def test_legacy_pbkdf2_still_verifies_and_needs_rehash() -> None:
    legacy = hash_password_legacy_pbkdf2(PW)
    assert legacy.startswith("pbkdf2_sha256$")
    assert verify_password(PW, legacy)
    assert not verify_password("wrong-password", legacy)
    assert password_needs_rehash(legacy)


def test_successful_legacy_login_upgrades_hash() -> None:
    configure_app()
    _make_user("legacy@example.com", hash_password_legacy_pbkdf2(PW))
    with TestClient(app) as client:
        assert _login(client, "legacy@example.com", PW).status_code == 200
        assert _stored("legacy@example.com").startswith("$argon2id$")
        client.cookies.clear()
        assert _login(client, "legacy@example.com", PW).status_code == 200   # works with new hash


def test_failed_legacy_login_does_not_change_hash() -> None:
    configure_app()
    legacy = hash_password_legacy_pbkdf2(PW)
    _make_user("legacy2@example.com", legacy)
    with TestClient(app) as client:
        assert _login(client, "legacy2@example.com", "not-the-password").status_code == 401
    assert _stored("legacy2@example.com") == legacy


def test_hash_upgrade_does_not_overwrite_concurrent_credential_change() -> None:
    configure_app()
    legacy = hash_password_legacy_pbkdf2(PW)
    _make_user("race@example.com", legacy)
    changed = hash_password("A-newer-password-456!")
    with TestingSession() as stale, TestingSession() as other:
        user = stale.scalar(select(User).where(User.email == "race@example.com"))
        other_user = other.scalar(select(User).where(User.email == "race@example.com"))
        other_user.password_hash = changed
        other.commit()
        _upgrade_password_hash(stale, user, PW)      # holds the old hash -> must be a no-op
    assert _stored("race@example.com") == changed
