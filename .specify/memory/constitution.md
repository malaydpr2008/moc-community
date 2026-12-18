# Panch Bhattmewara Samaj (`moc-community`) Constitution

## Core Principles

### I. Offline-First & Conflict-Audited Sync (NON-NEGOTIABLE)

Every user write (match scores, judge rubric sheets, walk-in registrations, and profile edits)
MUST succeed locally in IndexedDB (`Dexie.js`) first and enqueue an idempotent mutation into
`sync_outbox` before attempting network transmission. All domain primary keys MUST be
client-generatable UUIDv4 values so offline-created records never collide on sync. Every mutable
domain entity MUST maintain a monotonic integer `version` and a `field_updated_at` JSONB map.
`POST /api/v1/sync/push` MUST enforce idempotency via `SyncMutationLog`, verify server-side
permissions, apply field-level Last-Write-Wins on concurrent edits, and create a reviewable
`SyncConflict` record whenever `base_version < server.version` with overlapping fields. If an
auth session expires while offline, the app MUST prompt re-login while preserving `sync_outbox`
intact.

*Rationale:* Community grounds, halls, and schools frequently have zero or intermittent internet;
scorers and judges must never lose scores or be blocked by connectivity.

### II. Privacy by Default & Scoped RBAC (NON-NEGOTIABLE)

Published event pages at `community.malayonlineclasses.in` MUST expose only published schedules,
brackets, standings, leaderboards, and participant display names, avatars, and age-group context.
Phone numbers, email addresses, home addresses, and dates of birth MUST NEVER appear on public
pages. `MemberProfile.directory_opt_in` MUST default to `false`; even when a member opts into
the authenticated Community Directory, `address` and `date_of_birth` MUST remain visible solely
to the member themselves and Admins/Organizers. Authorization MUST be driven exclusively by
`RoleAssignment` (`ADMIN`, `ORGANIZER`, `SCORER`, `JUDGE`, `MEMBER`) with optional festival or
module scope; Django `is_staff` and `is_superuser` flags MUST NOT be set manually outside role
synchronization. Judges MUST only view and edit their own `JudgeScore` entries.

*Rationale:* Community events celebrate public results while protecting families', children's,
and elders' personal contact information by default.

### III. Template-Driven Extensibility

Sports/games and cultural events MUST be modeled through reusable `ActivityModule` templates
(`SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`, `JUDGE_RUBRIC`, and
`PARTICIPATION`) using JSONB `template_config`, validated `score_payload`, and `criterion_scores`.
Admins MUST be able to create new games, cultural categories, and custom rubrics directly from
the UI without code changes or database migrations. Categories MUST support hybrid fixture
formats (`MANUAL`, `KNOCKOUT` with BYE handling and auto-advance, and `ROUND_ROBIN` with
auto-calculated standings), plus a system-managed `is_casual_bucket` festival for standalone
casual matches.

*Rationale:* Core community activities (Carrom, Chess, Badminton, Table Tennis, Cricket, Singing,
Poetry, Speech) share structured patterns; template-driven design avoids brittle per-game forks.

### IV. Dual-Experience Responsive Web + Installable Mobile PWA

A single Next.js (App Router, TypeScript, Tailwind CSS) codebase MUST deliver both a full
desktop/laptop web experience (`≥ 1024px`: wide horizontal knockout trees, multi-column tables,
side-by-side admin/conflict diff viewers) and an installable, touch-first mobile PWA (`< 768px`:
bottom tab bar, round-by-round swipeable brackets, large `+`/`-` touch scorecards, offline app
shell via `Serwist`/Workbox and `manifest.webmanifest`). A persistent Sync Status indicator
(Synced, Pending `N`, Offline Mode, and Admin conflict badge) MUST remain visible across viewports.
Distribution MUST remain a zero-store-fee web/PWA experience without native App Store binaries.

*Rationale:* Organizers and spectators need rich desktop views while courtside scorers and
backstage judges need fast, installable, offline-capable mobile controls.

### V. Inclusive Participation & Bilingual Parity (`en` / `hi`)

Organizers and Scorers MUST be able to register walk-in participants who lack accounts or
smartphones as Guest/Offline profiles (`is_guest_profile = true`, offline-capable) with a short
unique `claim_code` so past matches, teams, and awards transfer seamlessly if the participant
later signs up and claims or merges the profile. All UI labels, navigation, templates, and
system messages MUST provide English (`en`, default routes `/...`) and Hindi (`hi`, `/hi/...`)
translations via `next-intl`, while user-entered names, festival titles, and remarks MUST render
verbatim as typed.

