import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")


_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def _env_bool(name: str, default: bool) -> bool:
    """Parse a boolean env var. Unset/blank -> default; unrecognised values fail at startup
    (a typo in a security switch must not silently pick a side)."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise RuntimeError(f"{name} must be one of: true, false, 1, 0, yes, no, on, off")


class Settings:
    def __init__(self) -> None:
        self.environment: str = os.getenv("ENVIRONMENT", "development").strip().lower()
        self.database_url: str = os.getenv("DATABASE_URL", "")
        self.openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
        self.openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
        raw_models = os.getenv("OPENAI_ALLOWED_MODELS", "gpt-4o-mini,gpt-4o,gpt-4.1-mini")
        allowed = [m.strip() for m in raw_models.split(",") if m.strip()]
        if self.openai_model and self.openai_model not in allowed:
            allowed.insert(0, self.openai_model)
        self.openai_allowed_models: list[str] = allowed
        self.auth_secret: str = os.getenv("AUTH_SECRET", "")
        self.frontend_urls: list[str] = [
            x.strip() for x in os.getenv("FRONTEND_URLS", "http://localhost:3000").split(",") if x.strip()
        ]
        self.cookie_secure: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true"
        self.cookie_samesite: str = os.getenv("COOKIE_SAMESITE", "lax").lower()
        self.session_days: int = int(os.getenv("SESSION_DAYS", "14"))
        self.max_message_length: int = int(os.getenv("MAX_MESSAGE_LENGTH", "6000"))
        self.max_output_tokens: int = int(os.getenv("MAX_OUTPUT_TOKENS", "1024"))
        self.context_messages: int = int(os.getenv("CONTEXT_MESSAGES", "40"))
        self.summary_trigger_messages: int = int(os.getenv("SUMMARY_TRIGGER_MESSAGES", "60"))
        self.summary_keep_messages: int = int(os.getenv("SUMMARY_KEEP_MESSAGES", "24"))
        self.rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
        # Content moderation (OpenAI omni-moderation via the existing OpenAI client/key).
        # Default: on in production, off in development/tests. An explicit value always wins.
        self.enable_moderation: bool = _env_bool("ENABLE_MODERATION", self.environment == "production")
        # Optional closed-beta gate. Empty = open registration. Never logged or returned by the API.
        self.beta_invite_code: str = os.getenv("BETA_INVITE_CODE", "").strip()
        self.daily_message_limit: int = int(os.getenv("DAILY_MESSAGE_LIMIT", "300"))
        # A pending reservation older than this is treated as abandoned (worker crash/restart).
        self.reservation_timeout_seconds: int = int(os.getenv("RESERVATION_TIMEOUT_SECONDS", "600"))

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured")
    if not settings.auth_secret or len(settings.auth_secret) < 32:
        raise RuntimeError("AUTH_SECRET must be configured with at least 32 characters")
    if settings.cookie_samesite not in {"lax", "strict", "none"}:
        raise RuntimeError("COOKIE_SAMESITE must be lax, strict, or none")
    if settings.cookie_samesite == "none" and not settings.cookie_secure:
        raise RuntimeError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")
    if settings.is_production:
        if not settings.cookie_secure:
            raise RuntimeError("COOKIE_SECURE must be true when ENVIRONMENT=production")
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY must be set when ENVIRONMENT=production")
        if any(u.startswith("http://localhost") for u in settings.frontend_urls):
            raise RuntimeError("FRONTEND_URLS must list your real https origin(s) in production")
    return settings
