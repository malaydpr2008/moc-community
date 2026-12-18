# Contract · sign-in through the main site

## Community API

| Method, path | Who | Answer |
|---|---|---|
| `GET /api/v1/auth/start/?with=google\|email&next=<path>&lang=en\|hi` | anyone | 302 to `/accounts/oidc/moc/login/?process=login&next=<path>&auth_params=<ui_locales=…[&provider=google]>`; 302 to `/{lang}/auth/login?error=unavailable` when the provider can't be reached. `next` must be a same-origin path (else `/me`) |
| `GET /accounts/oidc/moc/login/callback/` | the main site's redirect | allauth: signs in, makes the profile, goes to `next` |
| `GET /api/v1/auth/session/` | anyone | unchanged shape |
| `POST /api/v1/auth/logout/` | signed in | 200 `{"redirect": "<issuer>/identity/o/logout?client_id=<id>&post_logout_redirect_uri=<site>/&ui_locales=<lang>"}` |
| `POST /api/v1/auth/otp/request/`, `/otp/verify/` | — | **removed** (404) |
| `GET /accounts/google/login/` | — | **removed** (404) |

Errors from the provider during the callback (cancelled, refused) end on `/{lang}/auth/login?error=cancelled|failed`.

## The main site (registration)

- Client id `community`, name "Panch Bhattmewara Samaj", confidential, skip consent, scopes `openid profile email`,
  grants `authorization_code` + `refresh_token`.
- Return address `https://community.malayonlineclasses.in/accounts/oidc/moc/login/callback/`; after sign-out
  `https://community.malayonlineclasses.in/`.

## Settings (community)

| Variable | Where | Meaning |
|---|---|---|
| `MOC_OIDC_ISSUER` | env template | default `https://malayonlineclasses.in` |
| `MOC_OIDC_CLIENT_ID` | env template | `community` |
| `MOC_OIDC_CLIENT_SECRET` | server secrets only | the registration's secret; empty = sign-in shows "not available" |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | — | removed |
