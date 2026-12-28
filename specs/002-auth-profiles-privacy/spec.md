# Feature Specification: Auth, Member Profiles, Guest Profiles & Privacy (Slice 01)

**Feature Branch**: `002-auth-profiles-privacy`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "slice 01" (Authentication via Google & Email 6-digit OTP, Member Profiles, Opt-In Community Directory with Privacy by Default, Scoped Role Assignments, and Guest/Offline Walk-In Profiles with Claim Code Flow)

## Clarifications

### Session 2026-12-18

- Q: How should the very first global Admin account be bootstrapped in a fresh Community Hub database? → A: Operator command only (e.g., `promote-admin <email>`) to assign a global `ADMIN` role.
- Q: When a member turns ON "Show me in Community Directory", should their email address be hidden from other members or visible in the directory? → A: Always hide `email` in the Community Directory (visible only to the member and Admins/Organizers).
- Q: When a signed-up user (who already has an auto-created profile) claims a Guest profile via Claim Code or Admin merge, how should the two profile records be combined? → A: Merge missing fields and any linked history into the signed-up user's profile, then retire/remove the duplicate Guest profile.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Member Sign-In & Sign-Up with Google or Email 6-Digit Code (Priority: P1)

A community member signs up or signs in using either one-tap Google Sign-In or a passwordless Email 6-digit verification code, lands cleanly on their profile (or their originally requested page), and can sign out at any time in English or Hindi.

**Why this priority**: Authentication is the gateway to personal profiles, opt-in directory access, role-based workspace tools, and guest profile claiming.

**Independent Test**: Sign in with a new email using a 6-digit verification code, confirm a Member Profile is automatically initialized and the user lands on their profile, sign out, and sign back in using Google Sign-In.

**Acceptance Scenarios**:

1. **Given** an unauthenticated visitor opens the Sign-In page in English or Hindi, **When** they choose "Continue with Google" and authorize basic identity info (name and email), **Then** they are signed in, a Member Profile is created if one does not yet exist, and they are redirected to their profile or return destination.
2. **Given** an unauthenticated visitor chooses Email Sign-In and enters a valid email address, **When** they request a code and enter the 6-digit verification code sent to their inbox within its validity window, **Then** they are signed in without needing a password.
3. **Given** a signed-in member selects Sign Out, **When** the sign-out completes, **Then** their session ends immediately and protected pages redirect them back to Sign-In.

---

### User Story 2 - Member Profile Management & Privacy-by-Default Controls (Priority: P1)

A signed-in member views and edits their personal profile (Full Name, Phone, Photo, Date of Birth / Age Group, Gender, Address, Work/Occupation, Skills/Interests, and Preferred Language) and explicitly controls whether they appear in the Community Directory, with privacy defaulted to OFF.

**Why this priority**: Community members need a single profile for sports/cultural participation while trusting that their personal contact information stays private unless they opt in.

**Independent Test**: Sign in as a new member, confirm `directory_opt_in` is OFF by default, update profile fields (including DOB auto-deriving Age Group and uploading a photo), reload to confirm persistence, and verify lock/privacy indicators clearly explain which fields remain private.

**Acceptance Scenarios**:

1. **Given** a newly signed-up member opens their Profile page, **When** they view their privacy settings, **Then** the "Show me in Community Directory" toggle is OFF by default and private fields (Phone, Address, Date of Birth) display clear privacy indicators.
2. **Given** a member enters their Date of Birth and saves their profile, **When** no manual Age Group override is set, **Then** the system automatically derives their Age Group category (e.g., Under-12, Under-16, Under-19, Open, Senior 45+).
3. **Given** a member updates their Full Name, Phone, Work/Occupation, Skills/Interests tags, or Profile Photo and saves, **When** they reload the page, **Then** all updated details persist accurately and user-entered values render verbatim regardless of UI language.

---

### User Story 3 - Opt-In Community Directory & Field-Level Privacy Enforcement (Priority: P1)

A signed-in member searches and browses the Community Directory to connect with fellow community members who opted in, while non-opted-in members and strictly private fields (Address, Date of Birth) are never exposed to other members or to public visitors.

**Why this priority**: Privacy by default is a non-negotiable community principle; leaking phone numbers, addresses, or dates of birth would erode family trust.

