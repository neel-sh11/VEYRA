import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import check_db_health
from app.routes.auth import router as auth_router
from app.routes.characters import router as characters_router
from app.routes.chat import drain_background_tasks
from app.routes.chat import router as chat_router
from app.routes.conversations import router as conversations_router
from app.services.ai_service import close_provider

settings = get_settings()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("persona.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await drain_background_tasks()
    await close_provider()


app = FastAPI(
    title="Persona API",
    version="3.1.0",
    description="AI character conversation platform API",
    lifespan=lifespan,
    # Interactive docs are handy in development but are not exposed in production.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_urls,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
    expose_headers=["X-Conversation-Id", "X-Request-Id"],
)


class RequestContextMiddleware:
    """Pure ASGI middleware: request id, API security headers, one access-log line.

    Deliberately not BaseHTTPMiddleware, so SSE streams and client-disconnect
    cancellation (used to persist partial replies) behave exactly as without it.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        request_id = (headers.get("x-request-id") or "")[:64] or uuid.uuid4().hex[:16]
        started = time.perf_counter()
        method, path = scope["method"], scope["path"]
        status_holder = {"code": 0}

        async def send_wrapper(message) -> None:
            if message["type"] == "http.response.start":
                status_holder["code"] = message["status"]
                existing = {k.lower() for k, _ in message.get("headers", [])}
                extra = [(b"x-request-id", request_id.encode("latin-1", "ignore"))]
                defaults = {
                    b"x-content-type-options": b"nosniff",
                    b"referrer-policy": b"no-referrer",
                    b"cache-control": b"no-store",
                }
                if settings.is_production:
                    defaults[b"strict-transport-security"] = b"max-age=63072000; includeSubDomains"
                extra += [(k, v) for k, v in defaults.items() if k not in existing]
                message["headers"] = list(message.get("headers", [])) + extra
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            if path not in {"/api/health", "/api/ready"}:
                logger.info(
                    "rid=%s %s %s -> %s %dms",
                    request_id,
                    method,
                    path,
                    status_holder["code"] or "-",
                    int((time.perf_counter() - started) * 1000),
                )


app.add_middleware(RequestContextMiddleware)

app.include_router(auth_router)
app.include_router(characters_router)
app.include_router(conversations_router)
app.include_router(chat_router)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "persona-api"}


@app.get("/api/ready", tags=["system"])
def ready():
    if not check_db_health():
        return JSONResponse(status_code=503, content={"status": "degraded"})
    return {"status": "ready"}
