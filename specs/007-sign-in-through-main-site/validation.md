# Validation: 007 sign in through the main site

Production, 2026-12-19 (community PR #3, main-site PR #66, home-cloud PR #65 / R35).

| Check | Result |
|---|---|
| CI on PR #3 (API, Web, Contract, Images) | pass |
| `just ci` locally (ruff, 61 tests, migrations, schema, i18n parity, web lint/types/build, contract) | pass |
| Before registration: `/api/v1/auth/start/` → `/auth/login?error=unavailable` (safe deploy order) | pass |
| `sudo hc-apps register-community` (secret on stdin, never printed) → `added: community` | pass |
| Live check 1: `with=google` → allauth `moc` login → `malayonlineclasses.in/identity/o/authorize?client_id=community…provider=google`, PKCE S256 | pass |
| Live check 2: `with=email` → the same without `provider` | pass |
| The Google path reaches the main site's hand-off to Google (`/auth/site/google`, 200) | pass |
| The community API reaches the main site through Cloudflare (discovery fetched by the server, T022) | pass |
| Main-site logout accepts `client_id=community` with the community home page | pass (302) |
| Refresh grant works for an active member and is refused once blocked (main-site test, PR #66) | pass |
| SC-001: owner signs in with Google on a phone | pass (owner, 2026-12-19: "its working properly") |
| Live checks 4 and 5 (no screen when already signed in; sign-out round trip) | **open, needs a real browser session** |
