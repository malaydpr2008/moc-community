# Quickstart & Validation Guide: Slice 01 (Auth, Profiles, Guests & Privacy)

**Feature**: `002-auth-profiles-privacy`  
**Reference Contracts**: [accounts-api.openapi.yaml](contracts/accounts-api.openapi.yaml) | [data-model.md](data-model.md)

---

## 1. Fresh DB Migration & First Admin Bootstrap

1. Reset/migrate `community_db` with the new custom UUID `accounts.User` model and start the stack:
   ```powershell
   just dev-up
   docker compose -f infra/docker/compose.dev.yml exec -T api uv run python manage.py migrate
   ```
2. Bootstrap the first global Admin using the operator command (Clarification 2026-12-18):
   ```powershell
   just promote-admin admin@example.com
   ```
   *Expected*: Creates/links `User` + `MemberProfile` for `admin@example.com`, assigns global `ADMIN` `RoleAssignment`, and syncs `is_staff=True` / `is_superuser=True`.

---

## 2. End-to-End Validation Scenarios

### A. Email 6-Digit OTP & Google Sign-In (US1)
1. Open `http://localhost:8090/auth/login` (and `/hi/auth/login`).
2. Enter `member1@example.com`, tap **Send 6-Digit Code**, open Mailpit at `http://127.0.0.1:8026/`, copy the 6-digit code, and submit.
   - *Expected*: Redirects to `/me`, shows Member Profile with `directory_opt_in` OFF by default.
3. (Optional with Google OAuth credentials in `.env`) Tap **Continue with Google** → redirects back to `/me` cleanly.

### B. Profile Privacy & Opt-In Community Directory (US2 & US3, SC-002)
1. Fill in Phone, Address, DOB, Work/Occupation, and Skills on `/me` for `member1@example.com` (leaving `directory_opt_in = false`).
2. Sign in as `member2@example.com` in an incognito window, fill in fields, and toggle `directory_opt_in = true`.
3. Open `/directory` as `member1`:
   - *Expected*: Only `member2` appears (showing Name, Avatar, Age Group, Skills, Work, Phone — **NEVER** `email`, `address`, or `date_of_birth`). `member1` does not appear.
4. Open `/directory` while signed out:
   - *Expected*: Redirects to `/auth/login` and `GET /api/v1/directory/` returns `403`.

### C. Role-Gated Workspace & Guest Claim Flow (US4 & US5, SC-003, SC-004)
1. As `member1` (regular `MEMBER`), verify `Workspace` is hidden in Desktop and Mobile nav and `/work/members` denies access.
2. Sign in as `admin@example.com` (via Email OTP in Mailpit), verify `Workspace` appears, open `/work/members`, and create a Guest profile (`Rohan Kids`, `UNDER_12`) → note the generated `claim_code` (e.g., `MOC-4829`).
3. Sign in as a new user `rohan@example.com`, open `/me/claim-profile`, enter `MOC-4829`:
   - *Expected*: Guest fields merge into `rohan@example.com`'s profile, duplicate Guest profile is retired, and re-entering `MOC-4829` is rejected.

---

## 3. Automated Verification Gate (SC-006)

```powershell
just ci
```
*Expected*: `ruff`, `pytest` (including automated privacy, RBAC, OTP expiry/throttle, last-Admin protection, and Guest claim/merge tests), OpenAPI schema export + `packages/api-client` generation, `en.json`/`hi.json` parity, `eslint`, `tsc`, and `next build` all pass with exit code `0`.
