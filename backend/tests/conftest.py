import os
import sys
import types
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("AUTH_SECRET", "test-secret-that-is-long-enough-for-tests-123456")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if "openai" not in sys.modules:
    fake_openai = types.ModuleType("openai")

    class AsyncOpenAI:
        def __init__(self, *args, **kwargs):
            pass

        async def close(self):
            pass

    fake_openai.AsyncOpenAI = AsyncOpenAI
    sys.modules["openai"] = fake_openai
