#!/usr/bin/env bash
# Export the OpenAPI schema from Django and regenerate packages/api-client (CI job "Contract" checks the result).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
(cd "$root/apps/api" && DJANGO_SETTINGS_MODULE=config.settings.test \
  uv run python manage.py spectacular --file ../../packages/api-client/schema.yaml)
pnpm --dir "$root" --filter @moc-community/api-client generate
