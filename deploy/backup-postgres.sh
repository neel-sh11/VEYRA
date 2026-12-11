#!/usr/bin/env bash
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
# Persona PostgreSQL backup: verified, atomic, locked, with 14-day retention.
#
# How it connects: pg_dump / pg_restore run INSIDE the running `postgres` container through
# `docker compose exec`, so the host needs only Docker, the compose plugin and util-linux's
# `flock` (plus GNU date/find). The database password is read from the container's own
# environment and never appears on a host command line, in logs, or in `ps` output.
#
# Configuration (environment variables, all optional):
#   BACKUP_DIR       destination directory           (default /var/backups/persona)
#   RETENTION_DAYS   delete verified backups older   (default 14)
#   COMPOSE_FILES    colon-separated compose files   (default docker-compose.yml:docker-compose.prod.yml)
#   DB_SERVICE       compose service name            (default postgres)
#
# Exit status is non-zero on any failure; an existing backup is never pruned unless a new
# backup was created AND verified in the same run.
set -euo pipefail
umask 077

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/persona}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
DB_SERVICE="${DB_SERVICE:-postgres}"
COMPOSE_FILES="${COMPOSE_FILES:-docker-compose.yml:docker-compose.prod.yml}"

log() { printf '%s backup: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

[[ "$RETENTION_DAYS" =~ ^[0-9]+$ && "$RETENTION_DAYS" -ge 1 ]] || die "RETENTION_DAYS must be a positive integer"
for tool in docker flock date find mktemp head; do
  command -v "$tool" >/dev/null 2>&1 || die "required tool not found: $tool"
done

cd "$REPO_ROOT"
compose=(docker compose)
IFS=':' read -r -a _files <<<"$COMPOSE_FILES"
for f in "${_files[@]}"; do compose+=(-f "$f"); done

mkdir -p -- "$BACKUP_DIR"
chmod 700 -- "$BACKUP_DIR" 2>/dev/null || true

# One backup at a time.
exec 9>"$BACKUP_DIR/.backup.lock"
flock -n 9 || die "another backup is already running"

"${compose[@]}" exec -T "$DB_SERVICE" sh -c 'pg_isready -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  || die "database is not reachable (is the '$DB_SERVICE' service running?)"

ts="$(date -u +%Y%m%dT%H%M%SZ)"
final="$BACKUP_DIR/persona-$ts.dump"
[[ ! -e "$final" ]] || die "backup file already exists: $final"

# Temporary file in the destination directory => same filesystem => atomic rename at the end.
tmp="$(mktemp "$BACKUP_DIR/.persona-$ts.XXXXXX.tmp")"
cleanup() { rm -f -- "$tmp"; }
trap cleanup EXIT
trap 'log "interrupted; removing partial backup"; exit 130' INT TERM

log "starting pg_dump -> $final"
"${compose[@]}" exec -T "$DB_SERVICE" \
  sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' >"$tmp" \
  || die "pg_dump failed; no backup was written and no old backups were pruned"

[[ -s "$tmp" ]] || die "backup file is empty"
[[ "$(head -c 5 -- "$tmp")" == "PGDMP" ]] || die "output is not a pg_dump custom-format archive"
"${compose[@]}" exec -T "$DB_SERVICE" pg_restore --list <"$tmp" >/dev/null \
  || die "pg_restore --list could not read the archive; backup discarded"

chmod 600 -- "$tmp"
mv -- "$tmp" "$final"
size="$(wc -c <"$final" | tr -d ' ')"
log "backup verified and stored: $(basename "$final") (${size} bytes)"

# Retention: only after a verified new backup. Only regular files whose names match our
# timestamped pattern are considered, and the backup just written is never removed.
cutoff="$(date -u -d "-${RETENTION_DAYS} days" +%s)"
pruned=0
while IFS= read -r -d '' old; do
  [[ "$old" != "$final" ]] || continue
  stamp="$(basename "$old")"; stamp="${stamp#persona-}"; stamp="${stamp%.dump}"
  iso="${stamp:0:4}-${stamp:4:2}-${stamp:6:2}T${stamp:9:2}:${stamp:11:2}:${stamp:13:2}Z"
  epoch="$(date -u -d "$iso" +%s 2>/dev/null)" || continue
  if (( epoch < cutoff )); then
    rm -f -- "$old"
    pruned=$((pruned + 1))
  fi
done < <(find "$BACKUP_DIR" -maxdepth 1 -type f \
  -name 'persona-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z.dump' -print0)
log "retention: removed ${pruned} backup(s) older than ${RETENTION_DAYS} days"