*Rationale:* Children, elders, and Hindi-first community members must participate on equal
footing with smartphone-native members.

### VI. Isolated Coexistence & Typed API Contracts

`moc-community` MUST operate as an independent repository and deployment on the shared home
server alongside `malay-online-classes`, using its own PostgreSQL database (`community_db`) and
role (`moc_community`) on `shared_data_net`, dedicated Redis DB indices, a dedicated media volume
(`moc_community_media`), and non-conflicting local development ports (Caddy on `localhost:8090`,
Mailpit on `127.0.0.1:8026`). The Django + DRF backend MUST publish an OpenAPI schema via
`drf-spectacular` from which `packages/api-client` (TypeScript) is generated; frontend code MUST
consume typed API contracts rather than ad-hoc untyped fetches. Authentication MUST reuse
`django-allauth` as an OpenID Connect client of `malayonlineclasses.in` (one shared Malay Online
Classes account, scopes `openid`, `email`, `profile`); Google and the email code live on the main
site, and this site MUST NOT handle a Google key, a password or an email code.

*Rationale:* Strict isolation ensures community event releases never disrupt `malayonlineclasses.in`,
while generated API clients eliminate frontend/backend schema drift.

## Technical Stack & Operational Constraints

- **Monorepo Layout:** `apps/api` (Django + DRF + `django-allauth` + `drf-spectacular` + Celery,
  managed with `uv`), `apps/web` (Next.js App Router + TypeScript + Tailwind CSS + `next-intl` +
  `Dexie.js` + `Serwist`), `packages/api-client` (generated TypeScript client), `infra/docker`
  (Compose + Caddy), `docs/`, `specs/`, and `justfile`.
- **Infrastructure & Secrets:** Production secrets MUST reside solely on the server at
  `/etc/moc-community/prod.env` and MUST NEVER be committed to Git. `community_db` and
  `moc_community_media` MUST be included in automated nightly server backups.
- **Explicit v1 Out-of-Scope Boundaries:** No ball-by-ball live Cricket streaming or real-time
  video broadcasting; no online payment gateways or paid ticketing; no automated PDF certificate
  generation in v1; no native iOS/Android App Store binaries.

## Development Workflow & Quality Gates

- **Vertical Slice Delivery:** Implementation MUST proceed in vertical slices (Slices 00–05 per
  `docs/07-slice-roadmap.md`). Each slice MUST deliver a working, tested vertical cut across API,
  Web, and Mobile PWA before starting the next slice.
- **Spec-Driven Planning:** Each slice or major feature MUST be specified and planned via Spec
  Kit (`/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`) and
  verified against this Constitution before implementation.
- **Verification Gates:** Every slice MUST pass `just ci` (linting, typechecks, unit/integration
  tests) before completion. Privacy-sensitive changes MUST include automated tests confirming
  private fields never leak publicly or in the opt-in directory. Offline-capable features MUST be
  verified across offline writes, page reload while offline, reconnect sync, and conflict logging.

## Governance

This Constitution supersedes ad-hoc conventions across `moc-community`. Every feature
specification, implementation plan, and pull request MUST verify compliance with all six Core
Principles; any intentional exception or added complexity MUST be explicitly justified in the
feature plan.

- **Amendment Procedure:** Proposed changes to principles or constraints MUST be documented in a
  dedicated amendment commit updating `.specify/memory/constitution.md` with clear rationale and
  any required migration steps for existing code or docs.
- **Versioning Policy:** Semantic versioning (`MAJOR.MINOR.PATCH`) applies to this document:
  `MAJOR` for backward-incompatible principle removals or redefinitions, `MINOR` for new
  principles/sections or material governance expansions, and `PATCH` for clarifications and
  non-semantic wording fixes.
- **Reference Documentation:** Detailed architectural, domain, sync, UI, roadmap, and ops specs
  live in `docs/00-vision.md` through `docs/08-ops-and-deployment.md`.

- **Amendments:** 2.0.0 (2026-12-19, spec 007): principle VI signs members in only through the
  main site's shared account instead of the site's own Google Sign-In and email OTP (owner's choice,
  2026-12-18). Migration: the Google provider, `EmailOTPCode` and the OTP endpoints are removed; no
  member data existed.

**Version**: 2.0.0 | **Ratified**: 2026-12-18 | **Last Amended**: 2026-12-19
