# Panch Bhattmewara Samaj (`moc-community`) Constitution

## Core Principles

### I. The Server Is the Only Truth (NON-NEGOTIABLE)

The PostgreSQL database on the home server is the only place where data counts. Every user write (match
scores, judge rubric sheets, walk-ins, lineups, schedule taps and profile edits) MUST be sent to the
server at once, and a screen MUST NOT say "saved" before the server has confirmed it. A write that gets
no answer MAY be repeated for a moment with the same idempotency id; after that it MUST be shown as not
saved, and it MUST NOT wait on the device or be sent later by itself. What the user typed SHOULD stay on
the open page so that it can be saved again. The server MUST enforce idempotency, permissions and
business rules for every write, keep a monotonic integer `version` and a `field_updated_at` map on
mutable domain entities, and refuse a score, result, lineup or profile edit that would replace a value
changed since the person saw it. Device clocks MUST NOT decide between writes. Changes that an earlier
version of the app left on a device MUST still be accepted and MUST NOT be dropped, even at sign-out or
when a session expires.

*Rationale:* During the event everybody works online on the same data. A score that only one phone knows
misleads scorers, admins and spectators.

### II. Privacy by Default & Scoped RBAC (NON-NEGOTIABLE)

Published event pages at `community.malayonlineclasses.in` MUST expose only published schedules,
brackets, standings, leaderboards, and participant display names, avatars, village/unit locality
context, and age-group context.
Phone numbers, email addresses, home addresses, dates of birth, approximate ages, father's/husband's
names, and districts MUST NEVER appear on public pages. `MemberProfile.directory_opt_in` MUST default to `false`; even when a member opts into
the authenticated Community Directory, `address` and `date_of_birth` MUST remain visible solely
to the member themselves and Admins. Authorization MUST be driven exclusively by
`RoleAssignment` (`ADMIN`, `EVENT_ADMIN`, `MATCH_SCORER`, `JOURNALIST`,
`TRUSTED_WRITER`, `TEAM_MANAGER`, `MEMBER`) with optional festival, module or team scope and an optional begin and end (`EVENT_ADMIN` MUST always have an end); Django `is_staff` and `is_superuser` flags MUST NOT be set manually outside role
synchronization. Marks of judges MUST NOT be taken or shown. Admin-defined member details MUST each carry a visibility (public, members, staff), and
phone, email, address and date of birth MUST stay never public whatever the settings. Uploaded
photos MUST have their location data removed; albums MUST be members-only unless an Admin makes them
public, and members-only photos MUST be served only after a permission check. The photo of a news post is public unless its
writer or an Admin keeps it for members (ADR 0027). Only photos that an Admin, an event admin or a journalist took or chose
MAY stand on the front page. Photos of
the participants of stage programmes MAY be public at once (ADR 0026); each MUST have a signed-in person
behind it, be hidden by the first report until an admin decides, and be deletable by the participant.

*Rationale:* Community events celebrate public results while protecting families', children's,
and elders' personal contact information by default.

### III. Template-Driven Extensibility

Sports/games and cultural events MUST be modeled through reusable `ActivityModule` templates
(`SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`, `JUDGE_RUBRIC`, and
`PARTICIPATION`) using JSONB `template_config`, validated `score_payload`, and `criterion_scores`.
Admins MUST be able to create new games, cultural categories, and custom rubrics directly from
the UI without code changes or database migrations. The activity library, groups (age and gender),
event types, bracket templates and member details MUST be data managed from the site; the code
MUST NOT name any game, programme, group, event or the samaj itself (starter lists are data that
can be deleted; a CI check enforces this). Categories MUST support hybrid fixture
formats (`MANUAL`, `KNOCKOUT` with BYE handling and auto-advance, and `ROUND_ROBIN` with
auto-calculated standings), plus a system-managed `is_casual_bucket` festival for standalone
casual matches.

*Rationale:* Core community activities (Carrom, Chess, Badminton, Table Tennis, Cricket, Singing,
Poetry, Speech) share structured patterns; template-driven design avoids brittle per-game forks.

### IV. Dual-Experience Responsive Web + Installable Mobile PWA

A single Next.js (App Router, TypeScript, Tailwind CSS) codebase MUST deliver both a full
desktop/laptop web experience (`≥ 1024px`: wide horizontal knockout trees, multi-column tables,
side-by-side admin/conflict diff viewers) and an installable, touch-first mobile PWA (`< 768px`:
bottom tab bar, round-by-round swipeable brackets, large `+`/`-` touch scorecards, installable via `Serwist` and
`manifest.webmanifest`). Everyone MUST see it at once when there is no connection, or when an unsent or
refused change is left on the device; nothing is shown when all is well.
Distribution MUST remain a zero-store-fee web/PWA experience without native App Store binaries.

