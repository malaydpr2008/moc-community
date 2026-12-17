# Implementation Plan: Auth, Member Profiles, Guest Profiles & Privacy (Slice 01)

**Branch**: `002-auth-profiles-privacy` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-auth-profiles-privacy/spec.md`

## Summary

Implement community authentication (Google Sign-In via `django-allauth` + passwordless Email 6-digit OTP via Mailpit/Brevo), custom UUID `User`, `MemberProfile` (with privacy-by-default `directory_opt_in = false`, DOB-derived `age_group`, avatar uploads, and sync-ready `version`/`field_updated_at`), strict per-audience serializers enforcing 0% PII leakage in `/directory`, scoped `RoleAssignment` (`ADMIN`, `ORGANIZER`, `SCORER`, `JUDGE`, `MEMBER`) with operator-only `promote-admin` bootstrap and last-Admin protection, and atomic Guest profile creation, self-claim (`/me/claim-profile`), and Admin merge (`/work/members`). Regenerate `packages/api-client` from `drf-spectacular` and deliver bilingual (`en`/`hi`), Light/Dark, responsive Web + Mobile PWA screens.

## Technical Context

**Language/Version**: Python 3.12+ (`uv`) for `apps/api`; TypeScript 5.x + Node.js 20+ (`pnpm`) for `apps/web` and `packages/api-client`.

**Primary Dependencies**:
- Backend (`apps/api`): Django 5.2, DRF, `drf-spectacular`, `django-allauth[socialaccount]` (Google OAuth), `Pillow` (avatar validation), `django-redis`, `psycopg[binary]`, `pytest-django`, `ruff`.
- Frontend (`apps/web`): Next.js 15 App Router, React 19, Tailwind CSS, `shadcn/ui` (adding `input`, `label`, `textarea`, `select`, `switch`, `avatar`, `dialog`), `lucide-react`, `next-intl`, `next-themes`, `@moc-community/api-client`.
- Infra: Caddy (`/api/*`, `/accounts/*`, `/media/*` → `api`), Mailpit (`mailpit:1025` SMTP, `127.0.0.1:8026` UI), Docker volume `moc_community_media`.

**Storage**: Isolated PostgreSQL `community_db` on `shared_data_net` (`accounts_user`, `accounts_memberprofile`, `accounts_roleassignment`, `accounts_emailotpcode`, plus `django-allauth` social tables); Redis DB `/2` for OTP resend throttling; Docker volume `moc_community_media` for avatar uploads.

**Testing**: `pytest` + `pytest-django` (OTP request/verify/expiry/throttle, Google adapter auto-profile creation, strict privacy & zero-leakage tests for public & `/directory`, RBAC + last-Admin protection, Guest creation/self-claim/Admin-merge atomicity), `ruff`, OpenAPI drift/client generation, `check:i18n` parity, `eslint`, `tsc --noEmit`, and `next build` under `just ci`.

**Target Platform**: Responsive Desktop Web (`≥ 1024px`) & Installable Mobile PWA (`< 768px`) backed by Docker Compose on `http://localhost:8090` (dev) and `https://community.malayonlineclasses.in` (prod).

**Project Type**: Full-stack monorepo (`apps/api`, `apps/web`, `packages/api-client`, `infra/docker`).

**Performance Goals**: Auth/profile/directory API responses `< 200ms` p95; onboarding completion `< 2 min`; Guest creation `< 30s`.

**Constraints**: Same-origin `HttpOnly` session cookies + CSRF; 0% PII leakage (`SC-002`); 100% unauthorized RBAC rejection (`SC-004`); avatar uploads `≤ 2 MB` (JPEG/PNG/WebP); `en`/`hi` 100% key parity; `≥ 44×44px` mobile touch targets.

**Scale/Scope**: Slice 01 — `accounts` Django app (4 models, 2 domain services, 1 management command, 13 REST endpoints + `django-allauth` Google callback), regenerated `packages/api-client`, and 5 new/upgraded bilingual UI routes (`/auth/login`, `/me`, `/me/claim-profile`, `/directory`, `/work/members`) + dynamic role-gated `Workspace` nav in `AppShell`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design Status | Post-Design Status | Verification Notes |
|---|---|---|---|
| **I. Offline-First & Conflict-Audited Sync** | PASS | PASS | All Slice 01 models use UUIDv4 PKs; `MemberProfile` includes `version` and `field_updated_at` so Slice 02's Dexie/Sync engine plugs in with zero schema changes. |
| **II. Privacy by Default & Scoped RBAC** | PASS | PASS | `directory_opt_in` defaults to `False`; 4 separate audience serializers physically prevent `email`/`address`/`date_of_birth` leakage; `RoleAssignment` is the sole authority with synced `is_staff`/`is_superuser` and last-Admin guard. |
| **III. Template-Driven Extensibility** | PASS | PASS | `RoleAssignment` stores nullable `scope_festival_id` and `scope_module_id` ready for Slice 03–04 modules. |
| **IV. Dual-Experience Responsive Web + Mobile PWA** | PASS | PASS | All Slice 01 screens work across Desktop Web (`≥ 1024px`) and Mobile PWA (`< 768px`) with `≥ 44×44px` touch targets and dynamic `Workspace` nav. |
| **V. Inclusive Participation & Bilingual Parity (`en`/`hi`)** | PASS | PASS | Walk-in Guest profiles (`is_guest_profile=True`, `MOC-XXXX` claim code) + atomic claim/merge + 100% `en.json`/`hi.json` key parity. |
| **VI. Isolated Coexistence & Typed API Contracts** | PASS | PASS | `community_db` + `moc_community_media` + Mailpit `8026`; `drf-spectacular` regenerates `packages/api-client`; `django-allauth` uses minimal `openid`/`email`/`profile` scopes. |

**Gate Result:** ALL PASS (zero violations).

## Project Structure

### Documentation (this feature)

```text
specs/002-auth-profiles-privacy/
├── plan.md                              # This file
├── research.md                          # Phase 0 decisions
├── data-model.md                        # Phase 1 entity schemas & invariants
├── quickstart.md                        # Phase 1 end-to-end validation guide
├── contracts/
│   └── accounts-api.openapi.yaml        # OpenAPI 3.1 contract for Slice 01 endpoints
├── checklists/
│   └── requirements.md                  # Spec quality checklist (16/16 pass)
└── tasks.md                             # Phase 2 output (/speckit-tasks)
```

### Source Code (additions & updates in repository root)

```text
apps/api/
├── config/
│   ├── settings/base.py                 # AUTH_USER_MODEL, django-allauth, MEDIA_ROOT, SMTP
│   └── urls.py                          # /accounts/, /api/v1/auth/*, /me/*, /directory/, /guests/, /admin/*
└── accounts/                            # New Django app for Slice 01
    ├── models.py                        # User, MemberProfile, RoleAssignment, EmailOTPCode
    ├── admin.py                         # Django Admin registrations
    ├── adapters.py                      # django-allauth social adapter (auto MemberProfile)
    ├── permissions.py                   # Role-based DRF permissions (Admin, Organizer, Scorer, Member)
    ├── serializers.py                   # DirectoryMember, SelfMemberProfile, AdminMemberProfile, ScorerGuest, OTP, Role
    ├── views.py                         # Auth, Profile, Avatar, Claim, Directory, Guests, Admin Members/Roles
    ├── urls.py
    ├── services/
    │   ├── otp.py                       # 6-digit OTP generation, hashing, email delivery, throttle, verify
    │   ├── roles.py                     # RoleAssignment grant/revoke, is_staff/is_superuser sync, last-Admin guard
    │   └── guests.py                    # MOC-XXXX code generator, atomic guest claim & Admin merge
    ├── management/commands/
    │   └── promote_admin.py             # Operator bootstrap: python manage.py promote_admin <email>
    └── tests/
        ├── test_auth_otp.py
        ├── test_profile_privacy.py
        ├── test_roles_rbac.py
        └── test_guests_claim.py

apps/web/src/
├── components/
│   ├── ui/                              # + input, label, textarea, switch, dialog
│   └── domain/
│       ├── auth-provider.tsx            # Session context + CSRF helper + refreshSession()
│       ├── app-shell.tsx                # Updated: dynamic Workspace nav (elevated roles) + Sign In / User menu
│       └── privacy-notice-banner.tsx    # Clear privacy-by-default lock indicator
└── app/[locale]/
    ├── auth/login/page.tsx              # Google Sign-In + Email 6-Digit OTP form
    ├── me/page.tsx                      # Full Profile Editor + Avatar upload + Privacy toggle + Sign Out
    ├── me/claim-profile/page.tsx        # Redeem Guest Claim Code form
    ├── directory/page.tsx               # Authenticated searchable Opt-In Directory
    └── work/
        ├── page.tsx                     # Role-gated Workspace overview (links to /work/members)
        └── members/page.tsx             # Admin/Organizer Member, Role & Guest Manager (Scorer guest create)

packages/api-client/
├── schema.yaml                          # Regenerated from apps/api
└── src/
    ├── schema.d.ts                      # Regenerated TypeScript types
    └── index.ts                         # Typed helpers + CSRF-aware client

infra/docker/
├── Caddyfile.dev                        # + handle /media/* -> api
└── compose.dev.yml                      # + moc_community_media volume
```

**Structure Decision**: Extends the existing Slice 00 monorepo cleanly by adding a cohesive `apps/api/accounts` Django app with dedicated `services/` (`otp.py`, `roles.py`, `guests.py`) and upgrading the Slice 00 placeholder routes (`/me`, `/directory`) plus adding `/auth/login`, `/me/claim-profile`, `/work`, and `/work/members` in `apps/web`.

## Complexity Tracking

No Constitution violations — table intentionally omitted.
