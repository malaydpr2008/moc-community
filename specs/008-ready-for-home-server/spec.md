# Feature Specification: Ready for the home server

**Feature Branch**: `008-ready-for-home-server`

**Created**: 2026-12-18

**Status**: Accepted by the owner 2026-12-18 ("you can commit and push changes and move ahead").

**Input**: owner, 2026-12-18: "its time to make it online", and: "we can share space with main website's vm since we
have no traffic at all."

**Overall plan**: `home-cloud/docs/10-community-and-shared-sign-in.md`. This is spec 3 of 4; the server side is
home-cloud slice S23 (`specs/023-host-community`).

## Why

The repo was written for the old Windows PC and for a Docker "database hub" that the server doesn't have. The home
server (Ubuntu 26.04) deploys a site only from a `main` commit that passed **GitHub's own CI** (home-cloud D21), runs
it with Docker inside the VM `apps` next to the website, and keeps every database in the host's PostgreSQL 17.

## What the repo does today (read 2026-12-18)

| Today | Problem on the server |
|---|---|
| No `.github/workflows` | The server has no CI result to read, so it can never deploy |
| `justfile` runs `powershell.exe`; scripts are `.ps1`; docs use `z:\` paths | Nothing runs on Linux, in CI or on the server |
| `compose.prod.yml` joins the external network `shared_data_net` and expects hosts `postgres` and `redis` there | That network and those hosts don't exist; the database is the host's PostgreSQL over an encrypted connection |
| Redis is used for the cache only (`django-redis`); no Redis service in the production stack | Needs its own small Redis or none |
| Caddy publishes `127.0.0.1:8091` for "the host proxy" | The server's public entrance is a Cloudflare Tunnel connector inside the VM, not a host proxy |
| No memory caps on any service | The VM is shared with the website, which must always come first |
| Media in the Docker volume `moc_community_media` | The server keeps media on its HDD folder, in the nightly and off-site backups |
| Docs describe a Celery worker; the production stack has none | Emails (sign-in codes) are sent directly; after spec 007 the site sends no sign-in email at all |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every change is checked by GitHub's CI (Priority: P1)

Every pull request and every push to `main` runs the full check on GitHub-hosted Ubuntu runners: back-end lint,
format and tests; the OpenAPI schema and the generated client in step; front-end translations, lint, types and the
production build; and the production images build.

**Why this priority**: the server deploys only a `main` commit whose CI passed; without CI the site can't go live.

**Independent Test**: open a pull request with a deliberately failing test: CI fails; fix it: CI passes; merge: the
push run on `main` passes with every job.

**Acceptance Scenarios**:

1. **Given** a pull request, **When** it is opened or updated, **Then** CI runs every job and shows pass or fail.
2. **Given** a commit that changes the API without regenerating the client, **When** CI runs, **Then** it fails on the
   schema check.
3. **Given** a push to `main`, **When** CI passes, **Then** the job names are stable, so the server can list them
   (home-cloud `infra/gate/repos.json`).

---

### User Story 2 - Everything runs on Linux (Priority: P1)

Every `just` recipe works on Linux (CI, the server, a Linux laptop); PowerShell scripts and Windows paths are gone
or replaced.

**Why this priority**: CI and the server are Linux.

**Independent Test**: on a clean Ubuntu machine with Docker, git, `just`, `uv` and `pnpm`, `just ci` passes.

**Acceptance Scenarios**:

1. **Given** a clean Ubuntu machine, **When** `just ci` runs, **Then** it passes with the same checks CI runs.
2. **Given** the docs, **When** a reader follows them, **Then** no step names Windows, PowerShell or `z:\`.

---

### User Story 3 - A production stack that fits the server (Priority: P1)

The production stack runs inside the VM `apps` next to the website without touching it: its own compose project
name, its own network, memory caps, its own small Redis, the host's PostgreSQL over an encrypted connection, media
on a folder the server provides, no port published on the VM, and reachable by the website's tunnel connector on a
shared network that the server names.

**Why this priority**: it is what the server deploys.

**Independent Test**: with a throw-away env file, `just prod-config` validates the stack; the server's S23 deploys it
into the VM and its health check passes.

**Acceptance Scenarios**:

1. **Given** the server's env file, **When** the stack starts, **Then** the API connects to `community_db` on the host
   with SSL required, and the health endpoint reports the database and the cache as ok.
2. **Given** the website's stack is running, **When** the community stack starts, stops or is rebuilt, **Then** no
   website container restarts or changes.
3. **Given** a service exceeds its memory cap, **When** the VM is under pressure, **Then** only that community
   service is restarted.
4. **Given** a deploy, **When** the server runs the stack's recipes (build, migrate, up, health), **Then** each exits 0
   on success and non-zero on failure, without asking questions.

### Edge Cases

- The database is not reachable at start: the API's health check fails and the server's deploy returns to the
  previous version (S23); the stack never creates a database of its own.
- The media folder is missing: the API refuses to start with a clear message instead of writing inside the container.
- The Redis container restarts: the cache is empty, nothing else is lost (no data is kept there).
- A build on CI or the server needs no secrets: every `NEXT_PUBLIC_*` value is public.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A GitHub Actions workflow MUST run on every pull request and every push to `main`, on GitHub-hosted
  Ubuntu runners only (never a self-hosted runner), with stable job names.
- **FR-002**: CI MUST run what `just ci` runs today (ruff check and format, pytest, schema export and client
  generation with a no-change check, i18n parity, ESLint, type checks, the production web build) plus a build of
  both production images; tests that need PostgreSQL get a PostgreSQL 17 service in CI.
- **FR-003**: The `justfile` MUST use a POSIX shell; the `.ps1` scripts MUST be replaced by shell scripts or removed
  where the server does the job (database bootstrap and backups belong to the server, S23).
- **FR-004**: The production stack MUST have its own compose project name, distinct from the website's `moc-prod`.
- **FR-005**: The production stack MUST NOT join `shared_data_net`; the database address, port, name, role, password
  and SSL mode MUST come from the env file, and production MUST require SSL to the database.
- **FR-006**: The production stack MUST include its own Redis for the cache only, with no persistence and a memory
  limit.
- **FR-007**: Every service MUST have a memory cap; together at most about 1.5 GiB (starting values, adjusted after
  S23 measures a busy hour).
- **FR-008**: The router MUST NOT publish a port on the VM; it MUST join an external Docker network whose name comes
  from the env file, so the server's tunnel connector can reach it.
- **FR-009**: Media MUST be stored in a folder mounted from the server (path from the env file), not a named volume.
- **FR-010**: The repo MUST offer non-interactive production recipes the server calls: build images for a tag,
  migrate, start or refresh the stack, and a health check, each with exit code 0 on success.
- **FR-011**: The docs (`README.md`, `docs/01`, `docs/08`, `docs/runbooks/production-deployment.md`) MUST describe the
  home server as it is (S23), and remove the Celery worker and `shared_data_net` text.
- **FR-012**: `.env.example` and `infra/docker/prod.env.example` MUST list every variable the stack reads, with no real
  secret.

## Success Criteria *(mandatory)*

- **SC-001**: The push run on `main` passes every job on GitHub-hosted runners.
- **SC-002**: `just ci` passes on a clean Ubuntu machine.
- **SC-003**: The production stack starts in the VM `apps` with the server's env file, its health check passes, and
  the website's containers keep their start times.
- **SC-004**: The community stack uses under 1.5 GiB of memory at rest (measured by the server, S23).

## Assumptions

- Spec 007 (sign-in through the main site) may land before or after this spec; the env templates follow whichever is
  merged (the Google keys go when 007 lands).
- The server decides the network name, media path and env file location (S23); this repo only reads them.
- One production web worker setup (3 gunicorn workers) is enough for "no traffic"; S23 measures it.
