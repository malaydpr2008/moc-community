# Tasks · 007 sign in through the main site

Paths are from the repo root. [P] = can run in parallel.

## Phase 1: Setup and removals

- [ ] T001 Constitution 2.0.0 in `.specify/memory/constitution.md`: principle VI's authentication sentence (research R9), version line and amendment note
- [ ] T002 `apps/api/config/settings/base.py`: drop `allauth.socialaccount.providers.google` and `SOCIALACCOUNT_PROVIDERS["google"]`; add `allauth.socialaccount.providers.openid_connect` with the app `moc` from `MOC_OIDC_ISSUER`/`MOC_OIDC_CLIENT_ID`/`MOC_OIDC_CLIENT_SECRET`, PKCE, `SOCIALACCOUNT_STORE_TOKENS = True`, `SOCIALACCOUNT_EMAIL_AUTHENTICATION = False`, the middleware
- [ ] T003 Remove `EmailOTPCode` (`accounts/models.py`, admin), `accounts/services/otp.py`, the OTP views and URLs, `accounts/tests/test_auth_otp.py`; migration `0002_remove_emailotpcode`

## Phase 2: Foundation

- [ ] T004 `apps/api/accounts/oidc.py`: `provider_reachable()` (discovery, cached 1 h), `start_url(with_, next_, lang)`, `logout_url(lang)`, `safe_next(path)`
- [ ] T005 `AuthStartView` (`GET /api/v1/auth/start/`, OpenAPI schema) in `accounts/views.py`, URL in `accounts/urls.py`
- [ ] T006 `accounts/adapters.py`: `CommunitySocialAccountAdapter` makes the profile from the claims (empty fields only, photo copied once), copies the verified email on every sign-in, sends errors to `/{lang}/auth/login?error=…`; sets `moc_checked_at`
- [ ] T007 Remove Google from the CSP (`infra/docker/Caddyfile.prod`, `Caddyfile.dev`), add `https://malayonlineclasses.in` to `form-action`; `GOOGLE_*` out of `infra/docker/prod.env.example` and `.env.example`, `MOC_OIDC_*` in
- [ ] T008 [P] Stand-in provider for tests: `apps/api/accounts/tests/oidc_stub.py` (discovery, JWKS with a test key, token with a signed ID token, userinfo, picture; refresh answers ok / `invalid_grant` / unreachable)

## Phase 3: US1 + US2, Google and email (P1)

- [ ] T009 [US1] [US2] `accounts/tests/test_sign_in.py`: start with Google carries `provider=google` and `ui_locales`, email doesn't; a foreign `next` falls back to `/me`; unreachable provider → `/auth/login?error=unavailable`; a cancelled sign-in at the main site (US2-2) → `/auth/login?error=cancelled`, not signed in
- [ ] T010 [US1] [US2] `test_sign_in.py`: a new member through the stand-in gets a user, a `SocialAccount(moc, sub)` and a profile (privacy defaults, name, email, photo); signing in again finds the same user by `sub` even after the email changed; edited name kept; an email held by another user is not copied

## Phase 4: US3, everything from slice 01 keeps working (P1)

- [ ] T011 [US3] Slice 01's tests that signed in through OTP or Google use `force_login` or the stand-in
- [ ] T012 [US3] A claim-code merge and `promote-admin` for a member who signed in through the stand-in (`test_sign_in.py`); privacy and role tests pass unchanged

## Phase 5: US4, sign-out, blocked accounts, offline (P2)

- [ ] T013 [US4] `LogoutView` ends the session and answers `{"redirect": logout_url}`
- [ ] T014 [US4] `accounts/middleware.py` `AccountCheckMiddleware` (research R5)
- [ ] T015 [US4] `accounts/tests/test_account_check.py`: check due → ok keeps the session and stores the rotated token; `invalid_grant` ends it; unreachable keeps it and retries after 15 min; not due → no call; anonymous → no call
- [ ] T016 [US4] Web: `auth-provider.tsx` logout follows `redirect`; test in the logout view for the URL

## Phase 6: Web

- [ ] T017 `apps/web/src/app/[locale]/auth/login/page.tsx`: "Continue with Google" and "Continue with email" → `/api/v1/auth/start/…`; the `error` messages; no OTP form
- [ ] T018 `apps/web/messages/en.json`, `hi.json`: new texts, OTP texts gone; regenerate `packages/api-client` (`just api-schema`)

## Phase 7: Main site and server

- [ ] T019 home-cloud R35 (PR): the community env template gets `MOC_OIDC_ISSUER`, `MOC_OIDC_CLIENT_ID`, `MOC_OIDC_CLIENT_SECRET=@secret`; `GOOGLE_*` out; `SECRETS.md`
- [ ] T020 `malay-online-classes`: `oidc_site add` also grants `refresh_token` (test), PR, merge on green
- [ ] T021 Server: register `community` on the main site with a new secret and put the same secret in the community secrets (never printed); render the env
- [ ] T022 Check the community API can call the main site's token endpoint from the VM (through Cloudflare)

## Phase 8: Polish

- [ ] T023 `just ci`; PR; merge on green; after the deploy run `quickstart.md` § Live check 1, 2, 4, 5
- [ ] T024 `specs/007-sign-in-through-main-site/validation.md`; SC-001 (owner's phone) noted for the owner; docs (README sign-in section, `docs/` roadmap row)

## Dependencies

T001–T003 → T004–T008 → US1/US2 (T009–T010) → US3 (T011–T012) → US4 (T013–T016) → Web (T017–T018) → T019–T022 → T023–T024.
T020 and T021 must be done before the community deploy works end to end; the deploy itself is safe before them
(the sign-in page then says "not available", which is better than today's broken Google button).
