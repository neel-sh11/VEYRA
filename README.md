# Persona — AI Character Platform

FastAPI + PostgreSQL backend and Next.js 15 (App Router) frontend for chatting with AI characters
that keep long-term memory. Users can create public/private characters, favorite them, and export
or delete their data.

## Run locally (Docker)

```bash
cp .env.example .env        # fill in POSTGRES_PASSWORD, AUTH_SECRET, OPENAI_API_KEY
docker compose up --build   # migrations run automatically (the migrate job needs only DATABASE_URL)
docker compose exec backend python seed.py   # optional: sample characters
```

App: http://localhost:3000 · API docs (development only): http://localhost:8000/docs

## Local development without Docker

Requirements: Python 3.12, **Node.js 22** (`nvm use` reads `frontend/.nvmrc`), PostgreSQL 17 (or any
reachable PostgreSQL).

```bash
# backend
cd backend && pip install -r requirements-dev.txt && cp .env.example .env
cd .. && alembic -c alembic.ini upgrade head
cd backend && uvicorn app.main:app --reload
pytest -q tests                # unit/integration tests: in-memory/file SQLite + mocked AI provider

# frontend
cd frontend && cp .env.local.example .env.local
npm ci                         # needs package-lock.json, see below
npm run lint && npm run typecheck && npm run build && npm run dev
npx playwright test            # E2E against the full stack (see "E2E tests")
```

### One-time: create the frontend lockfile (still missing in this archive)

Builds are reproducible only with a committed `frontend/package-lock.json` (Docker and CI use
`npm ci` and fail without it). Create it once, with Node 22, without changing any version:

* GitHub: Actions → **Generate frontend lockfile** → Run workflow → merge the pull request it opens; or
* locally: `cd frontend && npm install --package-lock-only && git add package-lock.json`.

## Deploy to production

1. Point a DNS A record for your domain at a Linux server with Docker (Compose **v2.24+**).
2. In `.env` set `DOMAIN`, `FRONTEND_URLS=https://<domain>`, `NEXT_PUBLIC_API_URL=https://<domain>`,
   `NEXT_PUBLIC_SITE_URL=https://<domain>`, `COOKIE_SECURE=true`, `ENVIRONMENT=production`,
   a strong `POSTGRES_PASSWORD`, `AUTH_SECRET` (`openssl rand -hex 32`) and `OPENAI_API_KEY`;
   set `NEXT_PUBLIC_CONTACT_EMAIL` (**required** — the production build refuses the placeholder; it is
   shown on the login page for manual password recovery and on the legal pages) and
   `NEXT_PUBLIC_OPERATOR_NAME`. Optional: `ENABLE_MODERATION` (defaults to **on** in production) and
   `BETA_INVITE_CODE` (see below).
3. `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`

Caddy serves one HTTPS origin (`/api/*` → backend, everything else → frontend) with automatic
certificates. In production the backend refuses to start unless `COOKIE_SECURE=true`,
`OPENAI_API_KEY` is set and `FRONTEND_URLS` is not localhost; `/docs` is disabled.

### Network and trusted proxy

`docker-compose.prod.yml` puts Caddy, the backend and the frontend on a dedicated `edge` network
(`172.31.250.0/24`, Caddy fixed at `172.31.250.10`). The database stays on the default network and
is not reachable from Caddy or the frontend. The backend runs uvicorn with `--proxy-headers` and
`FORWARDED_ALLOW_IPS=<Caddy's IP>`, so `X-Forwarded-For/Proto` are honoured **only** from Caddy;
headers sent by anyone else are ignored. If the subnet clashes with your host/VPN, set `EDGE_SUBNET`
and `CADDY_IP` in `.env`.

Verify after deploying (these need a running stack; they were not run in the build environment):

```bash
curl -s https://<domain>/api/health                         # {"status":"ok",...}
curl -s -H 'X-Forwarded-For: 203.0.113.9' https://<domain>/api/health >/dev/null
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs --tail=5 backend
# The uvicorn access line must show YOUR public IP, not 203.0.113.9 and not 172.31.250.10.
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend python -c "import uvicorn;print(uvicorn.__version__)"
curl -sI https://<domain>/api/auth/csrf | grep -i set-cookie  # cookies must carry Secure; HttpOnly where applicable
```

Direct access to `:8000`/`:3000` is closed in production (`ports: !reset []`); confirm with
`nmap`/`curl` from outside that only 80/443 answer.

## Platform behaviour

