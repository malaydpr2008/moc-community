# Tasks: Auth, Member Profiles, Guest Profiles & Privacy (Slice 01)

**Input**: Design documents from `/specs/002-auth-profiles-privacy/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/accounts-api.openapi.yaml`, `quickstart.md`

**Tests**: Automated privacy, RBAC, OTP, and Guest claim/merge tests (`pytest`) are explicitly required by `SC-002`, `SC-003`, `SC-004`, and `SC-006`.

**Organization**: Tasks are grouped by user story (`US1`–`US5`) so each increment is independently implementable and testable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`–`[US5]`) — applied only to user story phases
- Every task includes exact repository file paths

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Install Slice 01 dependencies, media serving config, and `shadcn/ui` form primitives

- [X] T001 Add `django-allauth[socialaccount]` and `Pillow` dependencies in `apps/api/pyproject.toml` and sync `uv` lockfile
- [X] T002 [P] Add `shadcn/ui` form primitives (`input`, `label`, `textarea`, `switch`) in `apps/web/src/components/ui/input.tsx`, `apps/web/src/components/ui/label.tsx`, `apps/web/src/components/ui/textarea.tsx`, and `apps/web/src/components/ui/switch.tsx`
- [X] T003 [P] Add Google OAuth and Mailpit SMTP environment variables (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `EMAIL_HOST`, `EMAIL_PORT`, `DEFAULT_FROM_EMAIL`) to `.env.example`
- [X] T004 [P] Add `/media/*` proxy routing and `moc_community_media` Docker volume in `infra/docker/Caddyfile.dev` and `infra/docker/compose.dev.yml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core `accounts` data models, migrations, `django-allauth` settings, role permission classes, and frontend `AuthProvider` that MUST complete before user stories begin

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T005 Create `accounts` Django app with UUIDv4 `User` (`USERNAME_FIELD="email"`, case-insensitive unique), `MemberProfile` (`directory_opt_in=False`, `is_guest_profile=False`, nullable unique `claim_code`, `version=1`, `field_updated_at={}`, E.164 phone validator, DOB-derived `age_group`), `RoleAssignment` (`ADMIN|ORGANIZER|SCORER|JUDGE|MEMBER`, nullable `scope_festival_id`/`scope_module_id`), and `EmailOTPCode` (`10`-min TTL, `attempts <= 5`, `is_used`) in `apps/api/accounts/__init__.py`, `apps/api/accounts/apps.py`, `apps/api/accounts/models.py`, and `apps/api/accounts/admin.py`
- [X] T006 Configure `AUTH_USER_MODEL = "accounts.User"`, `django-allauth` (Google `openid`/`email`/`profile` scopes), `SessionAuthentication` + CSRF, Mailpit SMTP, and `MEDIA_ROOT`/`MEDIA_URL` in `apps/api/config/settings/base.py`, `apps/api/config/settings/dev.py`, and `apps/api/config/settings/test.py`
- [X] T007 Generate initial Django migrations for `accounts` in `apps/api/accounts/migrations/0001_initial.py`
- [X] T008 [P] Implement role-based DRF permission classes (`IsAuthenticatedMember`, `IsGlobalAdmin`, `IsAdminOrOrganizer`, `IsScorerOrAbove`) reading exclusively from `RoleAssignment` in `apps/api/accounts/permissions.py`
- [X] T009 [P] Wire `/accounts/` (`allauth.urls`) and `/api/v1/` `accounts.urls` (plus dev media serving) in `apps/api/config/urls.py` and `apps/api/accounts/urls.py`
- [X] T010 [P] Add CSRF-aware browser fetch helper (`getCsrfToken`, `apiFetch`) in `packages/api-client/src/index.ts`
- [X] T011 Implement frontend `AuthProvider` context (`session`, `isLoading`, `refreshSession`, `logout`, `hasWorkspaceAccess`) and wrap children inside `apps/web/src/components/domain/auth-provider.tsx` and `apps/web/src/app/[locale]/layout.tsx`

**Checkpoint**: Foundation ready — user stories `US1`–`US5` can now be implemented

---

## Phase 3: User Story 1 - Member Sign-In & Sign-Up with Google or Email 6-Digit Code (Priority: P1) 🎯 MVP

**Goal**: Enable passwordless Email 6-digit OTP login (via Mailpit in dev), one-tap Google Sign-In (`django-allauth`), automatic `MemberProfile` creation on first login, session introspection, and Sign-Out in `en` and `hi`.

**Independent Test**: Request an Email OTP for a new email, inspect Mailpit, verify the 6-digit code, confirm session & auto-created `MemberProfile` (`directory_opt_in=false`), sign out, and confirm protected routes redirect to `/auth/login`.

### Tests for User Story 1 ⚠️

- [X] T012 [P] [US1] Write automated tests for OTP request, single-use verify, 10-minute expiry, resend rate-limit (`429`), max 5 attempts, auto `MemberProfile` creation, and logout in `apps/api/accounts/tests/test_auth_otp.py`

### Implementation for User Story 1

- [X] T013 [US1] Implement `accounts/services/otp.py` (6-digit numeric generation, SHA-256 hashing, prior-code invalidation, 60s Redis resend throttle, 10-min TTL, max 5 failed tries, Mailpit/SMTP email dispatch, and user/profile get-or-create) in `apps/api/accounts/services/otp.py`
- [X] T014 [P] [US1] Implement `django-allauth` social account adapter ensuring Google Sign-In auto-creates a linked `MemberProfile` (`directory_opt_in=False`) and redirects to `/me` in `apps/api/accounts/adapters.py`
- [X] T015 [US1] Implement auth serializers and views (`GET /api/v1/auth/session/`, `POST /api/v1/auth/otp/request/`, `POST /api/v1/auth/otp/verify/`, `POST /api/v1/auth/logout/`) in `apps/api/accounts/serializers.py`, `apps/api/accounts/views.py`, and `apps/api/accounts/urls.py`
- [X] T016 [P] [US1] Add English & Hindi translations for Sign-In (Google CTA, Email OTP request/verify, error states, Sign-Out) in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T017 [US1] Build bilingual `/auth/login` page supporting "Continue with Google" and 2-step Email 6-digit OTP form with `?next=` return-path handling in `apps/web/src/app/[locale]/auth/login/page.tsx`
- [X] T018 [US1] Add Sign In link (when logged out) and quick Sign Out / Profile entry to `apps/web/src/components/domain/app-shell.tsx`

**Checkpoint**: User Story 1 works end-to-end (MVP authentication complete)

---

## Phase 4: User Story 2 - Member Profile Management & Privacy-by-Default Controls (Priority: P1)

**Goal**: Let signed-in members edit all profile fields (`full_name`, `phone`, `avatar`, `date_of_birth`, auto-derived `age_group`, `gender`, `address`, `work_occupation`, `skills_interests`, `preferred_language`, `directory_opt_in` defaulting to `false`) with clear privacy lock indicators and avatar uploads (`≤ 2 MB`).

**Independent Test**: Sign in, verify `directory_opt_in` is OFF, fill in DOB/Phone/Address/Skills/Work, upload a PNG avatar, save, reload, and verify all fields and auto-derived `age_group` persist.

### Tests for User Story 2 ⚠️

- [X] T019 [P] [US2] Write automated tests for `GET/PATCH /api/v1/me/` (default `directory_opt_in=False`, DOB → `age_group` derivation, E.164 phone validation, `version`/`field_updated_at` updates) and `POST /api/v1/me/avatar/` (`≤ 2 MB` JPEG/PNG/WebP enforcement) in `apps/api/accounts/tests/test_profile_privacy.py`

### Implementation for User Story 2

- [X] T020 [US2] Implement `SelfMemberProfileSerializer`, `AvatarUploadSerializer` (`Pillow` validation, JPEG/PNG/WebP `≤ 2 MB`), `MyProfileView` (`GET/PATCH /api/v1/me/`), and `MyAvatarUploadView` (`POST /api/v1/me/avatar/`) in `apps/api/accounts/serializers.py`, `apps/api/accounts/views.py`, and `apps/api/accounts/urls.py`
- [X] T021 [P] [US2] Create `PrivacyNoticeBanner` component clearly highlighting default-OFF directory privacy and always-private fields (`address`, `date_of_birth`, `email`) in `apps/web/src/components/domain/privacy-notice-banner.tsx`
- [X] T022 [P] [US2] Add English & Hindi translations for Profile Editor fields, age groups, gender options, privacy lock badges, and validation hints in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T023 [US2] Replace Slice 00 `/me` placeholder with the full bilingual Profile Editor (avatar upload, privacy lock badges, `directory_opt_in` switch, link to `/me/claim-profile`, and Sign Out button, redirecting unauthenticated users to `/auth/login?next=/me`) in `apps/web/src/app/[locale]/me/page.tsx`

**Checkpoint**: User Stories 1 and 2 work end-to-end

---

## Phase 5: User Story 3 - Opt-In Community Directory & Field-Level Privacy Enforcement (Priority: P1)

**Goal**: Provide an authenticated, searchable Community Directory (`/directory`) exposing ONLY `directory_opt_in=True, is_guest_profile=False` members and strictly ONLY `full_name`, `avatar_url`, `age_group`, `skills_interests`, `work_occupation`, and `phone` — guaranteeing 0% leakage of `email`, `address`, or `date_of_birth`.

**Independent Test**: Verify unauthenticated `/api/v1/directory/` returns `403`, non-opted-in and guest profiles never appear, opted-in members appear in search by name/work/skill, and `email`/`address`/`date_of_birth` keys are completely absent from JSON responses.

### Tests for User Story 3 ⚠️

- [X] T024 [P] [US3] Add automated privacy leakage tests (unauthenticated `403`, `directory_opt_in=False` excluded, `is_guest_profile=True` excluded, exact allowed-field assertion confirming `email`/`address`/`date_of_birth`/`claim_code` are absent, instant removal when toggled OFF) in `apps/api/accounts/tests/test_profile_privacy.py`

### Implementation for User Story 3

- [X] T025 [US3] Implement strict `DirectoryMemberSerializer` and `DirectoryListView` (`GET /api/v1/directory/?q=` filtering `directory_opt_in=True, is_guest_profile=False` across `full_name`, `work_occupation`, and `skills_interests`) in `apps/api/accounts/serializers.py`, `apps/api/accounts/views.py`, and `apps/api/accounts/urls.py`
- [X] T026 [P] [US3] Add English & Hindi translations for Community Directory search, empty state, and opt-in CTA in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T027 [US3] Replace Slice 00 `/directory` placeholder with the authenticated, searchable Opt-In Community Directory (redirecting unauthenticated visitors to `/auth/login?next=/directory`) in `apps/web/src/app/[locale]/directory/page.tsx`

**Checkpoint**: Privacy-by-default directory is verified with 0% PII leakage

---

## Phase 6: User Story 4 - Scoped Role Assignments & Role-Gated Workspace Access (Priority: P2)

**Goal**: Let global Admins assign/revoke scoped `RoleAssignment`s with automatic `is_staff`/`is_superuser` synchronization, last-Admin protection, operator-only `promote-admin <email>` bootstrap, and dynamic `Workspace` navigation visible only to elevated roles (`ADMIN`, `ORGANIZER`, `SCORER`, `JUDGE`).

**Independent Test**: Bootstrap Admin via `just promote-admin`, verify `Workspace` nav appears for Admin and stays hidden for regular Members, assign/revoke `Organizer` role, verify unauthorized requests return `403`, and verify revoking the last global `ADMIN` is rejected.

### Tests for User Story 4 ⚠️

- [X] T028 [P] [US4] Write automated RBAC & role lifecycle tests (unauthorized `403` for Member/public, grant/revoke syncing `is_staff`/`is_superuser`, last-global-Admin protection, and `promote_admin` command) in `apps/api/accounts/tests/test_roles_rbac.py`

### Implementation for User Story 4

- [X] T029 [US4] Implement `accounts/services/roles.py` (`assign_role`, `revoke_role`, `sync_django_admin_flags`, last-global-Admin guard, and `has_workspace_access`) in `apps/api/accounts/services/roles.py`
- [X] T030 [P] [US4] Implement `promote_admin` Django management command (`python manage.py promote_admin <email>`) and add `promote-admin` recipe in `apps/api/accounts/management/commands/promote_admin.py` and `justfile`
- [X] T031 [US4] Implement `AdminMemberProfileSerializer`, `RoleAssignmentSerializer`, `AdminMemberListView` (`GET /api/v1/admin/members/?q=&kind=`), `AdminRoleAssignView` (`POST /api/v1/admin/roles/`), and `AdminRoleRevokeView` (`DELETE /api/v1/admin/roles/{id}/`) in `apps/api/accounts/serializers.py`, `apps/api/accounts/views.py`, and `apps/api/accounts/urls.py`
- [X] T032 [US4] Update `AppShell` to dynamically reveal `Workspace` (`/work`) in Desktop top bar and Mobile navigation ONLY when `auth.hasWorkspaceAccess` is `true` in `apps/web/src/components/domain/app-shell.tsx`
- [X] T033 [P] [US4] Add English & Hindi translations for Workspace nav, `/work`, and `/work/members` role management in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T034 [US4] Build role-gated Workspace hub (`/work`) and Admin/Organizer Member & Role Manager (`/work/members`) in `apps/web/src/app/[locale]/work/page.tsx` and `apps/web/src/app/[locale]/work/members/page.tsx`

**Checkpoint**: Scoped RBAC and dynamic Workspace navigation work end-to-end

---

## Phase 7: User Story 5 - Guest / Offline Walk-In Profiles & Claim Code Linking (Priority: P2)

**Goal**: Enable Admins, Organizers, and Scorers to create Guest walk-in profiles (`is_guest_profile=True`, auto-generated unique `MOC-XXXX` `claim_code`), allow signed-up members to self-claim via `/me/claim-profile`, and allow Admins to merge unclaimed Guests into existing Member accounts atomically.

**Independent Test**: Create a Guest as a Scorer (confirming Scorer cannot view other members' `address`/`date_of_birth`), redeem the `claim_code` as a newly signed-up user on `/me/claim-profile`, confirm missing fields merged and duplicate Guest retired, and confirm reusing the `claim_code` returns `400`.

### Tests for User Story 5 ⚠️

- [X] T035 [P] [US5] Write automated tests for Guest creation (`MOC-XXXX` uniqueness, Scorer non-PII response), self-claim atomic merge & single-use invalidation, Admin merge preserving non-empty account fields, and invalid/already-claimed code rejection in `apps/api/accounts/tests/test_guests_claim.py`

### Implementation for User Story 5

- [X] T036 [US5] Implement `accounts/services/guests.py` (`generate_claim_code`, `create_guest_profile`, `claim_guest_profile`, and atomic `merge_guest_into_profile` copying missing fields, transferring `RoleAssignment`s, invalidating `claim_code`, bumping `version`, and deleting retired Guest) in `apps/api/accounts/services/guests.py`
- [X] T037 [US5] Implement `ScorerGuestSerializer`, `GuestCreateSerializer`, `ClaimCodeSerializer`, `GuestMergeSerializer`, `GuestListCreateView` (`GET/POST /api/v1/guests/`), `ClaimGuestProfileView` (`POST /api/v1/me/claim-profile/`), and `AdminMergeGuestView` (`POST /api/v1/admin/guests/{id}/merge/`) in `apps/api/accounts/serializers.py`, `apps/api/accounts/views.py`, and `apps/api/accounts/urls.py`
- [X] T038 [P] [US5] Add English & Hindi translations for Guest creation, Claim Code badges, `/me/claim-profile`, and Admin merge modal in `apps/web/messages/en.json` and `apps/web/messages/hi.json`
- [X] T039 [US5] Build bilingual `/me/claim-profile` page for redeeming a Guest Claim Code into the signed-up user's profile in `apps/web/src/app/[locale]/me/claim-profile/page.tsx`
- [X] T040 [US5] Add Walk-In Guest creation form (available to Admin/Organizer/Scorer) and Admin Guest-to-Member merge action into `apps/web/src/app/[locale]/work/members/page.tsx`

**Checkpoint**: All 5 Slice 01 user stories work independently and end-to-end

---

## Phase 8: Polish & Cross-Cutting Verification

**Purpose**: Regenerate OpenAPI client, run full `just ci`, and verify live Docker stack end-to-end

- [X] T041 Run `just api-schema` (also runnable incrementally after each story's backend views in `T015`, `T020`, `T025`, `T031`, `T037`) to verify `packages/api-client/schema.yaml` and `packages/api-client/src/schema.d.ts` cover all Slice 01 endpoints with zero drift
- [X] T042 Run full `just ci` (`ruff`, `pytest` including privacy/RBAC/OTP/Guest suites, `api-client typecheck`, `check:i18n`, `eslint`, `tsc --noEmit`, `next build`) and confirm exit code `0`
- [X] T043 Reset the empty Slice 00 dev `community_db` (drop/recreate on central `postgres` so custom UUID `accounts.User` migrates cleanly without `InconsistentMigrationHistory`), rebuild/restart Docker stack (`just dev-up`), run `just db-bootstrap` (applying `accounts` migrations), bootstrap initial Admin via `just promote-admin`, and verify live `/auth/login`, `/me`, `/directory`, and `/work/members` per `specs/002-auth-profiles-privacy/quickstart.md`
- [X] T044 [P] Update root `README.md` status note to reflect Slice 01 completion in `README.md`

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → **Phases 3–7 (`US1`–`US5`)** → **Phase 8 (Polish & CI)**.
- Within Phases 3–7, `US1` (Auth) is the MVP foundation for interactive browser testing of `US2`–`US5`, while backend test suites (`T012`, `T019`, `T024`, `T028`, `T035`) can be written and run independently per story.
- **MVP Scope**: Phases 1–3 (`US1` — Google + Email 6-digit OTP Auth) + Phase 4 (`US2` — Profile & Privacy Default) + Phase 5 (`US3` — Opt-In Directory).

---

## Phase 9: Convergence

**Purpose**: Close remaining partial UI gaps identified by `/speckit-converge` against Slice 01 spec

- [X] T045 Render the `preferred_language` (`en` / `hi`) selector input in `apps/web/src/app/[locale]/me/page.tsx` so signed-in members can update their preferred language from the Profile Editor per `FR-004` (partial)
- [X] T046 Render the optional `gender` selector input in the Walk-In Guest creation form in `apps/web/src/app/[locale]/work/members/page.tsx` per `FR-011` / `US5/AC1` (partial)
