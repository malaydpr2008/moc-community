# 05 — Roles, Permissions, Profiles & Privacy

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.

## 1. Roles & Scopes

Roles are stored in `RoleAssignment` (never set Django `is_staff`/`is_superuser` manually — they follow roles, matching `malay-online-classes`).

| Role | Scope | Capabilities |
|---|---|---|
| **Public Visitor** | Unauthenticated | View published festivals, schedules, brackets, points tables, leaderboards, and winners at `community.malayonlineclasses.in`. Cannot view private member data or edit anything. |
| **Member** | Authenticated | Manage own profile & privacy toggle, register self/team for open categories, view own match/event history, log casual matches in the Casual bucket, browse opt-in Community Directory. |
| **Scorer of one match** | One match or race | Start it, score it and enter its result (works offline). An admin gives it, and it ends with the result ([0021](adr/0021-scoring-is-a-right-for-one-match.md)). No entries, walk-ins or private details. |
| **Judge** | Per Cultural Module | All Member rights + view performance order and submit/edit their own `JudgeScore` rubric sheets (works offline). Cannot edit other judges' scores. |
| **Organizer / Admin** | Per Festival or Global | Create/publish festivals, add/configure game & cultural modules, generate Knockout/Round-Robin brackets, give matches to scorers, assign Judges, manage all member/guest profiles, review `SyncConflict` logs, publish final cultural rankings. |

---

### Planned roles (spec 010, constitution 2.1.0)

| Role | Scope | Capabilities |
|---|---|---|
| **Member manager** | Global | Add, edit, import, delete (soft) and restore member cards and families; claim codes and account links; sees private member details. Cannot give roles or change site settings. |
| ~~Editor~~ | | Removed on 2026-12-24 ([060](../specs/060-roles-first-control/spec.md)). Journalists write news, admins approve it. |

| **Team manager** (spec 017) | One team | Manage that team's squad, team roles (captain, vice-captain, wicket-keeper), event entries and playing lineups. Nothing else. |

During an event roles are given on the panel **Give a role** in Control: site admins give every role there, event admins and
Organizers only the jobs of volunteers ([060](../specs/060-roles-first-control/spec.md)). All other limits are on one **People and roles** screen with plain descriptions; every change goes to the history.
Overview of who does what: [plan 10 § 4](10-community-solution-plan.md).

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
1. An Organizer taps **Add Guest Participant** (works offline), entering at minimum **Full Name** plus optional **Phone**, **Age Group**, and **Gender**.
2. A `MemberProfile` is created with `is_guest_profile = true` and a short unique `claim_code` (e.g., `MOC-4829`).
3. The guest can immediately be registered in Carrom, Chess, Cricket, Singing, etc., and appears on brackets and leaderboards.
4. **Claiming later:** If that person (or their parent) signs up later:
   - They can enter the `claim_code` in `/me/claim-profile`, **OR**
   - An Admin can merge/link the Guest profile to their signed-up `User` account from the Admin panel.
   - All past matches, teams, and cultural awards remain attached seamlessly.

---

## 5. Planned privacy rules (specs 010, 013, 014)

- **Admin-defined member details** each carry a visibility: public (on published pages), members (signed in) or
  staff. Phone, email, address and date of birth stay never public whatever the settings.
- **Cards added by staff** stay out of the member list until the member (or staff, with consent) opts in.
- **Linking on sign-in**: exactly one unlinked card with the same verified email is offered as "Is this you?",
  showing only the name and native place; no matching by name or phone.
- **Photos**: location data removed on upload; albums and news are members-only unless an Admin or Organizer makes them public;
  members-only photos are served only after a permission check; no face tagging.
- **Member export** (Excel): Admins only, each export recorded.