* **Daily quota.** Each assistant *generation* counts toward `DAILY_MESSAGE_LIMIT` (default 300 per
  rolling 24 h, `0` = unlimited): rows with `role=assistant`, `model` set and status
  `pending`, `completed`, `partial` or `superseded`. Greetings and `failed` rows do not count; retries
  and regenerations do. The check and the reservation insert happen in one transaction that holds a
  `SELECT … FOR UPDATE` lock on the user row (PostgreSQL), so concurrent requests cannot exceed the
  limit. Over the limit → HTTP 429. (Tests on SQLite use a per-process lock instead; that is a test
  fallback, not a production mechanism.)
* **Message lifecycle.** One assistant row per generation, updated in place:
  `pending` → `completed` | `partial` (stream interrupted after some output) | `failed` (no output).
  A replaced reply becomes `superseded` — only after the replacement has stored non-empty output, so
  a failed regeneration never destroys the last good answer. Only `completed`/`partial` messages
  appear in history, counts, summaries and AI context. Nothing is deleted.
* **Idempotency.** Re-sending a `request_id` whose answer completed replays that answer without using
  quota; one still `pending` returns HTTP 409; a pending reservation older than
  `RESERVATION_TIMEOUT_SECONDS` (600) is treated as abandoned (worker crash) and marked `failed`.
* **Passwords** use Argon2id (64 MiB memory, 3 passes, 4 lanes, 16-byte salt). Existing PBKDF2
  hashes keep working and are upgraded transparently after a successful login (compare-and-set, so a
  concurrent password change is never overwritten). Failed logins never touch the stored hash.

* **Content moderation** (`ENABLE_MODERATION`, default on in production, off in development/tests;
  an explicit `true`/`false` always wins; unrecognised values stop the app at startup). It uses the
  existing OpenAI client and key with `omni-moderation-latest` (10 s timeout, one request, no retry loop).
  * *Chat:* each message is checked after its reservation is made and before generation. Flagged →
    the SSE stream sends `{"type":"error","message":"This message violates our content safety
    guidelines."}`, no AI call is made, the reservation row becomes `failed` (no second assistant row,
    `request_id` cleared, not counted toward the quota), and the flagged user message is hidden from
    history and AI context (otherwise it would be replayed to the model as context on the next turn).
  * *Public characters:* creating/updating a character whose resulting visibility is `public`
    moderates `name`, `short_description`, `long_description`, `personality`, `background` and
    `greeting` (labelled fields, final values). Flagged → HTTP 400 and nothing is saved.
    Private/unlisted updates and public→private changes are not checked.
  * *Failures:* transient provider problems (network, timeout, 5xx, rate limiting) are logged without
    any user text and **fail open** so an outage cannot take chat down. Permanent problems (invalid or
    missing key, bad request/model, exhausted billing quota) **fail closed**: chat answers with the
    generic generation error (the reservation is released as `failed`), character saves return 503;
    provider details are never shown to users.
* **Beta invite code** (`BETA_INVITE_CODE`, blank = open registration). When set, `POST /api/auth/register`
  needs a matching `invite_code` (constant-time comparison, HTTP 403 otherwise), checked *after* the
  existing registration rate limits so codes cannot be guessed faster than 10 tries/hour/IP. The public
  `GET /api/auth/config` returns only `{"invite_required": true|false}`. The register page shows an
  "Invite code" field only when required and refuses to submit if that setting cannot be loaded.
  An invite code is an extra gate only; rate limits and daily quotas still apply.
* **Password recovery** is manual during beta: the login page links `mailto:` to the configured
  contact address. There is no automated reset flow (no email delivery is configured).

## Backups and recovery

`deploy/backup-postgres.sh` takes a verified `pg_dump -Fc` backup of the running database.

**Cron:** the script sets a fixed `PATH` (`/usr/local/sbin:…:/bin`) so it works under cron's minimal environment.

**How it works.** `pg_dump`/`pg_restore` run *inside* the `postgres` container via
`docker compose exec`, so the host needs only Docker + the compose plugin, `flock` (util-linux), GNU
`date`/`find`. The password is read from the container's own environment — never on a host command
line, in `ps`, or in logs. It uses `flock` (one backup at a time), `umask 077`, writes to a temporary
file in the destination directory, checks it is non-empty, a custom-format archive, and readable by
`pg_restore --list`, then atomically renames it to `persona-YYYYmmddTHHMMSSZ.dump` (mode 600). Only
**after** a verified new backup does it delete files that match that exact name pattern and are older
than the retention period (default **14 days**); a failed run never prunes anything, and an
interrupted run leaves no partial file behind.

