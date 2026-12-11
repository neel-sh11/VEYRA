"""The Alembic environment must not require the application's runtime settings."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE_ENV_KEYS = {"PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "VIRTUAL_ENV", "SYSTEMROOT"}

SCRIPT = r"""
import sys, io, contextlib
from alembic.config import main
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    main(argv=["-c", "alembic.ini", "upgrade", "head", "--sql"])
out = buf.getvalue()
assert "CREATE TABLE messages" in out, "migrations did not render"
assert "0007_terms_acceptance" in out, "head revision missing"
assert "app.config" not in sys.modules, "migration env imported application settings"
assert "app.database" not in sys.modules, "migration env created the application engine"
from app.db_base import Base
expected = {"users", "sessions", "characters", "character_favorites", "conversations", "messages"}
assert expected <= set(Base.metadata.tables), sorted(Base.metadata.tables)
print("MIGRATION_ENV_OK")
"""


def test_migration_env_needs_only_database_url() -> None:
    env = {k: v for k, v in os.environ.items() if k in BASE_ENV_KEYS}
    env["DATABASE_URL"] = "postgresql+psycopg://migrator:not-a-real-password@localhost:5432/persona_test"
    for name in ("OPENAI_API_KEY", "AUTH_SECRET", "COOKIE_SECURE", "FRONTEND_URLS", "ENVIRONMENT"):
        assert name not in env
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert "MIGRATION_ENV_OK" in result.stdout
