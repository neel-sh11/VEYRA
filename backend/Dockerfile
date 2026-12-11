FROM python:3.12-slim AS builder
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY backend/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

FROM python:3.12-slim AS runner
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/opt/venv/bin:$PATH"
RUN groupadd --system appgroup && useradd --system --gid appgroup --no-create-home appuser
COPY --from=builder /opt/venv /opt/venv
COPY backend ./backend
COPY migrations ./migrations
COPY alembic.ini ./alembic.ini
RUN chown -R appuser:appgroup /app
USER appuser
WORKDIR /app/backend
EXPOSE 8000
# --proxy-headers makes request.client the real visitor IP when a reverse proxy (Caddy, nginx,
# a platform load balancer) fronts the API. Trust is limited by FORWARDED_ALLOW_IPS.
ENV FORWARDED_ALLOW_IPS=127.0.0.1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
