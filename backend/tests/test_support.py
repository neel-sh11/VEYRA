import os
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("AUTH_SECRET", "test-secret-that-is-long-enough-for-tests-123456")

if "openai" not in sys.modules:
    fake_openai = types.ModuleType("openai")

    class AsyncOpenAI:
        def __init__(self, *args, **kwargs):
            pass

        async def close(self):
            pass

    fake_openai.AsyncOpenAI = AsyncOpenAI
    sys.modules["openai"] = fake_openai

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.routes.chat as chat_route  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.rate_limit import limiter  # noqa: E402

engine = create_engine(
    "sqlite+pysqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
Base.metadata.create_all(engine)
TestingSession = sessionmaker(bind=engine, expire_on_commit=False)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


def reset_db() -> None:
    limiter.reset()
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        for table in Base.metadata.tables.values():
            conn.execute(table.delete())
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")


def configure_app() -> None:
    app.dependency_overrides[get_db] = override_db
    chat_route.SessionLocal = TestingSession
    reset_db()
