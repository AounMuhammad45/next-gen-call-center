#!/usr/bin/env bash
set -euo pipefail

# NEXTGEN DIALER - PostgreSQL & Recordings Backup Script
BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP="$(date -u +%Y%m%d_%H%M%S)"
mkdir -p "${BACKUP_DIR}"

if [ -f .env ]; then
  set -a; source .env; set +a
fi

PG_USER="${POSTGRES_USER:-nextgen}"
PG_DB="${POSTGRES_DB:-nextgen_dialer}"
DUMP_FILE="${BACKUP_DIR}/nextgen_db_${TIMESTAMP}.sql.gz"

echo "[1/2] Backing up PostgreSQL database '${PG_DB}'..."
docker compose exec -T postgres pg_dump -U "${PG_USER}" -d "${PG_DB}" --clean --if-exists | gzip > "${DUMP_FILE}"
echo "Database backup saved to ${DUMP_FILE}"

echo "[2/2] Backing up call recordings volume (if present)..."
REC_FILE="${BACKUP_DIR}/nextgen_recordings_${TIMESTAMP}.tar.gz"
docker compose exec -T backend tar -czf - -C /var/spool/nextgen recordings 2>/dev/null > "${REC_FILE}" || true
echo "Backup complete."