*Rationale:* Organizers and spectators need rich desktop views while courtside scorers and
backstage judges need fast, installable mobile controls.

### V. Inclusive Participation & Bilingual Parity (`en` / `hi`)

Organizers and Scorers MUST be able to register walk-in participants who lack accounts or
smartphones as Guest profiles (`is_guest_profile = true`) with a short
unique `claim_code` so past matches, teams, and awards transfer seamlessly if the participant
later signs up and claims or merges the profile. All UI labels, navigation, templates, and
system messages MUST provide English (`en`, default routes `/...`) and Hindi (`hi`, `/hi/...`)
translations via `next-intl`, while user-entered names, festival titles, and remarks MUST render
verbatim as typed. Every screen MUST be easy for members who are not computer people: plain words
(no technical terms), one job per screen with step-by-step helpers for longer jobs, touch targets
of at least 48 px, body text of at least 16 px, cards instead of tables on phones, confirmation
before deleting, and a share action wherever content is worth sharing.

*Rationale:* Children, elders, and Hindi-first community members must participate on equal
footing with smartphone-native members.

### VI. Isolated Coexistence & Typed API Contracts

`moc-community` MUST operate as an independent repository and deployment on the shared home
server alongside `malay-online-classes`, using its own PostgreSQL database (`community_db`, reached
over the network with SSL), its own compose project and Docker network (never `shared_data_net`),
its own Redis for the cache only, media in the server's HDD folder, and non-conflicting local
development ports (Caddy on `localhost:8090`). The Django + DRF backend MUST publish an OpenAPI schema via
`drf-spectacular` from which `packages/api-client` (TypeScript) is generated; frontend code MUST
consume typed API contracts rather than ad-hoc untyped fetches. Authentication MUST reuse
`django-allauth` as an OpenID Connect client of `malayonlineclasses.in` (one shared Malay Online
Classes account, scopes `openid`, `email`, `profile`); Google and the email code live on the main
site, and this site MUST NOT handle a Google key, a password or an email code.

*Rationale:* Strict isolation ensures community event releases never disrupt `malayonlineclasses.in`,
while generated API clients eliminate frontend/backend schema drift.

## Technical Stack & Operational Constraints

- **Monorepo Layout:** `apps/api` (Django + DRF + `django-allauth` + `drf-spectacular`,
  managed with `uv`; no Celery worker in production), `apps/web` (Next.js App Router + TypeScript + Tailwind CSS + `next-intl` +
  `Dexie.js` + `Serwist`), `packages/api-client` (generated TypeScript client), `infra/docker`
  (Compose + Caddy), `docs/`, `specs/`, and `justfile`.
- **Infrastructure & Secrets:** Production secrets MUST reside solely on the server
  (`/etc/home-cloud/apps/community/secrets.env`, rendered into `/etc/moc-community/prod.env`) and
  MUST NEVER be committed to Git. `community_db` and the community media folder MUST be included
  in automated nightly server backups.
- **Explicit v1 Out-of-Scope Boundaries:** No ball-by-ball live Cricket streaming or real-time
  video broadcasting; no online payment gateways or paid ticketing; no automated PDF certificate
  generation in v1; no native iOS/Android App Store binaries.

## Development Workflow & Quality Gates

- **Vertical Slice Delivery:** Implementation MUST proceed in vertical slices (slices per
  `docs/07-slice-roadmap.md`). Each slice MUST deliver a working, tested vertical cut across API,
  Web, and Mobile PWA before starting the next slice.
- **Spec-Driven Planning:** Each slice or major feature MUST be specified and planned via Spec
  Kit (`/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`) and
  verified against this Constitution before implementation.
- **Verification Gates:** Every slice MUST pass `just ci` (linting, typechecks, unit/integration
  tests) before completion. Privacy-sensitive changes MUST include automated tests confirming
  private fields never leak publicly or in the opt-in directory. Pages that
  save MUST be verified with a lost connection, a lost answer, and a repeated send.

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
  live in `docs/00-vision.md` through `docs/10-community-solution-plan.md`.

