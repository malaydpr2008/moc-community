set shell := ["powershell.exe", "-NoProfile", "-Command"]

# Bootstrap isolated community_db & role on shared_data_net
db-bootstrap:
    .\infra\docker\scripts\bootstrap-db.ps1

# Promote or create an initial global ADMIN via RoleAssignment
promote-admin email:
    docker compose -f infra/docker/compose.dev.yml exec -T api uv run python manage.py promote_admin {{email}}

# Start local dev stack (Caddy on :8090, Mailpit on :8026)
dev-up:
    docker compose -f infra/docker/compose.dev.yml up --build -d

# Stop local dev stack
dev-down:
    docker compose -f infra/docker/compose.dev.yml down

# Export OpenAPI schema from Django API and regenerate packages/api-client
api-schema:
    Push-Location apps/api; $env:DJANGO_SETTINGS_MODULE="config.settings.test"; uv run python manage.py spectacular --file ../../packages/api-client/schema.yaml; $code = $LASTEXITCODE; Pop-Location; if ($code -ne 0) { exit $code }
    pnpm --filter @moc-community/api-client generate

# Query local health check endpoint
health:
    Invoke-RestMethod -Uri "http://localhost:8090/api/v1/health/" | ConvertTo-Json -Depth 4

# Backend lint & tests
ci-api:
    Push-Location apps/api; uv run ruff check .; if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }; uv run ruff format --check .; if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }; uv run pytest; $code = $LASTEXITCODE; Pop-Location; exit $code

# Frontend i18n parity, lint, typecheck, and production PWA build
ci-web:
    pnpm --filter @moc-community/api-client typecheck
    pnpm --filter web check:i18n
    pnpm --filter web lint
    pnpm --filter web typecheck
    pnpm --filter web build

# Full automated CI quality gate (FR-012)
ci: ci-api api-schema ci-web

# Validate production Docker Compose syntax using prod.env.example
prod-config:
    $env:MOC_COMMUNITY_ENV_FILE = "./prod.env.example"; docker compose -f infra/docker/compose.prod.yml config -q; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; Write-Host "compose.prod.yml validated cleanly."

# Run standalone local backup of community_db & moc_community_media
backup-local:
    .\infra\docker\scripts\backup.ps1 -BackupDir .\tmp-backups