```bash
# manual run (from the repository root, as a user allowed to run docker)
sudo install -d -m 700 /var/backups/persona
BACKUP_DIR=/var/backups/persona deploy/backup-postgres.sh

# cron (daily 03:15), alert if it fails — example uses a dead-man's-switch URL you control
15 3 * * * cd /opt/persona && BACKUP_DIR=/var/backups/persona deploy/backup-postgres.sh >>/var/log/persona-backup.log 2>&1 && curl -fsS -m 10 https://hc-ping.example/UUID >/dev/null
```

Variables: `BACKUP_DIR` (default `/var/backups/persona`), `RETENTION_DAYS` (14), `COMPOSE_FILES`
(`docker-compose.yml:docker-compose.prod.yml`), `DB_SERVICE` (`postgres`). The directory must be
writable by the invoking user; keep it mode 700.

**Off-server copy (required — a backup on the same disk is not a disaster-recovery plan).** Encrypt
and sync after each run, for example:

```bash
age -r <public-key> -o - /var/backups/persona/persona-LATEST.dump | rclone rcat remote:persona-backups/persona-LATEST.dump.age
```

(or `restic`/`borg`, which encrypt natively). Keep the decryption key somewhere other than the server.

**Monitoring.** Alert when no new `persona-*.dump` appeared in the last 26 h, when the newest file is
much smaller than usual, or when the cron job exits non-zero.

**Restore — always into a separate recovery database, never straight over production:**

```bash
docker compose exec -T postgres createdb -U persona persona_recovery
docker compose exec -T postgres pg_restore -U persona -d persona_recovery --no-owner --exit-on-error < persona-YYYYmmddTHHMMSSZ.dump
docker compose exec -T postgres psql -U persona -d persona_recovery -c "select count(*) from users;"
```

Inspect the recovered data; only then decide whether to cut over. **Important:** the script's
`pg_restore --list` check proves the archive is readable, **not** that a full restore will succeed.
Only an actual restore into a scratch database proves that — do one at least monthly and after any
PostgreSQL major-version change.

## E2E tests

`frontend/e2e/beta.spec.ts` drives the real UI against the real API and database (no mocked success
responses). Start the full stack, then `E2E_BASE_URL=http://localhost:3000 npx playwright test`.
The "complete user journey" test also needs a working `OPENAI_API_KEY` because it waits for a real
AI reply; the settings/export/delete/theme tests do not use the AI provider. The "late auth must not
overwrite typed edits" rule is implemented with an explicit dirty flag, but the form only renders
after the user is loaded, so that exact race cannot be reproduced end-to-end.

## Migrations

`0005_memory_cursor` is a consolidated baseline (the original 0001–0004 files were never in this
tree) so an empty database can be built; databases already at 0005 or later are unaffected. `0006`
adds favorites, session revocation and token accounting; `0007` records terms acceptance. The
migration environment imports only `app.db_base`: it needs `DATABASE_URL` and nothing else.

## Release notes: deploying and rolling back this version

* **No schema migration** is part of this hardening release.
* **Before deploying:** take a backup (`deploy/backup-postgres.sh`) and test a restore; commit the
  frontend lockfile; set the env vars above; remove any `FORWARDED_ALLOW_IPS=*` from your `.env`.
* **Sequence:** `up -d --build` runs `migrate` (no-op if already at head) before the backend starts.
* **Rollback:** redeploy the previous image tags. Two cautions: (1) users who log in after this
  release have Argon2id hashes, which an older release cannot verify — if you must roll back, keep
  `argon2-cffi` and the new `auth.py`, or expect those users to need password resets; (2) messages in
  `pending`/`superseded` status written by this release are unknown to older code and would show up
  there as ordinary messages. Restoring a backup is the only way to undo data changes.

## Launch checklist

- [ ] Legal review of `frontend/app/terms` and `frontend/app/privacy` and the minimum age (16).
- [ ] `ENABLE_MODERATION` is on (default in production): check with a flagged test message on staging.
      Note: `example_dialogue`, `speaking_style`, `system_instructions`, `tags` and *unlisted* characters
      are not moderated at save time; consider adding them.
- [ ] `NEXT_PUBLIC_CONTACT_EMAIL` is a real, monitored address (people are told to write to it).
- [ ] Decide on `BETA_INVITE_CODE` (closed beta) and keep it out of logs, screenshots and the repo.
- [ ] Off-server encrypted backups running, and a restore test completed.
- [ ] OpenAI monthly spend limit set; `DAILY_MESSAGE_LIMIT` tuned.
- [ ] Error monitoring (e.g. Sentry) and an uptime check on `/api/ready`.
- [ ] Rate limits (per-minute, login) are in-memory per process: run one backend instance, or move the
      limiter to Redis before scaling horizontally.
