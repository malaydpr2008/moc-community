#!/usr/bin/env bash
# Standalone restore for Panch Bhattmewara Samaj (moc-community).
# Restores ONLY community_db and moc_community_media; requires explicit --confirm flag.

set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/backups/moc-community}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-postgres}"
POSTGRES_DB="${POSTGRES_DB:-community_db}"
POSTGRES_USER="${POSTGRES_USER:-moc_community}"
MEDIA_VOLUME="${MEDIA_VOLUME:-moc_community_media}"

TIMESTAMP=""
CONFIRM="false"

for arg in "$@"; do
  case "$arg" in
    --confirm)
      CONFIRM="true"
      ;;
    --*)
      echo "ERROR: Unknown option '${arg}'. Usage: $0 <YYYYMMDD-HHMMSS> --confirm" >&2
      exit 2
      ;;
    *)
      TIMESTAMP="$arg"
      ;;
  esac
done

if [[ -z "${TIMESTAMP}" || "${CONFIRM}" != "true" ]]; then
  echo "ERROR: Refusing to overwrite live data without timestamp and --confirm." >&2
  echo "Usage: $0 <YYYYMMDD-HHMMSS> --confirm" >&2
  exit 2
fi

DB_ARCHIVE="${BACKUP_DIR}/community_db-${TIMESTAMP}.dump"
MEDIA_ARCHIVE="${BACKUP_DIR}/moc_community_media-${TIMESTAMP}.tar.gz"

if [[ ! -s "${DB_ARCHIVE}" ]]; then
  echo "ERROR: Database archive not found or empty: ${DB_ARCHIVE}" >&2
  exit 1
fi
if [[ ! -s "${MEDIA_ARCHIVE}" ]]; then
  echo "ERROR: Media archive not found or empty: ${MEDIA_ARCHIVE}" >&2
  exit 1
fi

echo "[moc-community restore] Verifying archives before restore..."
docker exec -i "${POSTGRES_CONTAINER}" pg_restore --list < "${DB_ARCHIVE}" >/dev/null
tar -tzf "${MEDIA_ARCHIVE}" >/dev/null

echo "[moc-community restore] Restoring PostgreSQL database '${POSTGRES_DB}'..."
docker exec -i "${POSTGRES_CONTAINER}" \
  pg_restore --username="${POSTGRES_USER}" --dbname="${POSTGRES_DB}" --clean --if-exists --no-owner --no-privileges \
  < "${DB_ARCHIVE}"

echo "[moc-community restore] Restoring Docker volume '${MEDIA_VOLUME}'..."
docker run --rm \
  -v "${MEDIA_VOLUME}:/target" \
  -v "${BACKUP_DIR}:/backup:ro" \
  alpine:3.20 \
  sh -c "rm -rf /target/* && tar -xzf /backup/$(basename "${MEDIA_ARCHIVE}") -C /target"

echo "[moc-community restore] Restore of '${TIMESTAMP}' completed successfully."
