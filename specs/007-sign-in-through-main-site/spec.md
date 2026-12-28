# Feature Specification: Sign in through the main site (one shared account)

**Feature Branch**: `007-sign-in-through-main-site`

**Created**: 2026-12-18

**Status**: Accepted by the owner 2026-12-18. Depends on `malay-online-classes` spec `026g-shared-sign-in`.

**Input**: owner, 2026-12-18: "i am planning to have one common member signin for all my malayonlineclassess", and:
"is it not possible to click signup at community page which open google login and we are done with common
membership?"

**Overall plan**: `home-cloud/docs/10-community-and-shared-sign-in.md`. This is spec 2 of 4.

## Clarifications

### Session 2026-12-18 (owner, in the planning conversation)

- Q: Should the community site keep its own Google and email-code sign-in? → A: No. One account for all of the
  owner's sites, kept by `malayonlineclasses.in`; the community site signs in only through it.
- Q: What does the member click? → A: **Continue with Google** on the community page goes straight to Google and back;
  the step through the main site is an instant redirect, never a page. **Continue with email** opens the main site's
  plain email screen and comes back.
- Q: Does the community site share the main site's tables or database? → A: No. Its own database (`community_db`) and
  its own member records, linked to the shared account by the account's permanent number.

- Q: Email sign-in with a code or a password? → A: "easy and secure": a 6-digit code with no password (main site
  spec 026g Q1). The community site never sees a password or a code.
- Q: Do community members become Malay Online Classes members? → A: Yes, by design (026g Q2).

### Session 2026-12-19 (clarify pass, before planning)

Trigger: the owner reported "cant sign in with google from community website". The live page still uses the old
direct Google sign-in, which has no Google keys (`client_id=` is empty), so Google refuses. This spec is the fix.
No critical ambiguity was left; two defaults were recorded rather than asked:

- Q: When the 24-hour account check can't reach the main site, does the session end? → Default: **no**. The session
  stays, and the check is tried again after 15 minutes. Only a clear "refused" from the main site ends it (offline
  first, constitution I; FR-009).
- Q: Is the photo copied or linked? → Default: **copied once** into the profile's own avatar when it is empty (max
  2 MB, an image check; since 2026-12-28 5 MB, and drawn anew), so public pages never load images from another site.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Continue with Google, one click (Priority: P1)

A visitor taps **Continue with Google** on the community site, picks their Google account and is back on the page they
started from, signed in, with a Member Profile made for them on the first visit. If they are already signed in on
`malayonlineclasses.in`, they come back signed in without any screen.

**Why this priority**: it is the owner's chosen experience and the most common way in.

**Independent Test**: with the main site's provider running (or a stand-in in tests), sign in with a new Google
account: a community user and Member Profile are made, linked to the account number; signing in again reuses them.

**Acceptance Scenarios**:

1. **Given** a visitor signed in nowhere, **When** they choose Google, **Then** they return to their starting page
   signed in, and a Member Profile exists with their name, email and photo filled in.
2. **Given** a member signed in on the main site, **When** they tap "Sign in" on the community site, **Then** they are
   signed in with no screen.
3. **Given** a returning member, **When** they sign in again, **Then** they get the same community user, profile, roles
   and history, found by the account number, never by email alone.

---

### User Story 2 - Continue with email (Priority: P1)

A visitor chooses **Continue with email**, completes the main site's plain email screen and returns signed in.

**Why this priority**: many members don't use Google.

**Independent Test**: the same as Story 1 with the email path; the community site receives the same kind of identity.

**Acceptance Scenarios**:

1. **Given** a new email, **When** the member finishes the main site's email screen, **Then** they return signed in
   with a new Member Profile.
2. **Given** the member gives up on the email screen, **When** they come back, **Then** they are not signed in and see
   the community sign-in page again.

---

### User Story 3 - Profiles, roles, privacy and guest claiming keep working (Priority: P1)

Everything slice 01 (spec `002-auth-profiles-privacy`) built stays: privacy by default, the opt-in directory, scoped
roles, the first Admin by operator command, and Guest profiles that a member claims with a claim code.

**Why this priority**: the community's own data and rules must not change because sign-in moved.

