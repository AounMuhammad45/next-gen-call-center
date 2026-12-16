#!/usr/bin/env bash
set -euo pipefail

# NEXTGEN DIALER - PostgreSQL Restore Script
if [ $# -lt 1 ]; then
  echo "Usage: $0 <path-to-backup.sql.gz>"
  exit 1
fi

DUMP_FILE="$1"
if [ ! -f "${DUMP_FILE}" ]; then
  echo "Error: Backup file '${DUMP_FILE}' not found."
  exit 1
fi

if [ -f .env ]; then
  set -a; source .env; set +a
fi

PG_USER="${POSTGRES_USER:-nextgen}"
PG_DB="${POSTGRES_DB:-nextgen_dialer}"

echo "Restoring '${DUMP_FILE}' into PostgreSQL database '${PG_DB}'..."
gunzip -c "${DUMP_FILE}" | docker compose exec -T postgres psql -U "${PG_USER}" -d "${PG_DB}"
echo "Restore complete. Running Alembic migrations to ensure schema head..."
docker compose exec -T backend alembic upgrade head
echo "Database restore finished successfully."
