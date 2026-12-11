"""OpenAI moderation gate. The OpenAI API is always mocked: nothing here calls the real service."""
import asyncio
import logging
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import app.routes.characters as characters_route
import app.routes.chat as chat_route
import app.services.ai_service as ai_service
from app.main import app
from app.models import Character, Message
from app.services.ai_service import (
    AIProviderError,
    ContentModerationError,
    ModerationServiceError,
    check_moderation,
)
from test_quota_and_lifecycle import CHAR, _count, csrf, only_conversation_id, rows, send, start
from test_support import TestingSession, configure_app


# ------------------------------------------------------------------ provider doubles

class APIConnectionError(Exception):          # same class name the OpenAI SDK uses
    pass


class InternalServerError(Exception):
    status_code = 503


class AuthenticationError(Exception):
    status_code = 401


class BadRequestError(Exception):
    status_code = 400


class QuotaExhausted(Exception):
    status_code = 429
    code = "insufficient_quota"


class FakeModerations:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls: list[dict] = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def verdict(flagged: bool):
    return SimpleNamespace(results=[SimpleNamespace(flagged=flagged)])


@pytest.fixture
def moderation(monkeypatch):
    """Enable moderation and install a fake provider. Set `moderation.api.outcome` per test."""
    monkeypatch.setattr(ai_service.get_settings(), "enable_moderation", True)
    api = FakeModerations(verdict(False))
    provider = SimpleNamespace(client=SimpleNamespace(moderations=api))
    monkeypatch.setattr(ai_service, "get_provider", lambda: provider)
    return SimpleNamespace(api=api)


# ------------------------------------------------------------------ service behaviour

def test_disabled_makes_no_api_request(monkeypatch) -> None:
    monkeypatch.setattr(ai_service.get_settings(), "enable_moderation", False)

    def boom():
        raise AssertionError("provider must not be used when moderation is disabled")

    monkeypatch.setattr(ai_service, "get_provider", boom)
    asyncio.run(check_moderation("anything"))


def test_clean_content_passes_and_uses_expected_model(moderation) -> None:
    asyncio.run(check_moderation("a perfectly friendly message"))
    assert len(moderation.api.calls) == 1
    call = moderation.api.calls[0]
    assert call["model"] == "omni-moderation-latest" and call["input"] == "a perfectly friendly message"


def test_flagged_content_raises(moderation) -> None:
    moderation.api.outcome = verdict(True)
    with pytest.raises(ContentModerationError):
        asyncio.run(check_moderation("bad"))


@pytest.mark.parametrize("error", [APIConnectionError("net down"), TimeoutError(), InternalServerError("boom")])
def test_transient_failures_fail_open_without_logging_content(moderation, caplog, error) -> None:
    moderation.api.outcome = error
    with caplog.at_level(logging.WARNING):
        asyncio.run(check_moderation("super secret user text"))      # no exception: allowed through
    assert "super secret user text" not in caplog.text
    assert any(r.levelno == logging.WARNING for r in caplog.records)


@pytest.mark.parametrize("error", [AuthenticationError("bad key"), BadRequestError("bad model"), QuotaExhausted("no credit")])
def test_permanent_failures_do_not_fail_open(moderation, error) -> None:
    moderation.api.outcome = error
    with pytest.raises(ModerationServiceError):
        asyncio.run(check_moderation("text"))


def test_unconfigured_provider_does_not_fail_open(monkeypatch) -> None:
    monkeypatch.setattr(ai_service.get_settings(), "enable_moderation", True)

    def unconfigured():
        raise AIProviderError("AI provider is not configured")

    monkeypatch.setattr(ai_service, "get_provider", unconfigured)
    with pytest.raises(ModerationServiceError):
        asyncio.run(check_moderation("text"))


def test_flagged_result_is_never_mistaken_for_an_api_failure(moderation) -> None:
    moderation.api.outcome = verdict(True)
    with pytest.raises(ContentModerationError):
        asyncio.run(check_moderation("text"))
    assert not issubclass(ContentModerationError, AIProviderError)


def test_enable_moderation_defaults_and_overrides(monkeypatch) -> None:
    from app.config import Settings

    for env, raw, expected in [
        ("development", None, False),
        ("production", None, True),
        ("production", "false", False),
        ("development", "TRUE", True),
        ("production", "", True),
        ("development", "0", False),
        ("development", "yes", True),
    ]:
        monkeypatch.setenv("ENVIRONMENT", env)
        if raw is None:
            monkeypatch.delenv("ENABLE_MODERATION", raising=False)
        else:
            monkeypatch.setenv("ENABLE_MODERATION", raw)
        assert Settings().enable_moderation is expected, (env, raw)
    monkeypatch.setenv("ENABLE_MODERATION", "maybe")
    with pytest.raises(RuntimeError):
        Settings()