**Independent Test**: slice 01's tests pass with the new sign-in (their sign-in steps replaced by the stand-in
provider); a claim-code merge still works for a member who signed in through the main site.

**Acceptance Scenarios**:

1. **Given** a new member, **When** their profile is made, **Then** `directory_opt_in` is off and private fields stay
   private, as before.
2. **Given** an organizer-made Guest profile with a claim code, **When** a member signed in through the main site
   enters the code, **Then** the guest's history merges into their profile, as before.
3. **Given** the operator runs `promote-admin <email>`, **When** that member has signed in at least once, **Then** they
   become Admin, as before.

---

### User Story 4 - Sign-out, blocked accounts and the offline app (Priority: P2)

Signing out ends the community session and offers to sign out of the main site too. An account blocked or deleted on
the main site loses its community session at the next check. The installed offline app keeps working offline for a
member already signed in.

**Why this priority**: one account needs one place to stop it, and scoring at the venue must never stop because the
internet did.

**Acceptance Scenarios**:

1. **Given** a signed-in member taps Sign Out, **When** it completes, **Then** the community session has ended and the
   main site asks whether to sign out there too.
2. **Given** an account blocked on the main site, **When** the community site next checks it (at most every 24 hours,
   and at every new sign-in), **Then** the community session ends.
3. **Given** a scorer signed in with the app installed, **When** the venue has no internet, **Then** offline scoring
   and the sync outbox work as today; sign-in is only needed again when the session ends.

### Edge Cases

- The main site can't be reached: the sign-in page says "sign-in is not available right now, try again in a few
  minutes" in English or Hindi; offline scoring is unaffected.
- A member's email changes on the main site: the community site updates its copy at the next sign-in; the link is
  the account number, so nothing splits.
- A member's name or photo differs between sites: the community profile keeps what the member edited here; only
  empty fields are filled from the shared account.
- Development and tests run without the real main site: a local stand-in provider is used.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The community site MUST sign members in only through the main site's sign-in provider (spec 026g), as an
  OpenID Connect client registered there.
- **FR-002**: The site's own Google sign-in and its own email-code sign-in (`EmailOTPCode`) MUST be removed, with their
  settings, routes and secrets (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` leave the env templates).
- **FR-003**: "Continue with Google" MUST pass the agreed hint so the main site goes straight to Google (026g FR-004);
  "Continue with email" MUST NOT.
- **FR-004**: The community user MUST be linked to the shared account's permanent number, stored once and never
  changed; email is a copy updated at each sign-in.
- **FR-005**: On the first sign-in, a Member Profile MUST be made with the name, email and photo from the shared
  account and every privacy default from slice 01.
- **FR-006**: Roles, privacy, directory, guest claim codes and the `promote-admin` command MUST work unchanged.
- **FR-007**: Sign-out MUST end the community session and send the member to the main site's sign-out question.
- **FR-008**: The site MUST check the account with the main site at least every 24 hours while a session is in use,
  and end the session if it is blocked or deleted.
- **FR-009**: Offline use (Dexie store, sync outbox) MUST NOT need the main site while the member's session is valid.
- **FR-010**: The site's own client secret MUST live only in the server's secret files (spec 008, slice S23), never in
  git.
- **FR-011**: Local development and CI MUST run with a stand-in provider, so no test needs the real main site or
  Google.

### Key Entities

- **Community user**: today's `accounts.User`, plus the shared account number (unique).
- **Member Profile, Role Assignment, Guest claim**: unchanged from slice 01.

## Success Criteria *(mandatory)*

- **SC-001**: A new member is signed in from the community page with one choice in Google's chooser and no other
  screen.
- **SC-002**: A member already signed in on the main site is signed in on the community site in under 3 seconds with
  no input.
- **SC-003**: Slice 01's acceptance scenarios all pass with the new sign-in.
- **SC-004**: An account blocked on the main site has no working community session after 24 hours.
- **SC-005**: No Google key, password or email code is stored or handled by the community site.

## Assumptions

- No member data exists yet (the site is not live), so nothing has to be moved.
- The main site registers the community site with its production and development return addresses (026g FR-002).
- The community site keeps its own session length; the shared account only decides who may sign in.