- **Amendments:** 2.0.0 (2026-12-19, spec 007): principle VI signs members in only through the
  main site's shared account instead of the site's own Google Sign-In and email OTP (owner's choice,
  2026-12-18). Migration: the Google provider, `EmailOTPCode` and the OTP endpoints are removed; no
  member data existed.

- **Amendments:** 2.1.0 (2026-12-19, plan 10, spec 015; owner's approval 2026-12-19): II adds the
  roles `MEMBER_MANAGER`, `EDITOR` and `TEAM_MANAGER` (team scope), member-detail visibility and photo
  privacy; III makes the activity library, groups, event types, bracket templates and member details
  site-managed data with no names in code; IV shows the sync indicator to staff always and to others
  only when something is pending or offline; V adds the ease-of-use rules; VI and the stack section
  are corrected to the home server as built in spec 008 (own network, SSL database, HDD media, no
  Celery, secrets path). Migration: specs 010–019 implement the new roles and data; the fixed names
  are removed in spec 015.

- **Amendments:** 2.2.0 (2026-12-20, spec 023; owner's choice Q3: A): II permits optional
  `village_unit` locality context alongside participant display names, avatars, and age-group
  context on published event pages so families can tell same-name participants apart across
  villages/units; phone numbers, email addresses, home addresses, dates of birth, approximate ages,
  father's/husband's names, and districts MUST stay strictly non-public. Migration: `MemberProfile`
  adds optional `village_unit`, `father_or_spouse_name`, `district`, and `approx_age`.

- **Amendments:** 2.3.0 (2026-12-23, spec 054, ADR 0016; owner's approval 2026-12-23): II adds the roles
  `EVENT_ADMIN` (one event, preparation until the evening after it) and `MATCH_STARTER`, and lets a
  role begin and end by time. Rationale: three trusted people run the event while the owner stays the
  only site admin, and no right may outlive its work. Migration: accounts 0012 adds the times; roles
  given before have no end and stay as they are.

- **Amendments:** 3.0.0 (2026-12-24, spec 059, ADR 0022; owner's decision 2026-12-24): I is redefined from
  offline-first to "the server is the only truth"; IV drops the offline app shell and shows the
  connection only when something is wrong; V and the verification gates follow. Rationale: during the
  event everybody works online on the PostgreSQL database of the home server. Migration: step one stops
  all waiting on the device and removes kept pages and answers; changes left by older versions are still
  sent. Step two, after the event of January 2027, moves the remaining writes from `sync/push` to their
  own addresses and deletes the queue and the device database. Until then `Dexie.js` stays in the stack.

- **Amendments:** 3.1.0 (2026-12-24, spec 060; owner's approval 2026-12-24): II drops the role `EDITOR`. News is
  written by journalists and approved by event admins, Organizers and Admins. Migration: accounts 0018 writes
  each such role into the change history and removes it; accounts and all other roles stay.

- **Amendments:** 3.2.0 (2026-12-24, spec 061, ADR 0023; owner's decision 2026-12-24): II drops the roles `ORGANIZER`,
  `JUDGE` and `MEMBER_MANAGER`, and lists the roles as they are now (`SCORER` became `MATCH_SCORER` with ADR 0021).
  Admins do the work of organizers and member managers; Admins and event admins type in the marks that judges
  write on paper. "Organizer" elsewhere in this document means an Admin. Migration: accounts 0019 writes each such
  role into the change history and removes it; accounts and all other roles stay.

- **Amendments:** 3.3.0 (2026-12-24, spec 062, ADR 0024; owner's decision 2026-12-24): II drops the roles `MATCH_STARTER` and
  `STAGE` and the marks of judges. Event admins start matches; a scorer starts the one that an admin gave them, also a
  stage programme. Migration: accounts 0020 writes each such role into the change history and removes it; accounts, points
  of volunteers and all other roles stay. Stored marks stay in the database until after the event of January 2027.

- **Amendments:** 3.4.0 (2026-12-24, spec 064, ADR 0026; owner's decision 2026-12-24): II lets everybody see
  the photos of participants of stage programmes, and signed-in people add them without an approval. News and
  albums stay members-only unless an Admin opens them. Migration: none; there were no such photos.

- **Amendments:** 3.5.0 (2026-12-25, spec 075, ADR 0027; owner's decision 2026-12-25): II lets everybody see the photos of
  new news unless the writer or an Admin keeps them for members, and names who chooses the photos of the front page.
  Albums stay members-only. Migration: none; news from before keeps its setting.

**Version**: 3.5.0 | **Ratified**: 2026-12-18 | **Last Amended**: 2026-12-25