**Independent Test**: Create two members (Member A with `directory_opt_in = false`, Member B with `directory_opt_in = true`, both having Phone, Address, DOB, Work, and Skills filled). Verify as an unauthenticated visitor that the directory is inaccessible, and verify as Member A that only Member B appears — showing Name, Photo, Age Group, Skills, Work, and Phone, while NEVER exposing Address or Date of Birth.

**Acceptance Scenarios**:

1. **Given** an unauthenticated public visitor navigates to the Community Directory, **When** the page loads, **Then** they are prompted to sign in and zero member records or private contact details are returned.
2. **Given** Member A (`directory_opt_in = false`) and Member B (`directory_opt_in = true`) both exist, **When** a signed-in non-Admin member searches or browses the Community Directory, **Then** Member B appears with Name, Photo, Age Group, Skills/Interests, Work/Occupation, and Phone, while Member A does not appear at all.
3. **Given** Member B has opted into the Community Directory and has filled in Address and Date of Birth, **When** another signed-in non-Admin member views Member B in the directory, **Then** Address and Date of Birth are strictly omitted from both the interface and underlying data responses.
4. **Given** Member B turns OFF their directory opt-in toggle, **When** another member refreshes the Community Directory, **Then** Member B disappears from directory listings immediately.

---

### User Story 4 - Scoped Role Assignments & Role-Gated Workspace Access (Priority: P2)

A global Admin assigns or revokes community roles (`Admin`, `Organizer`, `Scorer`, `Judge`, `Member`) — globally or scoped to an event context — so authorized volunteers immediately gain access to the Workspace navigation entry and management screens while regular members never see organizer controls.

**Why this priority**: Enables delegating event operations to trusted Scorers, Judges, and Organizers without sharing super-admin credentials.

**Independent Test**: Sign in as a regular Member and confirm no Workspace navigation item appears and direct access to member management is denied; assign the `Organizer` role via an Admin, refresh as that Member, and verify Workspace navigation appears and member management loads.

**Acceptance Scenarios**:

1. **Given** a signed-in user holds only the default `Member` role, **When** they view desktop or mobile navigation or navigate directly to Workspace management pages, **Then** the Workspace navigation item is hidden and direct access to restricted management screens or actions is denied.
2. **Given** a global Admin opens Member & Role Management and assigns `Organizer` or `Scorer` to a member, **When** that member reloads the app, **Then** the Workspace navigation entry appears and they can perform actions permitted for their assigned role.
3. **Given** an Admin revokes a member's elevated role, **When** that member attempts a previously permitted management action, **Then** the action is immediately rejected.

---

### User Story 5 - Guest / Offline Walk-In Profiles & Claim Code Linking (Priority: P2)

An Organizer or Scorer creates a Guest profile for a child, elder, or walk-in participant who does not have an account or smartphone, receives a short unique Claim Code, and later either the participant enters that Claim Code after signing up or an Admin links/merges the Guest profile into their signed-up account.

**Why this priority**: Ensures inclusive community participation for kids and elders who participate in person without smartphones, while letting them claim their history later.

**Independent Test**: As an Organizer/Scorer, create a Guest profile with only a Full Name and Age Group, record the generated Claim Code, sign up as a new user, enter the Claim Code on the Claim Profile screen, and verify the Guest profile links cleanly to the new user account and the Claim Code cannot be reused.

**Acceptance Scenarios**:

1. **Given** an Organizer or Scorer opens Member & Guest Management, **When** they submit a new Guest participant with at minimum Full Name (plus optional Phone, Age Group, and Gender), **Then** a Guest Member Profile is created with a short unique Claim Code (e.g., `MOC-4829`) and is clearly badged as a Guest profile.
2. **Given** a newly signed-up user has a valid unclaimed Claim Code, **When** they enter the Claim Code on their Profile's "Claim Guest Profile" flow, **Then** the Guest profile's details and identity link cleanly to their signed-up account, the profile is no longer marked as a Guest, and the Claim Code is invalidated so it cannot be reused.
3. **Given** an Admin views an unclaimed Guest profile and an existing signed-up Member account, **When** the Admin triggers "Merge / Link Guest Profile", **Then** the Guest profile is linked into the target user account without data loss and the Claim Code is invalidated.

