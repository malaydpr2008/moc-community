# Research · 007 sign in through the main site

The main site's side is built and live (`malay-online-classes` spec `026g-shared-sign-in`): an OpenID Connect
provider at `https://malayonlineclasses.in` (discovery `/.well-known/openid-configuration`), sites registered with
`manage.py oidc_site add`, the hint `provider=google`, claims `sub`, `email`, `email_verified`, `name`, `picture`,
`locale`, and RP-initiated logout that asks "also sign out of Malay Online Classes?".

## R1. The client: allauth's `openid_connect` provider

- **Decision:** keep django-allauth and use its generic `openid_connect` provider with one app, `provider_id`
  `moc`, `server_url` = the issuer (`MOC_OIDC_ISSUER`, default `https://malayonlineclasses.in`), client id
  `MOC_OIDC_CLIENT_ID` (`community`) and secret `MOC_OIDC_CLIENT_SECRET`, PKCE on, `SOCIALACCOUNT_LOGIN_ON_GET`.
  Callback: `/accounts/oidc/moc/login/callback/` (Caddy already sends `/accounts/*` to the API).
- **Rationale:** allauth already runs here (sessions, the adapter that makes the Member Profile); its OIDC provider
  does discovery, state, nonce, PKCE and ID-token checks. No new dependency (`requests` and `PyJWT` come with
  `django-allauth[socialaccount]`).
- **Alternatives rejected:** a hand-written client (more code to get wrong); `mozilla-django-oidc` (a second auth
  stack beside allauth).

## R2. One click to Google, and the email path

- **Decision:** our own start view `GET /api/v1/auth/start/?with=google|email&next=<path>&lang=en|hi`. It fetches
  the provider's discovery document (cached 1 hour) as a reachability check, stores `next` (same-origin paths only),
  then redirects to `/accounts/oidc/moc/login/?process=login&next=…&auth_params=<urlencoded>` where `auth_params`
  is `ui_locales=<lang>` plus `provider=google` for Google. allauth passes `auth_params` into the authorize request.
  If the provider can't be reached it redirects to `/{lang}/auth/login?error=unavailable` instead of a 500.
- **Rationale:** FR-003 (only Google gets the hint), the edge case "main site can't be reached", and one place that
  decides `next`.

## R3. Linking by the account number (FR-004)

- **Decision:** the link is allauth's `SocialAccount(provider="moc", uid=<sub>)`, unique per provider, made once.
  `SOCIALACCOUNT_EMAIL_AUTHENTICATION = False`, so a returning member is found by `sub` only, never by email.
  On every sign-in the adapter copies the verified email to `User.email` (and the profile's email when it was the
  old copy). An email that another community user holds is not copied (logged, sign-in continues).
- **Rationale:** spec US1-3 and the edge case "email changes on the main site". No new column: `SocialAccount`
  is the stored account number.

## R4. The Member Profile from the shared account (FR-005)

- **Decision:** `ensure_member_profile_for_user` stays the one place a profile is made (privacy defaults unchanged).
  It fills only empty fields: `full_name` (`name`), `email`, `avatar` (download `picture` once: https or the
  issuer's own origin, 5 s timeout, ≤ 2 MB, Pillow verifies it is an image; any failure leaves it empty).
- **Rationale:** the edge case "the community profile keeps what the member edited here".

## R5. The 24-hour account check (FR-008, SC-004)

- **Decision:** store tokens (`SOCIALACCOUNT_STORE_TOKENS = True`: access token, refresh token, expiry). A small
  middleware runs for signed-in `/api/` requests: when the session's `moc_checked_at` is older than 24 hours it calls
  the token endpoint with `grant_type=refresh_token`. A new token pair → save it (the provider rotates refresh
  tokens) and set `moc_checked_at`. HTTP 400 `invalid_grant` (account blocked or deleted, or the site removed) →
  log the member out. A network error or 5xx → keep the session and try again 15 minutes later.
  A new sign-in also sets `moc_checked_at`.
- **Main-site change needed:** the provider issues refresh tokens with the code exchange but refuses the refresh
  grant unless the site is allowed it. `oidc_site add` gives our own sites `refresh_token` as well
  (`malay-online-classes`, small PR). Blocked users get no refresh (allauth's validator checks `is_active`), and a
  deleted user's tokens are gone (cascade).
- **Alternatives rejected:** ending every session after 24 hours (scorers at a venue without internet would be
  signed out mid-event); a hidden `prompt=none` redirect (needs a browser round trip on every check).

## R6. Sign-out (FR-007)

- **Decision:** `POST /api/v1/auth/logout/` ends the community session and answers
  `{"redirect": "<issuer>/identity/o/logout?client_id=community&post_logout_redirect_uri=<site>/&ui_locales=<lang>"}`;
  the web goes there. The main site asks whether to sign out there too and returns to the community home page.
- **Rationale:** allauth's logout form needs only `client_id` + a registered `post_logout_redirect_uri`.

## R7. What is removed (FR-002, SC-005)

- `allauth.socialaccount.providers.google`, `SOCIALACCOUNT_PROVIDERS["google"]`, `GOOGLE_CLIENT_ID/SECRET` (settings,
  `prod.env.example`, `.env.example`), the OTP views and URLs (`auth/otp/request`, `auth/otp/verify`),
  `accounts/services/otp.py`, `EmailOTPCode` (a migration drops the table; no member data exists yet),
  `test_auth_otp.py`, the OTP texts in `messages/*.json`, and `https://accounts.google.com` from the CSP.
  The CSP `form-action` gets `https://malayonlineclasses.in`.

## R8. Tests and development without the real main site (FR-011)

- **Decision:** pytest uses a stand-in: `accounts/tests/oidc_stub.py` patches the HTTP calls allauth and our code
  make (discovery, JWKS, token, userinfo, picture) and signs ID tokens with a test key. Tests drive the real views
  end to end (start → callback → session → profile). Local dev points `MOC_OIDC_ISSUER` at the main site's dev
  stack (`http://10.30.0.2:8080`) with a dev registration (`oidc_site add community-dev …`), or runs the stub.
- **Rationale:** CI on GitHub has no main site; nothing calls Google.

## R9. The constitution

- Principle VI says "Authentication MUST reuse `django-allauth` with Google Sign-In … and Email 6-digit OTP".
  This spec keeps allauth but signs in only through the main site, where Google and the email code now live.
  **Amendment 2.0.0** rewrites that sentence: "Authentication MUST reuse `django-allauth` as an OpenID Connect
  client of `malayonlineclasses.in` (one shared account); the community site never handles a Google key, a password
  or an email code." The owner chose this on 2026-12-18 (spec Clarifications), which is the approval the amendment
  procedure asks for.

## R10. Server side

- The main site registers the community site (production): `oidc_site add community --name "Panch Bhattmewara
  Samaj" --redirect https://community.malayonlineclasses.in/accounts/oidc/moc/login/callback/ --logout
  https://community.malayonlineclasses.in/ --secret-stdin`; the same secret goes into the community's secrets
  (`/etc/home-cloud/apps/community/secrets.env`, `MOC_OIDC_CLIENT_SECRET`) and its prod env template. home-cloud
  request R35 (by PR). The community API calls the main site's public address (server to server through
  Cloudflare); checked before the switch.
