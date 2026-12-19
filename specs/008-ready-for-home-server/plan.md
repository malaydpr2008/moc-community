# Implementation Plan: Ready for the home server

**Branch**: `008-ready-for-home-server` | **Spec**: [spec.md](spec.md)

> **Written after the build (2026-12-19).** The work was built and merged on 2026-12-18 (PR #2, merge `2a68ea2`)
> without its plan, tasks and validation files. This plan records the design as built, taken from that merge, so the
> spec folder is complete. Nothing here changes the code.

## Summary

Make the community site deployable on the home server next to the main website: GitHub CI on every change, Linux
tooling instead of PowerShell, and a production stack that is isolated, capped and reached only through the main
site's tunnel connector. The server side (database, backups, deploys, tunnel hostname) is home-cloud slice S23.

## Technical Context

**Language/Version**: Python 3.12 (`uv`) for `apps/api`; TypeScript + Node 22 (`pnpm`) for `apps/web`; bash.

**Primary Dependencies**: Django 5.2, DRF, drf-spectacular; Next.js App Router; Docker Compose; GitHub Actions.

**Storage**: the host's PostgreSQL 17 (`community_db`, SSL required); media on the HDD folder the server mounts;
Redis for the cache only, no persistence.

**Testing**: pytest (sqlite settings), ruff, schema and client no-change check, i18n parity, eslint, tsc,
`next build`, production image builds (CI job `Images`).

**Target Platform**: VM `apps` on the home server, compose project `moc-community-prod`.

**Constraints**: GitHub-hosted runners only (never self-hosted); no port published on the VM; memory caps on every
service (FR-007); no secret in git.

## Constitution Check

| Principle | Result |
|---|---|
| Vertical slices, tested | ✅ CI runs the whole check on every PR and push |
| Privacy and secrets | ✅ secrets only in the server's env file; `prod.env.example` lists names without values |
| Offline-first | ✅ unchanged |
| Simplicity | ✅ no Celery worker in production (none was needed); backups and database setup left to the server |

## Design as built

| Area | Decision | Where |
|---|---|---|
| CI | One workflow, jobs `API`, `Web`, `Contract`, `Images`, stable names for the server's deploy check | `.github/workflows/ci.yml` |
| Linux tooling | `justfile` in bash; `.ps1` scripts removed; backup/restore/bootstrap scripts removed (the server does them, S23) | `justfile`, `scripts/` |
| Isolation | Own project name `moc-community-prod`; not on `shared_data_net`; database settings from the env file, `POSTGRES_SSLMODE=require` in production | `infra/docker/compose.prod.yml`, `config/settings/prod.py` |
| Memory | Caps: redis 64 MiB, api 640 MiB, web 512 MiB, caddy 128 MiB (1.31 GiB in all) | `compose.prod.yml` |
| Network | No published port; the router joins the external network `${EDGE_NETWORK}` for the main site's `cloudflared` | `compose.prod.yml` |
| Media | Bind mount of `${COMMUNITY_MEDIA_DIR}` (HDD); start fails if it is not set | `compose.prod.yml` |
| Server recipes | `prod-config`, `build-prod`, `setup-site`; `migration_state` tells the server whether a rollback is safe; `scripts/prod/guard-host.sh`, `tag.sh` | `justfile`, `core/management/commands/migration_state.py` |
| Docs | Home server as it is; Celery and `shared_data_net` text removed | `README.md`, `docs/01`, `docs/08`, `docs/runbooks/production-deployment.md` |
