# 05 — Roles, Permissions, Profiles & Privacy

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.

## 1. Roles & Scopes

Roles are stored in `RoleAssignment` (never set Django `is_staff`/`is_superuser` manually — they follow roles, matching `malay-online-classes`).

| Role | Scope | Capabilities |
|---|---|---|
| **Public Visitor** | Unauthenticated | View published festivals, schedules, brackets, points tables, leaderboards, and winners at `community.malayonlineclasses.in`. Cannot view private member data or edit anything. |
| **Member** | Authenticated | Manage own profile & privacy toggle, register self/team for open categories, view own match/event history, log casual matches in the Casual bucket, browse opt-in Community Directory. |
| **Scorer of one match** | One match, race or stage programme | Start it, score it and enter its result; for a stage programme mark who is on stage. An admin gives it, and it ends with the result ([0021](adr/0021-scoring-is-a-right-for-one-match.md), [0024](adr/0024-volunteers-score-admins-start.md)). No entries, walk-ins or private details. |
| **Event admin** | One event | Runs the event on its days: start, results, winners, volunteers, news. Ends after the corrections ([0016](adr/0016-event-admins.md)). No entries, draws, papers or private details. |
| **Journalist, Trusted journalist** | One event | One job each, until the event ends ([0019](adr/0019-volunteer-jobs-levels-and-record.md)). |
| **Team manager** | One team | Manages that team's squad, team roles, event entries and playing lineups. Nothing else. |
| **Admin** | Whole site | Everything: events, games, draws, entries, people with private details, papers, awards, roles and site settings. Only an Admin changes a result after the next match has begun ([0025](adr/0025-admin-overrides-any-result.md)). |

The roles Organizer, Judge, Member manager and Editor were removed on 2026-12-24 ([0023](adr/0023-fewer-roles.md)). Match
starter and Stage list followed the same day ([0024](adr/0024-volunteers-score-admins-start.md)). The site takes no marks of judges. "Organizer" further down means an Admin.

---

During an event roles are given on the panel **Give a role** in Control: site admins give every role there, event admins
only the jobs of volunteers ([060](../specs/060-roles-first-control/spec.md)). **People and roles** makes Admins and shows what else somebody has. Every change goes to the history.
Overview of who does what: [plan 10 § 4](10-community-solution-plan.md).

---

## 2. Authentication Flow

Reuses the exact `django-allauth` authentication flow from `malay-online-classes`:
1. **Continue with Google:** straight to Google through the main site's shared account (`openid`, `email`, `profile` only).
2. **Continue with email:** the main site's 6-digit email code, no password. This site never sees a Google key, a password or a code (spec 007).
3. **Offline Session Persistence:** Once signed in while online, the PWA caches the user's profile, role assignments, and offline session state in IndexedDB so scorers can continue recording offline if they lose network mid-event. (When syncing later, if the auth session has expired, the app prompts re-login while preserving the entire `sync_outbox` intact.)

---

## 3. Member Profile Fields & Privacy Matrix

| Field | Required? | Public Showcase (Published Events) | Opt-in Member Directory (Signed-in Members) | Member Self & Admins |
|---|---|---|---|---|
| **Full Name** | Yes | Visible (when participating) | Visible | Visible |
| **Avatar / Photo** | No | Visible (if uploaded) | Visible | Visible |
| **Age Group** (e.g. Under-16, Open) | Optional | Visible (category context) | Visible | Visible |
| **Skills / Interests** | No | Hidden | Visible (if opted in) | Visible |
| **Work / Occupation** | No | Hidden | Visible (only if `directory_opt_in = true`) | Visible |
| **Phone Number** | No (prompted) | **Never public** | Visible (only if `directory_opt_in = true`) | Visible |
| **Email** | Yes (for accounts) | **Never public** | Hidden by default (or if opted in) | Visible |
| **Address** | No | **Never public** | **Admins & Self only** | Visible |
| **Date of Birth** | No | **Never public** | **Admins & Self only** | Visible |
| **Gender** | No | Only via Category label | **Admins & Self only** | Visible |

> [!IMPORTANT]
> **Privacy by Default:** `directory_opt_in` defaults to `false`. Address and Date of Birth are never exposed in the Community Directory even when a member opts in — they remain strictly for the member and Admins.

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
- **Photos**: location data removed on upload; albums are members-only unless an Admin makes them public;
  members-only photos are served only after a permission check; no face tagging.
- **Photos of news** are public unless the writer or an admin keeps them for members
  ([0027](adr/0027-chosen-photos-and-news-photos-are-public.md)). News from before 25 December 2026 keeps its setting. A photo that was changed or
  removed is deleted. The sender is "Media team": readers never see who wrote a story ([080](../specs/080-professional-news/spec.md)).
- **Photos of participants of stage programmes** are public ([0026](adr/0026-photos-of-participants-are-public.md)). Whoever is
  signed in adds them without an approval; only admins see who did. Everybody can report one, which hides it until an admin
  decides. The participant, a linked parent, whoever added it and admins can delete it.
- **Photos on the front page** are only those that an admin, an event admin or a journalist took, or chose with a tap (0027).
  Only these also stand in the preview of a link, which WhatsApp keeps.
- **Member export** (Excel): Admins only, each export recorded.
