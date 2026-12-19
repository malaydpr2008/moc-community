# Tasks: Ready for the home server

> **Recorded after the build (2026-12-19)**: all tasks were done in PR #2 (merge `2a68ea2`, 2026-12-18); this list is
> taken from that merge so the spec folder is complete.

## Phase 1: CI (US1)

- [X] T001 [US1] `.github/workflows/ci.yml`: jobs `API` (ruff, migrations complete, pytest), `Web` (client types, i18n parity, lint, types, build), `Contract` (schema and client no-change), `Images` (both production images), GitHub-hosted only (FR-001, FR-002)
- [X] T002 [US1] `scripts/api-schema.sh` for the schema export used by CI and `just api-schema`

## Phase 2: Linux (US2)

- [X] T003 [US2] `justfile` in bash: `dev-up`, `dev-down`, `migrate`, `health`, `api-schema`, `ci-api`, `ci-web`, `ci` (FR-003)
- [X] T004 [US2] Remove `backup.ps1`, `bootstrap-db.ps1`, `restore.ps1`, `backup.sh`, `restore.sh` (the server backs up, S23)
- [X] T005 [US2] Self-contained dev stack in `infra/docker/compose.dev.yml`

## Phase 3: Production stack (US3)

- [X] T006 [US3] `compose.prod.yml`: project `moc-community-prod`, own Redis (cache only, no persistence), memory caps, no published port, external `${EDGE_NETWORK}`, media bind mount `${COMMUNITY_MEDIA_DIR}` (FR-004–FR-009)
- [X] T007 [US3] `config/settings/prod.py`: database from the env, SSL required; test `core/tests/test_prod_settings.py`
- [X] T008 [US3] `migration_state` command and test (`core/tests/test_migration_state.py`) for safe rollbacks
- [X] T009 [US3] Recipes `prod-config`, `build-prod`, `setup-site`; `scripts/prod/guard-host.sh`, `scripts/prod/tag.sh` (FR-010)
- [X] T010 [US3] `apps/api/Dockerfile.prod`: SSL mode for the build-time `collectstatic`

## Phase 4: Docs and env

- [X] T011 `.env.example`, `infra/docker/prod.env.example`: every variable, no secret (FR-012)
- [X] T012 `README.md`, `docs/01-architecture.md`, `docs/08-ops-and-deployment.md`, `docs/runbooks/production-deployment.md`, `docs/07-slice-roadmap.md` (FR-011)

## Phase 5: Check

- [X] T013 CI green on PR #2; merged; deployed by home-cloud S23
- [X] T014 `validation.md` (written 2026-12-19)
