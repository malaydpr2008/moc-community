#!/usr/bin/env bash
# Standalone backup for Panch Bhattmewara Samaj (moc-community).
# Backs up ONLY community_db and moc_community_media without touching malay_online_classes.

set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/backups/moc-community}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-postgres}"
POSTGRES_DB="${POSTGRES_DB:-community_db}"
POSTGRES_USER="${POSTGRES_USER:-moc_community}"
MEDIA_VOLUME="${MEDIA_VOLUME:-moc_community_media}"
TIMESTAMP="$(date -u +%Y%m%d-%H%M%S)"

DB_ARCHIVE="${BACKUP_DIR}/community_db-${TIMESTAMP}.dump"
MEDIA_ARCHIVE="${BACKUP_DIR}/moc_community_media-${TIMESTAMP}.tar.gz"

mkdir -p "${BACKUP_DIR}"

echo "[moc-community backup] Dumping PostgreSQL database '${POSTGRES_DB}' from '${POSTGRES_CONTAINER}'..."
docker exec -i "${POSTGRES_CONTAINER}" \
  pg_dump --username="${POSTGRES_USER}" --dbname="${POSTGRES_DB}" --format=custom --no-owner --no-privileges \
  > "${DB_ARCHIVE}"

if [[ ! -s "${DB_ARCHIVE}" ]]; then
  echo "ERROR: Database archive '${DB_ARCHIVE}' is empty." >&2
  rm -f "${DB_ARCHIVE}"
  exit 1
fi

echo "[moc-community backup] Verifying database dump integrity..."
docker exec -i "${POSTGRES_CONTAINER}" pg_restore --list < "${DB_ARCHIVE}" >/dev/null

echo "[moc-community backup] Archiving Docker volume '${MEDIA_VOLUME}'..."
docker run --rm \
  -v "${MEDIA_VOLUME}:/source:ro" \
  -v "${BACKUP_DIR}:/backup" \
  alpine:3.20 \
  tar -czf "/backup/$(basename "${MEDIA_ARCHIVE}")" -C /source .

if [[ ! -s "${MEDIA_ARCHIVE}" ]]; then
  echo "ERROR: Media archive '${MEDIA_ARCHIVE}' is empty." >&2
  rm -f "${MEDIA_ARCHIVE}"
  exit 1
fi

echo "[moc-community backup] Verifying media archive integrity..."
tar -tzf "${MEDIA_ARCHIVE}" >/dev/null

echo "[moc-community backup] Pruning backups older than ${BACKUP_RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -maxdepth 1 -type f \( -name 'community_db-*.dump' -o -name 'moc_community_media-*.tar.gz' \) -mtime "+${BACKUP_RETENTION_DAYS}" -delete

echo "[moc-community backup] Completed successfully:"
echo "  DB:    ${DB_ARCHIVE}"
echo "  Media: ${MEDIA_ARCHIVE}"