---

### Edge Cases

- **Expired or incorrect 6-digit email code**: Entering an expired or wrong verification code displays a clear bilingual error message without signing the user in; requesting a new code invalidates the previous code and applies basic resend throttling.
- **Invalid or already-claimed Claim Code**: Entering an unknown or previously redeemed Claim Code displays a generic bilingual error message without revealing whether another member's profile exists.
- **Member with existing data claiming a Guest profile**: If a signed-up user has already filled in some profile fields before claiming a Guest profile, non-empty account fields are preserved while missing fields are filled from the Guest profile, and any Admin-initiated merge confirms before combining records.
- **Invalid phone format**: Entering a malformed phone number is rejected with a clear bilingual validation hint while leaving phone optional so members and guests are never blocked.
- **Last global Admin protection**: The system prevents revoking the `Admin` role from the last remaining global Admin so the community cannot lock itself out.
- **Unauthenticated deep links**: Visiting `/directory`, `/me`, or `/work/members` while signed out redirects to Sign-In and returns the user to their original destination after authentication.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST allow users to sign up and sign in via one-tap Google Sign-In (requesting minimal identity information: email and basic profile name only) and via passwordless Email 6-digit verification code.
- **FR-002**: Email 6-digit verification codes MUST expire within 10 minutes, be single-use, invalidate prior codes when re-issued, and enforce resend rate limiting.
- **FR-003**: Upon first sign-in, the system MUST automatically create a linked `Member Profile` populated with the user's email and display name (if available), with `directory_opt_in` defaulting to `false`.
- **FR-004**: Signed-in members MUST be able to view and update their own `Member Profile` fields: `full_name` (required), `phone` (optional, validated international format), `avatar` (optional image upload), `date_of_birth` (optional), `age_group` (optional, auto-derived from `date_of_birth` when not manually overridden), `gender` (optional), `address` (optional), `work_occupation` (optional), `skills_interests` (optional list of tags), `preferred_language` (`en` or `hi`), and `directory_opt_in` (boolean).
- **FR-005**: The Community Directory (`/directory`) MUST require authentication and MUST return ONLY members where `directory_opt_in = true` and `is_guest_profile = false`.
- **FR-006**: The Community Directory MUST support searching by name, work/occupation, or skills/interests and MUST expose ONLY `full_name`, `avatar`, `age_group`, `skills_interests`, `work_occupation`, and `phone` — NEVER `email`, `address`, or `date_of_birth`.
- **FR-007**: Unauthenticated public requests MUST NEVER receive private member fields (`phone`, `email`, `address`, `date_of_birth`, `work_occupation`, or non-public directory listings).
- **FR-008**: Authorization MUST be governed exclusively by `Role Assignment` records supporting five roles (`ADMIN`, `ORGANIZER`, `SCORER`, `JUDGE`, `MEMBER`) with optional festival and module scope fields; elevated admin access MUST stay synchronized with role assignments rather than manual ad-hoc flags.
- **FR-009**: Global Admins MUST be able to assign and revoke roles for any member, with protection preventing removal of the final global `ADMIN`, and operators MUST have a dedicated command (e.g., `promote-admin <email>`) to bootstrap the initial global `ADMIN` role assignment without manual database edits.
- **FR-010**: Desktop and mobile navigation MUST dynamically reveal the `Workspace` entry ONLY for signed-in users holding at least one elevated role (`ADMIN`, `ORGANIZER`, `SCORER`, or `JUDGE`), keeping it hidden for regular `MEMBER` users and unauthenticated visitors.
- **FR-011**: Admins, Organizers, and Scorers MUST be able to create Guest profiles (`is_guest_profile = true`, no linked user account) requiring at minimum `full_name` (plus optional `phone`, `age_group`, and `gender`), automatically generating a short unique human-readable `claim_code` (e.g., `MOC-4829`).
- **FR-012**: Signed-in members MUST be able to redeem an unclaimed `claim_code` via `/me/claim-profile` to link a Guest profile to their account, and Admins MUST be able to merge/link an unclaimed Guest profile into any existing user account from `/work/members`.
- **FR-013**: When a Guest profile is claimed or merged into a signed-up user's existing profile, the system MUST copy any missing profile fields from the Guest record (without overwriting non-empty account fields), transfer any associated role or participation references onto the signed-up user's canonical profile, invalidate the `claim_code`, and retire/remove the duplicate Guest profile atomically.
- **FR-014**: Admins and Organizers MUST be able to view and search all member and guest profiles (including private contact fields needed for event coordination) from `/work/members`, whereas regular members and Scorers/Judges MUST NOT see other members' private `address` or `date_of_birth`.
- **FR-015**: All Slice 01 screens (Sign-In, Profile Editor, Claim Profile, Community Directory, and Admin Member/Guest/Role Manager) MUST render cleanly in both English and Hindi (maintaining 100% translation key parity), support Light and Dark themes, and follow responsive Desktop Web + Mobile PWA guidelines (`≥ 44×44px` touch targets).