# ------------------------------------------------------------------ chat integration

@pytest.fixture
def chat_env(monkeypatch):
    """Fake AI stream + scriptable moderation hook for the chat route."""
    state = {"flag": False, "service_error": False, "stream_calls": 0, "checked": []}

    async def fake_stream(character, messages, summary=None, model=None, usage=None):
        state["stream_calls"] += 1
        yield "A friendly reply."

    async def fake_check(text):
        state["checked"].append(text)
        if state["service_error"]:
            raise ModerationServiceError("provider says: invalid api key sk-SECRET")
        if state["flag"]:
            raise ContentModerationError("flagged")

    monkeypatch.setattr(chat_route, "stream_response", fake_stream)
    monkeypatch.setattr(chat_route, "check_moderation", fake_check)
    return state


SAFETY = "This message violates our content safety guidelines."


def test_flagged_chat_message_is_rejected_cleanly(chat_env) -> None:
    configure_app()
    chat_env["flag"] = True
    with TestClient(app) as client:
        token, cid, uid = start(client)
        res = send(client, token, cid, "req-flag-0001", message="flagged text here")
        assert res.status_code == 200
        assert f'"message": "{SAFETY}"' in res.text and '"type": "error"' in res.text
        assert chat_env["stream_calls"] == 0                       # generation never started
        assert chat_env["checked"] == ["flagged text here"]

        conv = only_conversation_id()
        gens = [m for m in rows(conv, "assistant") if m.model]
        assert len(gens) == 1                                       # no second assistant row
        assert gens[0].status == "failed" and gens[0].request_id is None and gens[0].content == ""
        assert not [m for m in rows(conv) if m.status == "pending"]  # nothing left pending
        assert _count(uid) == 0                                     # not counted toward the quota

        # hidden from history and from the AI context; the flagged text is not kept visible
        listed = [m["content"] for m in client.get(f"/api/conversations/{conv}/messages").json()["messages"]]
        assert "flagged text here" not in listed
        assert client.get(f"/api/conversations/{conv}").json()["title"] == "New conversation"


def test_request_id_is_reusable_after_moderation_rejection(chat_env) -> None:
    configure_app()
    chat_env["flag"] = True
    with TestClient(app) as client:
        token, cid, uid = start(client)
        send(client, token, cid, "req-flag-0002", message="flagged text here")
        conv = only_conversation_id()
        chat_env["flag"] = False
        ok = send(client, token, cid, "req-flag-0002", message="a clean message", conversation_id=conv)
        assert ok.status_code == 200 and "A friendly reply." in ok.text
        assert chat_env["stream_calls"] == 1
        assert _count(uid) == 1


def test_moderation_runs_before_generation_for_clean_messages(chat_env) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, _ = start(client)
        res = send(client, token, cid, "req-clean-0001", message="hello friend")
        assert "A friendly reply." in res.text
        assert chat_env["checked"] == ["hello friend"] and chat_env["stream_calls"] == 1


def test_permanent_moderation_failure_fails_safe_without_leaking(chat_env) -> None:
    configure_app()
    chat_env["service_error"] = True
    with TestClient(app) as client:
        token, cid, uid = start(client)
        res = send(client, token, cid, "req-svc-00001", message="hello friend")
        assert res.status_code == 200 and '"type": "error"' in res.text
        assert SAFETY not in res.text                               # not described as a policy violation
        assert "sk-SECRET" not in res.text and "invalid api key" not in res.text
        assert chat_env["stream_calls"] == 0
        conv = only_conversation_id()
        gens = [m for m in rows(conv, "assistant") if m.model]
        assert [m.status for m in gens] == ["failed"] and gens[0].request_id is None
        assert _count(uid) == 0
        # the user's own message is not hidden: it was not flagged
        visible = [m["content"] for m in client.get(f"/api/conversations/{conv}/messages").json()["messages"]]
        assert "hello friend" in visible


# ------------------------------------------------------------------ public character moderation

@pytest.fixture
def char_env(monkeypatch):
    state = {"flag": False, "service_error": False, "inputs": []}

    async def fake_check(text):
        state["inputs"].append(text)
        if state["service_error"]:
            raise ModerationServiceError("secret provider detail")
        if state["flag"]:
            raise ContentModerationError("flagged")

    monkeypatch.setattr(characters_route, "check_moderation", fake_check)
    return state


def _character_count() -> int:
    with TestingSession() as db:
        return len(db.scalars(select(Character)).all())


def _post(client, token, **overrides):
    return client.post("/api/characters", json={**CHAR, **overrides}, headers={"X-CSRF-Token": token})


