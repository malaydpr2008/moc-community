# Feature Specification: Festivals, Game Modules, Scoring & Brackets (Slice 03)

**Feature Branch**: `004-festivals-games-brackets`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "slice 03 — Festivals, Game Modules, Scoring & Brackets"

## Clarifications

### Session 2026-12-18

- Q: When a regular Member logs a casual match, how should opponents be selected and who can edit the match afterward? → A: Default Side A to the signed-in member; allow picking Side B from Directory-opted-in members (display name & age group only) or typing a quick opponent name (without exposing non-opted-in members). Only the creator or an Admin/Organizer can edit/cancel the casual match.
- Q: When an Organizer generates a Knockout bracket or Round-Robin schedule, which participant registrations should be included? → A: Include all `REGISTERED` and `CHECKED_IN` entries by default, with an optional toggle to restrict to `CHECKED_IN` only (always excluding `WITHDRAWN` and `DISQUALIFIED`); honor `seed_number` when set and randomize unseeded entries.
- Q: How should regular signed-in Members register for Doubles and Team categories? → A: Any signed-in Member can register a team by entering a team name and adding teammates from Directory-opted-in members or typing teammate names as roster labels; Organizers and Scorers can edit any team roster and link full Member or Guest profiles.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Organizer Creates a Festival, Game Modules & Categories (Priority: P1)

