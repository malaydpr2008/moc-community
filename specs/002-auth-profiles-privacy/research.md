# Phase 0 Research & Technical Decisions: Slice 01 (Auth, Profiles, Guests & Privacy)

**Feature**: `002-auth-profiles-privacy`  
**Date**: 2026-12-18

---

## 1. Custom UUID `User` Model (`accounts.User`)

- **Decision**: Define `AUTH_USER_MODEL = "accounts.User"` using UUIDv4 primary key and case-insensitive unique `email` as `USERNAME_FIELD` (no username required).
- **Rationale**: Satisfies Constitution Principle I (all domain primary keys are client-generatable UUIDv4 values) and `docs/02-domain-model.md`. Because Slice 00 had zero user records in `community_db`, resetting and migrating `accounts` cleanly in Slice 01 avoids any legacy integer-PK migration debt.
- **Alternatives considered**:
  - Default Django integer `auth.User` — violates Constitution Principle I and complicates offline UUID references.

## 2. Authentication: Same-Origin Session Cookies + `django-allauth` Google + 6-Digit Email OTP

- **Decision**: Use Django's `HttpOnly`, `SameSite=Lax` session cookie + CSRF token across same-origin Caddy routing (`/api/*`, `/accounts/*`, `/*` on `localhost:8090` / `community.malayonlineclasses.in`).
  - **Google Sign-In**: `django-allauth` (`allauth.socialaccount.providers.google`) with `openid`, `email`, `profile` scopes only, redirecting back to `/me` (or `next` return path) and auto-creating `MemberProfile` via signal/adapter.
  - **Email 6-Digit OTP**: Dedicated DRF endpoints (`POST /api/v1/auth/otp/request/`, `POST /api/v1/auth/otp/verify/`) storing a SHA-256 hash of a 6-digit numeric code in `EmailOTPCode` (`10`-minute TTL, single-use, invalidates prior codes on reissue, 60-second resend throttle via Redis cache, max 5 failed verify attempts). Sends email through Mailpit (`mailpit:1025`, UI `127.0.0.1:8026`) in dev and Brevo SMTP in prod.
  - **Session Bootstrap**: `GET /api/v1/auth/session/` returns `{authenticated, user, profile, roles, has_workspace_access}` and sets the CSRF cookie; `POST /api/v1/auth/logout/` terminates the session cleanly.
- **Rationale**: Same-origin `HttpOnly` cookies eliminate token-theft XSS vectors, work natively with `django-allauth`'s Google OAuth redirect flow, and reuse the exact auth pattern of `malay-online-classes`.
- **Alternatives considered**:
  - JWT stored in `localStorage` — vulnerable to XSS and requires custom token-bridge hacks with `django-allauth` OAuth redirects.

## 3. Strict Per-Audience Privacy Serializers

- **Decision**: Enforce field-level privacy at the DRF serializer + queryset boundary using three separate serializers (never a shared serializer with conditional hiding):
  1. `DirectoryMemberSerializer`: `id`, `full_name`, `avatar_url`, `age_group`, `skills_interests`, `work_occupation`, `phone` — queryset strictly filtered to `directory_opt_in=True, is_guest_profile=False`. Never includes `email`, `address`, `date_of_birth`, or `claim_code`.
  2. `SelfMemberProfileSerializer`: full member-editable fields (`full_name`, `phone`, `avatar_url`, `date_of_birth`, `age_group`, `gender`, `address`, `work_occupation`, `skills_interests`, `preferred_language`, `directory_opt_in`) + read-only `id`, `email`, `is_guest_profile`, `version`, `roles`.
  3. `AdminMemberProfileSerializer` (for `ADMIN`/`ORGANIZER` only): full member & guest fields including `address`, `date_of_birth`, `email`, `is_guest_profile`, `claim_code`, `roles`.
  4. `ScorerGuestSerializer` (for `SCORER` creating/viewing walk-in guests): `id`, `full_name`, `age_group`, `gender`, `is_guest_profile`, `claim_code` — zero `address`, `date_of_birth`, or other members' PII (`FR-014`).
- **Rationale**: Guarantees 0% PII leakage (`SC-002`) by construction—even if a view forgets to strip a field, the serializer physically cannot emit forbidden fields.
- **Alternatives considered**:
  - Single serializer dynamically popping fields in `to_representation` — error-prone and easy to accidentally leak fields during refactors.

## 4. Scoped `RoleAssignment` & Operator Admin Bootstrap

- **Decision**: Store all permissions in `accounts.RoleAssignment` (`ADMIN`, `ORGANIZER`, `SCORER`, `JUDGE`, `MEMBER`, optional UUID `scope_festival_id` and `scope_module_id`).
  - Centralize role mutations in `accounts/services/roles.py`, automatically synchronizing `User.is_staff` and `User.is_superuser` solely from global `ADMIN` (`scope_festival_id=None, scope_module_id=None`) assignments and raising `ValidationError` if removing the final global `ADMIN`.
  - Provide `python manage.py promote_admin <email>` and `just promote-admin <email>` (per Clarification 2026-12-18: operator command only).
- **Rationale**: Directly enforces Constitution Principle II, `FR-008`, and `FR-009`.
- **Alternatives considered**:
  - Django built-in `Group` permissions — lacks festival/module scoping and diverges from `docs/02-domain-model.md`.

## 5. Atomic Guest Creation, Self-Claim & Admin Merge

- **Decision**: Implement `accounts/services/guests.py`:
  - `create_guest_profile(...)`: generates unique `MOC-XXXX` code (uppercase Crockford-like charset excluding confusing `0/O/1/I`), sets `is_guest_profile=True`, `directory_opt_in=False`, `version=1`, and initializes `field_updated_at`.
  - `merge_guest_into_profile(guest, target)` inside `transaction.atomic()` with `select_for_update()`: copies non-empty fields from `guest` into `target` only where `target`'s field is blank/null, transfers any `RoleAssignment` rows (deduplicated), increments `target.version` + `field_updated_at`, clears `claim_code`, and deletes the retired `guest` row.
  - Both `POST /api/v1/me/claim-profile/` (self-claim by `claim_code`) and `POST /api/v1/admin/guests/{id}/merge/` (Admin merge into target member) call the exact same atomic service.
- **Rationale**: Enforces `FR-012` and `FR-013` (1 canonical `MemberProfile` per `User`, zero orphaned records, single-use `claim_code`).
- **Alternatives considered**:
  - Soft-deleting guests while keeping `claim_code` — risks accidental reuse or duplicate search results.

## 6. Avatar Uploads & Phone / Age-Group Validation

- **Decision**:
  - Add `Pillow` to `apps/api` to validate uploaded avatar images (`JPEG`, `PNG`, `WebP`, max `2 MB`), stored under `MEDIA_ROOT` (`/app/media`, mounted via Docker volume `moc_community_media`) and served via Caddy `/media/*`.
  - Validate optional `phone` against E.164 format (`^\+[1-9]\d{6,14}$`, normalizing common Indian 10-digit inputs if needed or prompting E.164 clearly).
  - Auto-derive `age_group` (`UNDER_12`, `UNDER_16`, `UNDER_19`, `OPEN`, `SENIOR_45_PLUS`) from `date_of_birth` when `age_group` is blank.
- **Rationale**: Matches `docs/02-domain-model.md` and `docs/08-ops-and-deployment.md`.
