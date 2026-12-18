# 05 — Roles, Permissions, Profiles & Privacy

## 1. Roles & Scopes

Roles are stored in `RoleAssignment` (never set Django `is_staff`/`is_superuser` manually — they follow roles, matching `malay-online-classes`).

| Role | Scope | Capabilities |
|---|---|---|
| **Public Visitor** | Unauthenticated | View published festivals, schedules, brackets, points tables, leaderboards, and winners at `community.malayonlineclasses.in`. Cannot view private member data or edit anything. |
| **Member** | Authenticated | Manage own profile & privacy toggle, register self/team for open categories, view own match/event history, log casual matches in the Casual bucket, browse opt-in Community Directory. |
| **Scorer** | Per Festival or Game Module | All Member rights + create/update matches, enter game scores, check in participants, and create Guest/Offline member profiles for walk-ins (works offline). |
| **Judge** | Per Cultural Module | All Member rights + view performance order and submit/edit their own `JudgeScore` rubric sheets (works offline). Cannot edit other judges' scores. |
| **Organizer / Admin** | Per Festival or Global | Create/publish festivals, add/configure game & cultural modules, generate Knockout/Round-Robin brackets, assign Scorers & Judges, manage all member/guest profiles, review `SyncConflict` logs, publish final cultural rankings. |

---

## 2. Authentication Flow

Reuses the exact `django-allauth` authentication flow from `malay-online-classes`:
1. **Continue with Google:** straight to Google through the main site's shared account (`openid`, `email`, `profile` only).
2. **Continue with email:** the main site's 6-digit email code, no password. This site never sees a Google key, a password or a code (spec 007).
3. **Offline Session Persistence:** Once signed in while online, the PWA caches the user's profile, role assignments, and offline session state in IndexedDB so Scorers/Judges can continue recording offline if they lose network mid-event. (When syncing later, if the auth session has expired, the app prompts re-login while preserving the entire `sync_outbox` intact.)

---

## 3. Member Profile Fields & Privacy Matrix

| Field | Required? | Public Showcase (Published Events) | Opt-in Member Directory (Signed-in Members) | Member Self & Admins/Organizers |
|---|---|---|---|---|
| **Full Name** | Yes | Visible (when participating) | Visible | Visible |
| **Avatar / Photo** | No | Visible (if uploaded) | Visible | Visible |
| **Age Group** (e.g. Under-16, Open) | Optional | Visible (category context) | Visible | Visible |
| **Skills / Interests** | No | Hidden | Visible (if opted in) | Visible |
| **Work / Occupation** | No | Hidden | Visible (only if `directory_opt_in = true`) | Visible |
| **Phone Number** | No (prompted) | **Never public** | Visible (only if `directory_opt_in = true`) | Visible |
| **Email** | Yes (for accounts) | **Never public** | Hidden by default (or if opted in) | Visible |
| **Address** | No | **Never public** | **Admins/Organizers & Self only** | Visible |
| **Date of Birth** | No | **Never public** | **Admins/Organizers & Self only** | Visible |
| **Gender** | No | Only via Category label | **Admins/Organizers & Self only** | Visible |

> [!IMPORTANT]
> **Privacy by Default:** `directory_opt_in` defaults to `false`. Address and Date of Birth are never exposed in the Community Directory even when a member opts in — they remain strictly for the member and Admins/Organizers.

---

## 4. Guest / Offline Member Profiles & Claim Flow

To support kids, elders, and walk-in participants who do not have a phone or account:
1. An Organizer or Scorer taps **Add Guest Participant** (works offline), entering at minimum **Full Name** plus optional **Phone**, **Age Group**, and **Gender**.
2. A `MemberProfile` is created with `is_guest_profile = true` and a short unique `claim_code` (e.g., `MOC-4829`).
3. The guest can immediately be registered in Carrom, Chess, Cricket, Singing, etc., and appears on brackets and leaderboards.
4. **Claiming later:** If that person (or their parent) signs up later:
   - They can enter the `claim_code` in `/me/claim-profile`, **OR**
   - An Admin can merge/link the Guest profile to their signed-up `User` account from the Admin panel.
   - All past matches, teams, and cultural awards remain attached seamlessly.
