# moc-community recipes (spec 008). Bash everywhere: Linux, CI, the home server; on Windows, Git Bash.
set shell := ["bash", "-euo", "pipefail", "-c"]
set windows-shell := ["C:/Program Files/Git/bin/bash.exe", "-euo", "pipefail", "-c"]

dc_dev := "docker compose -f infra/docker/compose.dev.yml"
prod_env := env_var_or_default("MOC_COMMUNITY_ENV_FILE", "/etc/moc-community/prod.env")
dc_prod := "docker compose -p moc-community-prod -f infra/docker/compose.prod.yml --env-file " + prod_env

# ---- development (own PostgreSQL 17 + Redis in the dev stack; site at http://localhost:8090) ----

# Start the local dev stack (Caddy :8090, Mailpit :8026)
dev-up:
    {{dc_dev}} up --build -d

# Stop the local dev stack
dev-down:
    {{dc_dev}} down

# Apply migrations in the dev stack
migrate:
    {{dc_dev}} exec -T api uv run python manage.py migrate --noinput

# Make the demo event with made-up people (dev stack); run again for a new one
seed:
    {{dc_dev}} exec -T api uv run python manage.py seed_demo

# Promote or create an initial global ADMIN (dev stack)
promote-admin email:
    {{dc_dev}} exec -T api uv run python manage.py promote_admin {{email}}

# Query the local health endpoint
health:
    curl -fsS http://localhost:8090/api/v1/health/

# ---- checks (the same as GitHub CI) ----

# Export the OpenAPI schema and regenerate packages/api-client
api-schema:
    bash scripts/api-schema.sh

# Start the PostgreSQL of the server tests (127.0.0.1:55432, in memory; Docker must be running)
test-db:
    docker compose -f infra/docker/compose.test.yml up -d --wait

# Stop it
test-db-down:
    docker compose -f infra/docker/compose.test.yml down

# Back end: lint, format, migrations complete, tests
ci-api: test-db
    cd apps/api && uv run ruff check . && uv run ruff format --check . && DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py makemigrations --check --dry-run && uv run pytest

# Front end: client types, i18n parity, lint, types, production build
ci-web:
    pnpm --filter @moc-community/api-client typecheck
    pnpm --filter web check:i18n
    pnpm --filter web lint
    pnpm --filter web typecheck
    pnpm --filter web test
    pnpm --filter web build

# Everything CI checks except the image builds
ci: names ci-api api-schema ci-web
    git diff --exit-code -- packages/api-client

# Validate the production compose file with the example env
prod-config:
    mkdir -p /tmp/moc-community-media && MOC_COMMUNITY_ENV_FILE="$PWD/infra/docker/prod.env.example" MOC_TAG=check COMMUNITY_MEDIA_DIR=/tmp/moc-community-media docker compose -f infra/docker/compose.prod.yml --env-file infra/docker/prod.env.example config -q && echo "compose.prod.yml is valid"

# ---- production (the home server only; called by `hc-apps --stack community`) ----

# Build the images for HEAD and tag them with the next date tag (prints the tag last)
build-prod:
    @bash scripts/prod/guard-host.sh
    MOC_TAG=$(git rev-parse HEAD) {{dc_prod}} build api web
    @bash scripts/prod/tag.sh $(git rev-parse HEAD)

# Apply migrations with the given tag (after the server's pre-deploy backup)
migrate-prod tag:
    @bash scripts/prod/guard-host.sh
    MOC_TAG={{tag}} {{dc_prod}} run --rm --no-deps api python manage.py migrate --noinput

# Start (or update to) the given tag and wait until every service is healthy
up-prod tag:
    @bash scripts/prod/guard-host.sh
    MOC_TAG={{tag}} {{dc_prod}} up -d --wait --remove-orphans
    MOC_TAG={{tag}} {{dc_prod}} ps

# Go back to an earlier tag; refused if its images are gone or the database is ahead of it
rollback tag:
    @bash scripts/prod/guard-host.sh
    for image in moc-community-api moc-community-web; do docker image inspect "$image:{{tag}}" >/dev/null 2>&1 || { echo "rollback: $image:{{tag}} not found" >&2; exit 1; }; done
    MOC_TAG={{tag}} {{dc_prod}} run --rm --no-deps api python manage.py migration_state --check-runnable
    just up-prod {{tag}}

# After every deploy: nothing to seed yet (kept so the server calls every stack the same way)
setup-site:
    @bash scripts/prod/guard-host.sh
    @echo "setup-site: nothing to do"

# No samaj names written in the code (spec 015 FR-011)
names:
    bash scripts/check-fixed-names.sh