### Key Entities *(include if feature involves data)*

- **User Account**: Authenticated identity (`id`, unique case-insensitive `email`, active status, join date) supporting Google Sign-In and passwordless Email 6-digit OTP login.
- **Member Profile**: Community participant record (`id`, optional link to `User Account`, `full_name`, `phone`, `email`, `avatar`, `date_of_birth`, `age_group`, `gender`, `address`, `work_occupation`, `skills_interests`, `preferred_language`, `directory_opt_in` defaulting to `false`, `is_guest_profile` defaulting to `false`, unique nullable `claim_code`, plus sync-readiness metadata `version` and `field_updated_at`).
- **Role Assignment**: Scoped permission grant (`id`, linked `Member Profile`, `role` in `ADMIN | ORGANIZER | SCORER | JUDGE | MEMBER`, optional `scope_festival_id`, optional `scope_module_id`).
- **Email Verification Code**: Short-lived, single-use 6-digit login code bound to an email address with expiration timestamp and attempt/resend throttling.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A new community member can complete Email 6-digit OTP or Google Sign-In and save their Member Profile in under 2 minutes on either desktop or mobile.
- **SC-002**: Automated privacy verification confirms 0% leakage of `phone`, `email`, `address`, and `date_of_birth` to unauthenticated visitors, and 0% leakage of `email`, `address`, `date_of_birth`, or non-opted-in members to regular signed-in users in the Community Directory.
- **SC-003**: An Organizer or Scorer can create a walk-in Guest profile and obtain a shareable Claim Code in under 30 seconds, and a newly signed-up member can claim that Guest profile on first attempt with 100% data retention and single-use code invalidation.
- **SC-004**: Role-based access checks reject 100% of unauthorized attempts by unauthenticated visitors or regular Members to access `/work/members`, assign roles, or view private member records.
- **SC-005**: 100% of Slice 01 UI labels and validation messages are translated in both English and Hindi with zero missing keys and zero horizontal overflow on 360px–1440px viewports.
- **SC-006**: All automated quality gates (linting, typechecks, privacy/RBAC/claim-flow tests, API contract generation, and production web build) pass with zero failures.

## Assumptions

- **Existing Google OAuth project reused**: Google Sign-In reuses the existing *Malay Online Classes* Google Cloud project with `http://localhost:8090` (dev) and `https://community.malayonlineclasses.in` (prod) redirect URIs; local dev email codes are inspected via Mailpit (`127.0.0.1:8026`) when no external SMTP credentials are configured.
- **Offline write queuing deferred to Slice 02**: Slice 01 delivers online Auth, Profiles, Directory, Roles, and Guest Creation/Claiming (while including `version` and `field_updated_at` fields on `Member Profile` so Slice 02's offline-first sync engine plugs in seamlessly without schema rework).
- **Festival/Module role scoping stored as nullable identifiers**: `scope_festival_id` and `scope_module_id` are stored on `Role Assignment` in Slice 01; foreign-key links and per-festival/module UI pickers connect when `Festival` and `ActivityModule` arrive in Slice 03.
- **Avatar image limits**: Profile avatar uploads accept standard web image formats (JPEG, PNG, WebP) up to 2 MB (5 MB since 2026-12-28, and each is drawn anew), stored in isolated community media storage.
