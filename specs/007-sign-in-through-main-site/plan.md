# Implementation Plan: Sign in through the main site (one shared account)

**Branch**: `007-sign-in-through-main-site` | **Date**: 2026-12-19 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/007-sign-in-through-main-site/spec.md`

## Summary

The community site stops signing people in itself. It becomes an OpenID Connect client of `malayonlineclasses.in`
(allauth `openid_connect`, provider id `moc`). "Continue with Google" goes straight to Google through the main site
and "Continue with email" opens the main site's plain email screen; both return signed in, with a Member Profile made
on the first visit and linked by the account number (`sub`). Sign-out ends the community session and hands over to
the main site's sign-out question; a refresh-token check every 24 hours ends the session of a blocked or deleted
account. The site's own Google sign-in and email codes are removed. This also fixes the live fault: the old Google
button has no Google keys and fails.

## Technical Context

**Language/Version**: Python 3.12 (`uv`) for `apps/api`; TypeScript + Node 22 (`pnpm`) for `apps/web`.

**Primary Dependencies**: Django 5.2, DRF, drf-spectacular, `django-allauth[socialaccount]` 65.x (its
`openid_connect` provider; brings `requests` and `PyJWT`), Pillow; Next.js App Router, next-intl,
`@moc-community/api-client`. No new dependency.

**Storage**: `community_db`: allauth's `socialaccount_socialaccount` (the link, `uid` = `sub`), `socialapp` (none:
the app is in settings), `socialtoken` (access and refresh tokens); `accounts_emailotpcode` is dropped.

**Testing**: pytest + pytest-django with an HTTP stand-in for the provider (`oidc_stub.py`), ruff, OpenAPI client
regeneration, i18n parity, eslint, tsc, `next build` (`just ci`, GitHub CI).

**Target Platform**: `https://community.malayonlineclasses.in` (VM `apps`, compose `moc-community-prod`), dev
`http://localhost:8090`.

**Project Type**: web monorepo (`apps/api`, `apps/web`, `packages/api-client`, `infra/docker`).

**Performance Goals**: SC-002, already signed in on the main site → signed in here in < 3 s with no input (two
redirects and one server-to-server code exchange).

**Constraints**: no Google key, password or email code here (SC-005); offline scoring never waits for the main site
(FR-009); the client secret only in the server's secret files (FR-010).

**Scale/Scope**: one Django settings block, 3 API views (start, session payload, logout) and 1 middleware, an
adapter, 1 migration, the sign-in page, the sign-out step; the main site's `oidc_site` grants refresh tokens; a
home-cloud request for the registration and the secret.

## Constitution Check

| Principle | Status | Notes |
|---|---|---|
| I. Offline-first | PASS | The 24-hour check only runs when a request reaches the server, and never ends a session for a network error (R5). Dexie and the outbox are untouched |
| II. Privacy and scoped roles | PASS | Profiles are made by the same function with the same defaults; only empty fields are filled; roles and `promote-admin` unchanged; privacy tests keep running |
| III. Templates | n/a | |
| IV. One web codebase, PWA | PASS | Same page, two buttons; no native code |
| V. Bilingual | PASS | New texts in `en` and `hi`; the language goes to the main site as `ui_locales` |
| VI. Isolated coexistence | **AMENDED** | Own repo, deploy and database stay. The sentence on Google + email OTP changes to "allauth as an OpenID Connect client of malayonlineclasses.in" (constitution 2.0.0, R9), as the owner chose on 2026-12-18 |

Post-design re-check: unchanged.

## Project Structure

```text
specs/007-sign-in-through-main-site/
├── spec.md, research.md, plan.md, data-model.md, quickstart.md, tasks.md
├── contracts/sign-in.md
└── checklists/requirements.md

apps/api/
├── config/settings/base.py        # openid_connect app "moc", tokens stored, no Google, no OTP settings
├── config/urls.py                 # unchanged (allauth.urls)
├── accounts/adapters.py           # profile from claims, email copy, errors → /auth/login?error=…
├── accounts/oidc.py               # start URL, discovery check, logout URL, the 24-hour refresh check
├── accounts/middleware.py         # AccountCheckMiddleware
├── accounts/views.py, urls.py     # + AuthStartView; LogoutView answers a redirect; OTP views gone
├── accounts/models.py             # EmailOTPCode gone (migration 0002)
├── accounts/services/otp.py       # deleted
└── accounts/tests/oidc_stub.py, test_sign_in.py, test_account_check.py (test_auth_otp.py deleted)

apps/web/
├── src/app/[locale]/auth/login/page.tsx   # two buttons and the "not available" message
├── src/components/domain/auth-provider.tsx # logout follows the redirect
└── messages/en.json, hi.json

infra/docker/Caddyfile.prod, Caddyfile.dev  # CSP form-action: the main site, not Google
infra/docker/prod.env.example, .env.example  # MOC_OIDC_*; GOOGLE_* gone
.specify/memory/constitution.md              # 2.0.0
```

Main site (`malay-online-classes`): `accounts/management/commands/oidc_site.py` grants `refresh_token` too (test).
home-cloud: R35 (register `community`, the secret, the env template).

## Phases

1. Constitution 2.0.0; settings (provider, tokens, removals); migration dropping `EmailOTPCode`.
2. US1/US2: `oidc.py` start + adapter + stand-in tests (new member, returning member by `sub`, email copy, Google
   hint only for Google, unavailable provider).
3. US3: slice 01's tests keep passing (claim code, privacy, roles, `promote-admin`) with members made by the stand-in.
4. US4: logout redirect, 24-hour check middleware (ok, refused, unreachable).
5. Web: sign-in page, sign-out, texts; regenerate the client.
6. Main-site PR (refresh grant), home-cloud R35, deploy, live check (SC-001 on the owner's phone stays open for the owner).