An Organizer or Admin sets up a community sports festival (such as *Annual Sports & Cultural Meet 2026*) in the workspace, adds built-in game modules (Carrom, Chess, Badminton, Table Tennis, Cricket) or a brand-new custom game (such as Volleyball or Tug of War) using reusable scoring templates, configures event categories (such as Open Men's Singles, Mixed Doubles, Under-16 Singles) with their tournament format (Manual, Knockout, or Round-Robin), and publishes the festival so community members and visitors can browse it.

**Why this priority**: Festivals, game modules, and categories are the structural foundation for all registrations, brackets, match scoring, and public standings. Nothing else in Slice 03 can operate without them.

**Independent Test**: Can be fully tested by signing in as an Admin/Organizer, creating a festival, adding one preset game module (e.g., Badminton) and one custom game module (e.g., Tug of War), creating categories under each, publishing the festival, and verifying that a public visitor can view the published festival and its modules without signing in while unpublished drafts remain hidden.

**Acceptance Scenarios**:

1. **Given** an authenticated Admin or Organizer in the workspace, **When** they create a new festival with title, dates, venue, and status, **Then** the festival is saved and appears in the workspace management list.
2. **Given** a festival, **When** an Organizer adds a game module using a starter preset (Carrom, Badminton, Table Tennis, Chess, Cricket) or creates a new custom game using the Generic Score template, **Then** the module is created with its configurable scoring rules (such as sets to win, target points, overs per side, or custom score unit) without requiring any code changes.
3. **Given** a game module, **When** an Organizer adds categories specifying entry type (Solo, Doubles, or Team), fixture format (Manual, Knockout, or Round-Robin), optional age-group or gender filters, and registration open/closed state, **Then** those categories appear under the module for registration and fixture management.
4. **Given** a festival whose published visibility is turned off, **When** an unauthenticated visitor or regular member browses the Events section, **Then** the unpublished draft festival is hidden from public views and accessible only to authorized Organizers/Admins.

---

### User Story 2 - Participant Registration, Team Assembly & Offline Walk-In Check-In (Priority: P1)

Signed-in community members register themselves (or form Doubles/Team entries) for open categories, while Organizers and Scorers can register any member or walk-in Guest participant, assign optional seeds, check participants in on event day, and continue registering/checking in walk-ins even without an internet connection.

**Why this priority**: Tournaments cannot generate brackets or run matches until participants and teams are registered and checked in, including children and elders participating via Guest profiles.

**Independent Test**: Can be fully tested by having a regular member self-register for an open Solo category, having an Organizer assemble a Doubles or Team entry including a Guest participant, checking participants in (including while offline and then reconnecting), and confirming the registration list accurately reflects statuses and seed numbers without exposing any private contact details publicly.

**Acceptance Scenarios**:

1. **Given** a published festival category with registration open, **When** a signed-in Member registers themselves for a Solo category (or creates a Doubles/Team entry by entering a team name and adding Directory-opted-in teammates or typed teammate roster labels), **Then** their registration is recorded with status Registered and appears in the category participant list without exposing non-opted-in members.
2. **Given** a category where registration is closed or maximum capacity is reached, **When** a regular Member attempts to self-register, **Then** the system prevents self-registration and displays a clear bilingual message; an Organizer may still manage entries administratively.
3. **Given** an Organizer or assigned Scorer at the venue (online or offline), **When** they register a walk-in Guest participant into a category and mark them Checked In, **Then** the registration succeeds immediately on the device, queues for sync if offline, and displays the participant's display name (and never their phone, email, address, or date of birth) on public category views.
4. **Given** a participant is already registered in a category, **When** they or an Organizer attempts to register the same participant/team in the same category again, **Then** the system prevents duplicate active registrations.

---

### User Story 3 - Hybrid Fixtures: Knockout Brackets, Round-Robin Schedules & Manual Matches (Priority: P1)

Organizers generate automatic Knockout brackets (with automatic BYE placement and winner auto-advancement) or Round-Robin league schedules (with auto-calculated points tables), and Organizers or Scorers can also log ad-hoc Manual matches on the fly. Visitors and participants view full horizontal knockout trees and standings tables on desktop browsers and round-by-round swipeable/tabbed views on mobile devices.

**Why this priority**: Hybrid fixture support is a core requirement so formal tournaments run smoothly with auto-advancing brackets and live standings while informal or flexible rounds remain effortless to schedule manually.

**Independent Test**: Can be fully tested by generating a Knockout bracket for 5 participants (verifying 3 automatic BYEs and 3 rounds), completing a Round 1 match (verifying the winner automatically populates into the next round slot), and generating a Round-Robin schedule for 4 participants (verifying all 6 pairings are created and standings update automatically when results are recorded).

**Acceptance Scenarios**:

1. **Given** a Knockout category with 5 checked-in/registered participants (non-power-of-2), **When** an Organizer triggers Generate Knockout Bracket (using seeded or random order), **Then** the system creates an 8-slot bracket tree with 3 BYEs in Round 1, automatically advances BYE recipients into Round 2, and links every match to its next-round match.
2. **Given** an active Knockout bracket match, **When** a Scorer or Organizer marks the match Completed with a winner (or Walkover), **Then** the winner is automatically placed into the corresponding side of the linked next-round match.
3. **Given** a Round-Robin category with 4 participants, **When** an Organizer triggers Generate Round-Robin Schedule, **Then** all unique head-to-head pairings are created and a live Standings table computes Played, Won, Drawn, Lost, Score Difference, and Points as matches are completed.
4. **Given** any category using Manual format (or when an Organizer/Scorer adds an extra match), **When** an Organizer or Scorer selects two registered sides, sets a round label and optional court/table, and saves, **Then** the match appears immediately in the category match list.
5. **Given** a published Knockout or Round-Robin category, **When** a visitor opens it on a desktop screen vs. a mobile phone, **Then** desktop renders a horizontal bracket tree and full multi-column standings table, while mobile renders round-by-round selectable tabs and a horizontally scrollable standings table with a sticky participant column.

---

### User Story 4 - Offline-Capable Touch Match Scoring Across All Game Templates (Priority: P1)

Assigned Scorers and Organizers score matches on mobile phones or laptops—even with zero internet connectivity—using touch-friendly, template-specific scorecards for Sets & Points (Carrom, Badminton, Table Tennis), Win/Draw/Loss (Chess), Cricket Innings (Cricket), and Generic Score (Admin-added games). Edits save locally immediately, sync automatically when connectivity returns, and surface concurrent edits in the Admin Conflict Review Log.

**Why this priority**: Courtside offline scoring is the primary operational workflow during live community sports events; scorers must never lose points or stall when venue connectivity drops.

**Independent Test**: Can be fully tested by downloading a festival for offline use, going offline, opening one match of each template type (`SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`), recording scores, reloading the page while still offline to confirm persistence, completing a match, and reconnecting to verify sync, winner propagation, and conflict logging when two devices edit the same match concurrently.

**Acceptance Scenarios**:

1. **Given** a Scorer opens a Carrom, Badminton, or Table Tennis match (`SETS_POINTS`), **When** they tap large `+` / `-` touch controls across sets/boards (and optional Carrom Queen indicator if enabled), **Then** set scores and sets won update live, save immediately to local storage, and display a clear winner summary upon completion.
2. **Given** a Scorer opens a Chess match (`WIN_DRAW_LOSS`), **When** they select an outcome (`1–0`, `½–½`, or `0–1`) and termination reason (such as Checkmate, Resignation, Timeout, or Stalemate), **Then** the match result and winner (or draw state) are recorded and saved locally.
3. **Given** a Scorer opens a Cricket match (`CRICKET_INNINGS`), **When** they enter toss details, runs/wickets/overs for each innings, optional Player of the Match, and top performers, **Then** the system computes a clear human-readable result summary (such as margin in runs or wickets) and saves locally.
4. **Given** a Scorer opens a custom Admin-added game match (`GENERIC_SCORE`), **When** they enter scores for both sides in the configured score unit, **Then** the winner is determined according to whether higher or lower score is better (or draw if allowed) and saved locally.
5. **Given** a Scorer loses network connectivity mid-match, **When** they save drafts or complete the match and reload the app offline, **Then** all recorded scores remain intact, the Sync Status indicator shows pending edits, and once connectivity returns the scores synchronize cleanly (raising a reviewable sync conflict if another device concurrently modified the same match fields).
6. **Given** a Scorer scoped to a specific festival or module, **When** they attempt to score a match outside their assigned scope, **Then** the system denies the modification with a clear permission error.

---

### User Story 5 - Offline Festival Pre-Caching & Casual Match Logging (Priority: P2)

Organizers, Scorers, and Spectators can download a festival's modules, categories, registrations, and matches to their device ahead of event day ("Make Available Offline") so they can browse brackets and score matches without internet. Separately, any signed-in community member can log standalone friendly/casual matches outside formal festivals (in the dedicated Casual Match area) using the same scoring templates.

**Why this priority**: Pre-caching makes offline event-day readiness one tap away, while Casual match logging keeps the community engaged year-round between annual festivals.

**Independent Test**: Can be fully tested by clicking "Make Available Offline" on a published festival, going offline, navigating through the festival's modules, brackets, and standings from cache; and by signing in as a regular Member, logging a casual Carrom or Chess match from the Casual section, and verifying it appears on the Casual board without polluting formal festival standings.

**Acceptance Scenarios**:

1. **Given** an authenticated or public user viewing a festival page while online, **When** they tap "Make Available Offline", **Then** the festival's modules, categories, participant names, and matches are cached locally and the button transitions to an "Available Offline" indicator (with refresh/remove controls in the Sync Drawer).
2. **Given** a system-managed Casual bucket exists outside formal festivals, **When** any signed-in Member opens the Casual section and logs a new casual match (with Side A defaulting to themselves, Side B picked from Directory-opted-in members or entered as a quick opponent name, and entering the score), **Then** the match is saved under the Casual bucket (supporting offline queueing), appears in the Casual match feed without appearing in formal festival listings, and can later be edited or cancelled only by its creator or an Admin/Organizer.
3. **Given** a public visitor opens the Casual section, **When** they browse recent casual matches, **Then** they see game types, participant display names, scores, and winners, with zero private member contact information exposed.

---

### User Story 6 - Bilingual (`en` / `hi`) & Responsive Parity Across All Sports Screens (Priority: P2)

All festival management screens, public event/module views, brackets, standings tables, touch scorecards, and casual match flows work seamlessly in both English (`en`) and Hindi (`hi`) and adapt cleanly between desktop web and mobile PWA viewports.

**Why this priority**: The community includes Hindi-first families, elders, and mobile-only courtside scorers; bilingual and dual-experience usability is a core constitution principle.

**Independent Test**: Can be fully tested by toggling between English and Hindi across the Festival Hub, Module/Bracket view, Match Scorer, Casual feed, and Workspace Festival Builder on both mobile and desktop viewports, confirming all UI labels translate cleanly while user-entered titles and participant names remain verbatim.

**Acceptance Scenarios**:

1. **Given** a user switches the language toggle to Hindi (`/hi/...`), **When** they browse Festivals, Brackets, Standings, Casual Matches, or the Match Scorer, **Then** all navigation labels, template labels, round headings, status badges, validation errors, and empty states render in Hindi with zero untranslated keys, while user-entered festival titles, team names, and notes remain exactly as entered.

---

### Edge Cases

- **Regenerating a bracket or schedule when matches already exist**: If an Organizer requests bracket or schedule generation for a category that already has unstarted (`SCHEDULED`) matches, the system requires explicit confirmation before replacing them; if any match in the category is already `IN_PROGRESS`, `COMPLETED`, or `WALKOVER`, automatic regeneration is blocked to protect live/recorded results.
- **Odd or small participant counts**: Generating a Knockout or Round-Robin schedule with fewer than 2 eligible participants is prevented with a clear validation message. Knockout brackets with non-power-of-2 counts (e.g., 3, 5, 6, 7, 9–15) automatically place BYEs in Round 1 and advance BYE recipients into Round 2 without requiring manual scoring.
- **Walkover or Cancelled matches in Knockout**: Marking a Knockout match as `WALKOVER` with a designated winner advances that winner to the next match just like a `COMPLETED` match; marking a match `CANCELLED` does not advance a winner and requires Organizer intervention if the bracket must continue.
- **Offline completion of Knockout match followed by sync**: When a Scorer completes a Knockout match offline, the local view reflects the completed match and winner immediately; upon sync, the server validates and advances the winner into the linked next-round match (and the next pull updates all devices).
- **Incomplete or invalid score payloads**: Submitting negative scores, wickets exceeding team size minus 1 (or overs beyond valid cricket over notation such as `.6` balls), or completing a Knockout match as a Draw when a winner is required is rejected with clear, localized validation feedback.
- **Concurrent offline scoring of the same match**: If two Scorers edit the same match offline and sync later, the system merges fields by timestamp, records a reviewable `SyncConflict` for Admins/Organizers, and preserves both snapshots without silently losing either scorer's entry.
- **Guest profile claimed after participating in matches**: When a Guest participant who has existing registrations, team memberships, and match history is later claimed or merged into a signed-up member account, all of their past registrations, teams, and match records remain linked to the canonical member profile.
- **Public privacy enforcement**: Unpublished festivals, private member fields (phone, email, address, date of birth), and Guest claim codes are never included in public festival, bracket, standings, or casual match views.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST allow Admins and Organizers to create, edit, and publish/unpublish Festivals with title, URL slug, optional description, start/end dates, venue, and lifecycle status (`DRAFT`, `OPEN_FOR_REGISTRATION`, `LIVE`, `COMPLETED`, `ARCHIVED`).
- **FR-002**: System MUST maintain a single system-managed Casual bucket festival (hidden from formal festival listings) to house standalone casual matches logged outside formal festivals.
- **FR-003**: System MUST allow Admins and Organizers to create, edit, and reorder Activity Modules within a Festival, supporting Game modules with four scoring templates: `SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, and `GENERIC_SCORE`, plus one-click starter presets for Carrom, Badminton, Table Tennis, Chess, and Cricket.
- **FR-004**: System MUST allow Admins and Organizers to configure template-specific parameters (such as unit label, best-of count, points to win, Carrom queen tracking, draw allowance, points per win/draw/loss, overs per side, players per team, score unit, and higher/lower-is-better direction) directly from the UI without code deployments.
- **FR-005**: System MUST allow Admins and Organizers to create and manage Event Categories under any Activity Module with name, entry type (`SOLO`, `DOUBLES`, `TEAM`), fixture format (`MANUAL`, `KNOCKOUT`, `ROUND_ROBIN`), optional age-group and gender filters, optional participant cap, and registration open/closed toggle.
- **FR-006**: System MUST allow authenticated Members to self-register for open Solo categories and to create/register Doubles or Team entries by entering a team name and adding teammates from Directory-opted-in members or typing teammate names as roster labels (without exposing non-opted-in members), while enforcing registration open state, participant caps, and uniqueness (no duplicate active registration for the same member/team in a category).
- **FR-007**: System MUST allow Organizers and scoped Scorers to register any existing Member or walk-in Guest participant, assemble/edit Teams, assign optional seed numbers, and update registration check-in/withdrawal/disqualification status, including offline queueing for walk-in registrations and check-ins.
- **FR-008**: System MUST support three hybrid fixture modes per category:
  - `MANUAL`: Organizers and scoped Scorers can create matches on demand by picking two registered sides, a round label, optional schedule time, and court/table label.
  - `KNOCKOUT`: Organizers can auto-generate a single-elimination bracket from eligible registrations (including `REGISTERED` and `CHECKED_IN` by default, with an optional `CHECKED_IN`-only toggle, always excluding `WITHDRAWN` and `DISQUALIFIED`; honoring `seed_number` when set and randomizing unseeded entries) with automatic BYE placement for non-power-of-2 counts, automatic Round 1 BYE advancement, and automatic winner propagation to the linked next-round match upon match completion or walkover.
  - `ROUND_ROBIN`: Organizers can auto-generate all unique round-robin pairings from eligible registrations (using the same `REGISTERED`+`CHECKED_IN` default and optional `CHECKED_IN`-only toggle) and display a live Standings table calculating Played, Won, Drawn, Lost, Score Difference, and Points.
- **FR-009**: System MUST prevent automatic bracket or schedule regeneration if any match in that category has already started (`IN_PROGRESS`), completed (`COMPLETED`), or been awarded via `WALKOVER`, and require explicit confirmation when replacing unstarted (`SCHEDULED`) matches.
- **FR-010**: System MUST provide an offline-capable, touch-friendly Match Scorer that adapts its controls and validation to the module's scoring template (`SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`), supporting both `Save Draft` (`IN_PROGRESS`) and `Complete Match` (`COMPLETED` / `WALKOVER`).
- **FR-011**: System MUST persist all offline match score updates, walk-in registrations, check-ins, and casual matches locally first and synchronize them through the idempotent offline sync engine, enforcing scoped RBAC (`ADMIN`, `ORGANIZER`, `SCORER`, `MEMBER`) on the server and creating a reviewable `SyncConflict` whenever concurrent offline edits modify overlapping fields.
- **FR-012**: System MUST enforce scoped authorization strictly via `RoleAssignment`: Global Admins and Festival Organizers manage festivals/modules/categories/brackets within their scope; Scorers create/score matches and check in participants only within their assigned festival or module scope; Members can register themselves and log casual matches; Public Visitors have read-only access solely to published festivals and the published casual board.
- **FR-013**: System MUST provide a "Make Available Offline" action on festivals that pre-caches the festival's modules, categories, teams, participant display info, and matches locally for offline viewing and scoring, with status and refresh/clear controls in the Sync Drawer.
- **FR-014**: System MUST allow any authenticated Member to log a standalone casual match under the system Casual bucket (defaulting Side A to the signed-in member, selecting Side B from Directory-opted-in members' display name/age group only or typing a quick opponent name without exposing non-opted-in members, and recording the score), restrict editing/cancelling a casual match to its creator or Admins/Organizers, and display published casual matches on a dedicated Casual board separate from formal festivals.
- **FR-015**: System MUST deliver responsive dual-experience views: desktop horizontal knockout bracket tree, multi-column standings tables, and workspace management views on large screens, alongside mobile round-by-round bracket tabs, horizontally scrollable standings with sticky participant names, and large touch-friendly (`≥ 56×56px`) courtside score buttons on small screens.
- **FR-016**: System MUST never expose private member fields (phone, email, address, date of birth, or Guest claim codes) on public festival, module, bracket, standings, match, or casual match views—displaying only participant/team display names, avatars, and age-group context.
- **FR-017**: System MUST provide complete English (`en`) and Hindi (`hi`) UI translation parity for all festival, game template, bracket, standings, scoring, and casual match screens while preserving user-entered content verbatim.
- **FR-018**: System MUST replace the Slice 00 placeholder preview content on the Home and Events pages with live published festivals, game modules, and recent match results (with clear bilingual empty states when no festivals are published yet).

### Key Entities

- **Festival**: Top-level community event container (title, slug, dates, venue, published flag, lifecycle status, and system casual-bucket indicator). Contains multiple Activity Modules.
- **Activity Module**: A specific sport or game discipline within a Festival (name, slug, kind, scoring template type, template configuration rules, rules summary, display order). Contains multiple Event Categories.
- **Event Category**: A division within an Activity Module (name, entry type: Solo/Doubles/Team, fixture format: Manual/Knockout/Round-Robin, optional age-group/gender filters, max participants, registration open flag). Receives Event Registrations and owns Matches.
- **Team & Team Member**: A named group of participants registered together for Doubles or Team categories, with optional captain designation, linked member/guest profiles or typed teammate roster labels, and per-member role labels.
- **Event Registration**: Links a Member (for Solo) or Team (for Doubles/Team) to an Event Category, tracking registration status (`REGISTERED`, `CHECKED_IN`, `WITHDRAWN`, `DISQUALIFIED`), optional seed number, and who registered them.
- **Match**: A head-to-head game fixture within an Event Category (round label, optional bracket position and linked next match, scheduled time, court/table label, Side A and Side B registrations, template-validated score payload, winner registration, draw flag, status, notes, recorder, and offline sync version/field timestamps).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An Organizer can create a new festival, add at least 2 game modules (one preset and one custom Generic Score game), create categories, and publish the festival in under 3 minutes without technical assistance.
- **SC-002**: Generating a Knockout bracket for any participant count from 2 to 64 completes in under 2 seconds with 100% accurate BYE placement and automatic winner advancement upon match completion.
- **SC-003**: Generating a Round-Robin schedule and recalculating standings after match completion produces 100% accurate Played/Won/Drawn/Lost/Difference/Points values across all game templates.
- **SC-004**: A Scorer can download a festival for offline use, disconnect from the network, score and complete at least 1 match across each of the 4 game templates, reload the app while offline with 0 data loss, and sync 100% of queued mutations upon reconnection.
- **SC-005**: Concurrent offline edits to the same match from two different devices are detected 100% of the time and surfaced in the Admin Conflict Review Log without silently discarding either scorer's payload.
- **SC-006**: 100% of public festival, bracket, standings, match, and casual match responses omit private member fields (phone, email, address, date of birth, and claim codes), verified by automated privacy checks.
- **SC-007**: 100% of UI strings across all new Slice 03 screens have matching English and Hindi translations with zero missing keys, and all screens pass responsive usability checks on both desktop (`≥ 1024px`) and mobile (`< 768px`) viewports.

## Assumptions

- **Existing Auth, Roles & Guest Profiles (Slice 01)**: Authentication (Google Sign-In and Email 6-digit OTP), `MemberProfile`, Guest walk-in profiles (`MOC-XXXX` claim codes), and scoped `RoleAssignment` (`ADMIN`, `ORGANIZER`, `SCORER`, `JUDGE`, `MEMBER`) are already built and reused directly.
- **Existing Offline Sync Engine (Slice 02)**: Local offline storage, outbox queueing, Sync Status Pill, Sync Drawer, delta sync push/pull, and the Admin Conflict Review Log are already built; Slice 03 plugs Match and Registration sync handlers into this existing engine rather than building a separate sync mechanism.
- **Cultural Modules Deferred to Slice 04**: While `ActivityModule` supports a `kind` distinction (`GAME` vs. `CULTURAL` vs. `OTHER`), Cultural performance lineups (`PerformanceEntry`), Judge Rubric scoring (`JudgeScore`, `JUDGE_RUBRIC`), and `PARTICIPATION` mode are explicitly scoped to Slice 04.
- **Cricket Scoring Scope**: Consistent with the Constitution, Cricket scoring records practical match/innings summaries (toss, runs, wickets, overs, result text, Player of the Match, and top performers) rather than live ball-by-ball streaming.
- **Round-Robin Tie-Breaking Default**: Default Round-Robin standings sort by Points (descending), then Score Difference (descending), then Wins (descending), then alphabetical participant/team name.
- **Default Casual Match Visibility**: Casual matches logged in the system Casual bucket are visible on the public Casual board immediately upon sync, showing only display names, avatars, and age-group context (never private contact details).
- **WhatsApp OG Preview Cards & Production Hardening Deferred to Slice 05**: Basic public festival/module/bracket/casual browsing ships in Slice 03; rich WhatsApp Open Graph image/metadata polish and production deployment hardening remain in Slice 05.