def test_flagged_public_character_creation_is_rejected(char_env) -> None:
    configure_app()
    char_env["flag"] = True
    with TestClient(app) as client:
        token = csrf(client)
        client.post(
            "/api/auth/register",
            json={"email": "c1@example.com", "password": "Strong-pass-123!", "display_name": "C One", "accept_terms": True},
            headers={"X-CSRF-Token": token},
        )
        res = _post(client, token, visibility="public")
        assert res.status_code == 400
        assert res.json()["detail"] == "This character violates our content safety guidelines."
        assert _character_count() == 0                              # nothing persisted


def test_clean_public_character_is_created_with_labelled_fields(char_env) -> None:
    configure_app()
    with TestClient(app) as client:
        token, _, _ = start(client)                                 # start() creates a public CHAR
        assert len(char_env["inputs"]) == 1
        text = char_env["inputs"][0]
        for label in ("[name]", "[short_description]", "[long_description]", "[personality]", "[background]", "[greeting]"):
            assert label in text
        assert "Warm and concise" in text and "Hello!" in text
        assert _character_count() == 1


def test_service_failure_blocks_public_character_without_leaking(char_env) -> None:
    configure_app()
    char_env["service_error"] = True
    with TestClient(app) as client:
        token = csrf(client)
        client.post(
            "/api/auth/register",
            json={"email": "c2@example.com", "password": "Strong-pass-123!", "display_name": "C Two", "accept_terms": True},
            headers={"X-CSRF-Token": token},
        )
        res = _post(client, token, visibility="public")
        assert res.status_code == 503 and "secret provider detail" not in res.text
        assert _character_count() == 0


def test_update_moderates_final_combined_public_fields(char_env) -> None:
    configure_app()
    with TestClient(app) as client:
        token, cid, _ = start(client)
        char_env["inputs"].clear()
        updated = {**CHAR, "personality": "Now far more adventurous and bold", "visibility": "public"}
        res = client.patch(f"/api/characters/{cid}", json=updated, headers={"X-CSRF-Token": token})
        assert res.status_code == 200
        assert len(char_env["inputs"]) == 1
        text = char_env["inputs"][0]
        assert "Now far more adventurous and bold" in text            # the new value
        assert "Aria" in text and "Hello!" in text                    # unchanged fields included

        char_env["flag"] = True
        bad = client.patch(f"/api/characters/{cid}", json={**updated, "personality": "something flagged here"},
                           headers={"X-CSRF-Token": token})
        assert bad.status_code == 400
        with TestingSession() as db:                                  # unchanged in the database
            assert db.get(Character, cid).personality == "Now far more adventurous and bold"


def test_publishing_a_private_character_triggers_moderation(char_env) -> None:
    configure_app()
    with TestClient(app) as client:
        token = csrf(client)
        client.post(
            "/api/auth/register",
            json={"email": "c3@example.com", "password": "Strong-pass-123!", "display_name": "C Three", "accept_terms": True},
            headers={"X-CSRF-Token": token},
        )
        cid = _post(client, token, visibility="private").json()["id"]
        assert char_env["inputs"] == []                               # private: no public moderation
        res = client.patch(f"/api/characters/{cid}", json={**CHAR, "visibility": "public"}, headers={"X-CSRF-Token": token})
        assert res.status_code == 200 and len(char_env["inputs"]) == 1

        char_env["flag"] = True
        cid2 = _post(client, token, name="Second", visibility="private").json()["id"]
        blocked = client.patch(f"/api/characters/{cid2}", json={**CHAR, "name": "Second", "visibility": "public"},
                               headers={"X-CSRF-Token": token})
        assert blocked.status_code == 400
        with TestingSession() as db:
            assert db.get(Character, cid2).visibility == "private"   # not published


def test_updates_that_are_not_public_do_not_invoke_moderation(char_env) -> None:
    configure_app()
    with TestClient(app) as client:
        token = csrf(client)
        client.post(
            "/api/auth/register",
            json={"email": "c4@example.com", "password": "Strong-pass-123!", "display_name": "C Four", "accept_terms": True},
            headers={"X-CSRF-Token": token},
        )
        cid = _post(client, token, visibility="private").json()["id"]
        client.patch(f"/api/characters/{cid}", json={**CHAR, "visibility": "private", "greeting": "Hi there!"},
                     headers={"X-CSRF-Token": token})
        assert char_env["inputs"] == []
        pub = _post(client, token, name="Public One", visibility="public").json()["id"]
        char_env["inputs"].clear()
        res = client.patch(f"/api/characters/{pub}", json={**CHAR, "name": "Public One", "visibility": "private"},
                           headers={"X-CSRF-Token": token})
        assert res.status_code == 200 and char_env["inputs"] == []     # public -> private needs no check
