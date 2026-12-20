# Feature Specification: Registration Caps, Excel Round-Trip, and Parallel Live Operations

**Feature Branch**: `024-registration-caps-live-ops`

**Created**: 2026-12-21

**Status**: Draft (clarified; ready for planning)

**Input**: User description: "Make long activity lists on the registration form shrinkable by an arrow or accordion; enforce per-person participation caps of at most 2 distinct sports/games plus 1 cultural event (preventing the same person from bypassing limits via repeat submissions); add a clear Registration Open / Registration Closed button leading into bracket creation; support Excel import and export for both registrations and brackets; design a parallel duration-based dynamic event-day schedule (starting dynamically when participants arrive, supporting a mid-day lunch break and resume); add a Mark Live switch per game/event to control active editing and public/TV display; and retire or consolidate irrelevant/redundant workspace modules."

## Why

Once real community members begin registering for an event with many sports and cultural activities, four practical problems surface immediately:

1. **Overwhelming registration lists:** Showing every group of every sport and cultural event fully expanded on a phone creates a very long scroll, and games without groups yet look broken and unclickable.
2. **Unchecked multi-event sign-ups:** Without clear per-person caps, a single participant can tick every sport and cultural event (or submit multiple times with the same details), causing severe schedule collisions across parallel courts and unfair crowding.
3. **Fragmented lifecycle & spreadsheet friction:** Organizers currently juggle multiple separate registration switches instead of one clear **Open Registration / Close Registration** flow into bracket building. They also need clean Excel export and import not only for registrations, but for brackets/draws as well, so they can review, print, adjust offline, and bring brackets back cleanly.
4. **Rigid clocks don't survive real event days:** Community events rarely start at the exact printed minute, multiple sports and stage items run **in parallel**, and everything pauses for a shared **lunch break** before resuming. Organizers need duration-based schedules that anchor to the actual start and lunch-resume moments, paired with a single **Mark Live** switch per activity that exposes an active game/event for scoring, editing, and public/TV display while keeping non-live activities clean and protected.

## Clarifications

### Session 2026-12-21

- **Q1 (Multiple groups inside the same sport):** Allow multiple groups within the same sport (for example, entering both Singles and Doubles in one sport counts as **1** of the participant's 2 allowed distinct sports, so they can still pick a 2nd distinct sport).
- **Q2 (Parallel timing track granularity):** 1 parallel track per Activity/Game by default (fast automatic setup), with the option to add extra named courts/stations under an activity when multiple courts or tables run simultaneously (for example, Court 1 and Court 2).
- **Q3 (Edit policy when an activity is not marked LIVE):** Lock active score, lineup, and rubric editing for Scorers and Judges when an activity is Upcoming or Completed; allow Organizers and Admins to override with an explicit confirmation prompt (so typos can be fixed without putting a finished game back on the Live TV banner).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Compact Collapsible Picker & Per-Person Participation Caps (Priority: P1)

When a visitor opens the public registration form on a phone or computer, the **Select activities** section stays compact and easy to scan:
- Each sport/game and cultural event appears as a **collapsible card with a clear expand/collapse arrow** (collapsed by default when multiple activities exist), displaying the activity name, whether it is a Sport or Cultural Event, how many groups are inside, and a highlighted badge showing how many groups are currently selected inside it.
- Any activity that currently has zero open groups either displays a clear plain-language note (*"No groups open yet"*) instead of looking like an empty unclickable box, or stays clearly marked as unavailable.
- A live **selection counter** at the top of the activity picker shows the participant's allowance — defaulting to **up to 2 distinct sports/games + up to 1 cultural event** (configurable per event by the organizer).
- Once the visitor has selected 2 distinct sports (or 1 cultural event), unselected remaining sports (or cultural events) clearly show *"Limit reached"* and cannot be ticked until they uncheck an earlier choice. Entering multiple eligible groups within the **same** allowed sport (such as Singles and Doubles of that sport) counts as **1** distinct sport toward the 2-sport limit.
- **Repeat-submission protection:** A person cannot bypass the cap by submitting the form twice with the same details (name + father's/husband's name, village/unit, or mobile). The system checks existing active entries and pending requests for the same participant in that event before finalizing, preventing silent cap bypasses while keeping other participants' private data hidden.

**Why this priority**: Needed immediately while public registration is open so families can actually navigate the form comfortably on phones and nobody floods every sport and stage event.

**Independent Test**: Open a published event with 5 sports (4 groups each) and 3 cultural events on a phone. Verify all activity cards start collapsed with expand arrows; expand Sport A and select a group, expand Sport B and select a group, verify Sport C cannot be selected with a clear *"2 of 2 sports selected"* message; expand Cultural Event 1 and select a group, verify Cultural Event 2 cannot be selected; submit successfully; then submit a second form with the exact same person's name and phone selecting Sport C and verify it is NOT auto-added and is flagged/blocked for exceeding the 2-sport limit.

**Acceptance Scenarios**:

1. **Given** a published event has 8 activities with multiple groups each, **When** a visitor opens the registration form, **Then** each activity card is collapsed by default with a clear arrow button, group count, and selected-count badge, and tapping the header smoothly expands or collapses its groups.
2. **Given** an event has limits set to 2 distinct sports and 1 cultural event, **When** a visitor selects groups in 2 different sports and 1 cultural event, **Then** the live counter shows `2 / 2` sports and `1 / 1` cultural events, and unselected other sports and cultural events are visibly disabled with a plain-language limit note.
3. **Given** a participant is already registered in 2 sports for the event, **When** someone submits another registration with the same participant details selecting a 3rd sport, **Then** the 3rd sport is never auto-added to the official list and is flagged with an *Entry limit exceeded* warning for organizer review (or rejected if staff do not explicitly override).
4. **Given** an activity has zero open groups configured, **When** a visitor views the registration form, **Then** the activity displays a clear plain-language *"No groups open yet"* message instead of an empty box.
5. **Given** an organizer wants different limits for a specific event (such as 3 sports + 2 cultural events, or unlimited), **When** they update the event's registration limit settings, **Then** both the public form and review checks immediately reflect the updated limits.

---

### User Story 2 - One-Tap "Open / Close Registration" Lifecycle Control (Priority: P1)

At the top of the Event Workspace, an organizer sees a single, unmistakable lifecycle control showing the event's current phase (**Draft → Registration Open → Registration Closed → Live Event → Finished**) with one primary action button:
- **Open Registration**: Makes the event ready to accept public entries via the shareable registration link in one tap (without having to hunt across multiple buried switches).
- **Close Registration**: Displays a brief pre-close check (showing counts of any waiting requests or unpaired doubles entries) and, upon confirmation, immediately stops all public intake submissions, shows a clear *"Registrations are closed"* notice to visitors, and guides the organizer straight into **Bracket Creation** (and Verification Summary).
- Organizers can still reopen registration later if needed, and staff can still approve pending requests, pair doubles, or add late walk-ins manually after public registration closes.

**Why this priority**: Replaces four overlapping settings with one clear button that matches the exact operational boundary between pre-registration and bracket building.

**Independent Test**: Open an event in Workspace, click **Open Registration**, confirm the public registration link accepts a submission; return to Workspace, click **Close Registration** (seeing the count of waiting/unpaired entries in the confirm dialog), confirm, verify the public link now shows *"Registrations are closed"*, and verify a clear **"Next step: Create Brackets"** prompt takes the organizer straight into Draws/Brackets.

**Acceptance Scenarios**:

1. **Given** a published event with registration closed, **When** an organizer taps **Open Registration**, **Then** public registration opens immediately and the shareable link becomes active without needing to change any secondary toggle.
2. **Given** an event with registration open and 3 waiting requests, **When** the organizer taps **Close Registration**, **Then** a confirmation dialog shows the 3 waiting requests and any unpaired doubles count; upon confirming, public intake closes immediately and the event moves to the **Registration Closed** stage with a direct prompt to build brackets.
3. **Given** registration is closed, **When** a visitor opens the public registration link, **Then** they see a clear bilingual message that registrations are closed and a link back to the event page (while existing receipt status lookups continue working).
4. **Given** registration is closed, **When** an organizer needs to handle a late entry or merge a waiting request, **Then** staff review, manual entry, and bracket editing remain fully usable.

---

### User Story 3 - Excel Export & Import for Both Registrations and Brackets (Priority: P2)

Organizers frequently check lists on paper, share clean sheets with volunteers, or adjust draws offline in spreadsheets. The Event Workspace provides full Excel round-trip support for both **Registrations** and **Brackets**:
- **Export Registrations (Excel):**
  - Download an Excel workbook (`.xlsx`) for the whole event (organized cleanly with summary + per-activity or unified registration rows) or for a single group.
  - Provide two explicit export modes: **Staff Check Sheet** (authorized staff only, including contact & identity columns) and **Public-Safe Sheet** (display name, village/unit, group, pair/team name, and *Looking for partner* status only — strictly zero phones, dates of birth, father's/husband's names, or districts).
- **Import Registrations (Excel):**
  - Existing bulk Excel registration import continues working and additionally checks the event's per-person sports/cultural entry limits, flagging any row that exceeds the cap in the preview before saving.
- **Export Brackets / Draws (Excel):**
  - Download a clean Excel workbook (`.xlsx`) for any single group's bracket/draw — or one multi-sheet workbook for the entire event — containing round labels, match numbers, Side A, Side B (including BYEs), pair/team names, current status, and recorded winners/scores.
  - Exported bracket files strictly omit private participant contact information.
- **Import Brackets / Draws (Excel):**
  - Download a ready-to-fill bracket template (or edit an exported bracket sheet) and upload it back into a group's Draw screen.
  - Before saving, the preview validates every participant/team name against the group's registered entries, flags unknown names, duplicate placements, missing registered entries, or invalid round structure, and blocks accidental overwrite if the bracket is already locked or has completed matches unless explicitly unlocked.

**Why this priority**: Organizers rely heavily on Excel for offline checks, volunteer distribution, and manual seeding/bracket tweaks before locking draws.

**Independent Test**: Export an event's registrations in both Public-Safe and Staff modes (verifying zero private fields in the Public-Safe file); export a category's generated bracket to `.xlsx`, swap two first-round players in Excel, re-import it, confirm the preview validates cleanly with zero errors, save, and verify the updated bracket matches the Excel sheet; then upload a sheet with one unknown player name and verify the preview flags the exact row without modifying the existing bracket.

**Acceptance Scenarios**:

1. **Given** an event with approved registrations across multiple activities, **When** an organizer taps **Export Registrations (Public-Safe)**, **Then** an `.xlsx` workbook downloads containing display names, village/unit, activity/group, and partner status with zero phone numbers, emails, addresses, dates of birth, father's/husband's names, or districts.
2. **Given** an event with a 2-sport + 1-cultural-event cap, **When** an organizer uploads a registration Excel sheet where one person is entered in 3 sports, **Then** the import preview clearly highlights the limit-exceeded warning on that row before saving.
3. **Given** a group has a generated bracket, **When** the organizer taps **Export Bracket**, **Then** an `.xlsx` workbook downloads showing each round, match number, Side A, Side B, BYE slots, and current scores/winners with zero private contact data.
4. **Given** an organizer edits first-round pairings in an exported bracket `.xlsx` and uploads it via **Import Bracket**, **Then** the preview displays the parsed rounds and matches, confirms all names match active registered entries in that group, and updates the draft draw cleanly upon confirmation.
5. **Given** an uploaded bracket `.xlsx` contains an unregistered player name, places the same player twice in Round 1, or targets a locked bracket with completed matches, **When** previewed, **Then** the system highlights the exact errors clearly and blocks saving until resolved or unlocked.

---

### User Story 4 - Parallel Duration-Based Dynamic Event-Day Schedule with Lunch Break (Priority: P2)

Because participants arrive on their own time and multiple sports and stage activities run **in parallel**, organizers schedule event day using **ordered queues + durations** instead of brittle fixed clock times:
- **Parallel Tracks:** Every running activity automatically gets **1 parallel track** by default, and organizers can optionally add extra named courts/stations under the same activity (for example, Court 1 and Court 2 running simultaneously). Each track holds an ordered queue of matches, rounds, or cultural performance blocks, where each item carries an estimated duration in minutes (defaulting from a quick per-group setting like *"15 min per match"* or *"5 min per stage item"*, editable per item).
- **Shared Event-Wide Breaks (Lunch Break):** Organizers place one or more shared break blocks (such as a **60-minute Lunch Break**) into the day plan. Every parallel track pauses during Lunch and resumes cleanly afterward.
- **Dynamic Start & Real-Time Recalculation:**
  - Before the event starts, the schedule shows planned sequence and durations (or tentative estimates relative to a target start).
  - When participants are actually ready, the organizer taps **Start Event** (or **Start Track** for an individual court/stage) at the real clock time (e.g., `9:42 AM`). The system immediately calculates live projected start and end times for every upcoming match/item across all parallel tracks.
  - When breaking for lunch, tapping **Start Lunch** pauses all active tracks; tapping **Resume After Lunch** anchors the afternoon session to the actual resume clock time and recalculates every afternoon match/performance automatically.
  - When a match finishes early or runs long, organizers can tap **Recalculate / Shift** (or have completion automatically update the next item's projected start) so displayed times always reflect reality.
- **Public & TV View:** The event's **Schedule** page (and venue **TV Display**) displays all parallel tracks side by side (cards on phones, columns on desktop/TV), clearly distinguishing **Live Now**, **Up Next**, **Lunch Break**, and **Estimated times**.

**Why this priority**: Directly solves the real-world timing problem where rigid schedules become useless after a 30-minute morning delay or a shifted lunch break.

**Independent Test**: Set up 3 parallel tracks (Sport A with 3 matches × 15 min, Sport B with 2 matches × 20 min, Cultural Event with 4 items × 5 min) plus a 60-minute Lunch Break after Round 1. Tap **Start Event** at a live time `T`, verify all 3 tracks compute projected times starting from `T` in parallel; trigger **Start Lunch**, wait/simulate a 15-minute shift, tap **Resume After Lunch**, verify all afternoon items across all 3 tracks shift automatically; confirm the public Schedule page displays the updated live timetable cleanly on both mobile and desktop.

**Acceptance Scenarios**:

1. **Given** an event has 3 parallel activities with durations configured, **When** an organizer taps **Start Event** at `9:40 AM`, **Then** every parallel track immediately computes projected start/end times for its queued matches and items starting from `9:40 AM` without manual time entry per match.
2. **Given** parallel tracks are running and a Lunch Break is configured, **When** the organizer taps **Start Lunch** and later taps **Resume After Lunch** at `2:15 PM`, **Then** all afternoon items across every parallel track automatically recalculate from `2:15 PM` onward, and public visitors see a clear *"Lunch Break"* banner while paused.
3. **Given** a match in Track 1 runs 10 minutes longer than its planned duration, **When** it completes (or the organizer taps **Shift Track**), **Then** subsequent items in Track 1 shift forward by 10 minutes automatically while independent Track 2 remains accurate.
4. **Given** a visitor opens the event's **Schedule** page on a phone, **Then** they see live parallel tracks as clean stacked cards with **Live Now**, **Up Next**, estimated times, and zero private contact details.
5. **Given** the organizer has weak or offline internet on event day, **When** they tap **Start Event**, **Start Lunch**, or **Resume**, **Then** the action saves locally immediately and syncs cleanly when reconnected.

---

### User Story 5 - "Mark Live" Operational Switch per Game / Event (Priority: P2)

Inside the Event Workspace, every activity has a clear **Live State** (**Not Started / Upcoming**, **LIVE**, **Completed**) controlled by a prominent **Mark Live / End Live** toggle:
- **Public & TV Exposure:** Only activities marked **LIVE** appear in the **Live Now** spotlight on the public event page, live banners, and the venue TV display; upcoming and finished activities stay cleanly organized in their own sections.
- **Active Editing Exposure:** Marking an activity **LIVE** exposes it in staff scoring, lineup, and judging views for active event-day edits. When an activity is **Upcoming** or **Completed** (not marked LIVE), assigned Scorers and Judges are blocked from editing scores, lineups, or rubrics with a clear notice, while Organizers and Admins can still perform post-game fixes via an explicit confirmation override (without putting a finished game back on the Live TV banner).
- **Multi-Activity Parallel Live:** Because activities run in parallel, organizers can mark multiple sports and cultural events **LIVE** at the same time (e.g., 3 sports + 1 cultural stage all active simultaneously), and mark each one **Completed** independently as it wraps up.

**Why this priority**: Gives the organizing team one clean "on-air" switch per game/event so accidental early edits don't happen and spectators/TV screens immediately focus on what is actually happening right now.

**Independent Test**: Leave Sport A as *Upcoming*, mark Sport B as *LIVE*, and mark Sport C as *Completed*. Verify the public event hub and TV display spotlight Sport B under *Live Now*; verify a Scorer sees Sport B ready to edit while Sport A and Sport C are locked/hidden from active scoring; toggle Sport A to *LIVE* while offline and confirm it works locally and syncs upon reconnect.

**Acceptance Scenarios**:

1. **Given** an event has 5 activities, **When** an organizer marks 2 sports and 1 cultural event as **LIVE** simultaneously, **Then** all 3 appear in the public **Live Now** spotlight and venue TV screen while the other 2 remain labeled *Upcoming*.
2. **Given** an activity is marked **Upcoming** (not live), **When** an assigned Scorer or Judge opens it, **Then** active score/rubric editing is locked with a clear message (*"Waiting for organizer to mark this activity Live"*).
3. **Given** an activity finishes and the organizer marks it **Completed**, **Then** it leaves the **Live Now** spotlight, displays its final results/winners publicly, and protects scores from accidental edits.
4. **Given** an organizer toggles **Mark Live** or **End Live**, **Then** the change records who acted and when in the activity history and syncs cleanly if performed offline.

---

### User Story 6 - Workspace & Navigation Streamlining (Priority: P3)

To eliminate confusion from earlier incremental builds, the organizer experience is consolidated around the single Event Workspace:
- **Unified Registration Control:** Replace competing registration switches with the single **Open / Close Registration** button from User Story 2; keep optional advanced rules (scheduled open/close dates, member-only join mode) inside a collapsible *Advanced settings* drawer.
- **Retire / Redirect Redundant Workspace Pages:** Consolidate duplicate or superseded staff entry points (duplicate event/festival lists, duplicate member/people pages, and standalone legacy bracket/score pages replaced by the Event Workspace) into clean redirects pointing to the unified Event Workspace and Members Register so old bookmarks never break while the workspace menus stay minimal and clear.
- **Keep Non-Tournament Tools Out of the Way:** Keep year-round casual match logging and standing club teams out of the primary tournament-management flow so a 1–2 person organizing team sees only what matters for running the event.

**Why this priority**: Keeps the product feeling like one simple, cohesive tool rather than a collection of overlapping features from earlier milestones.

**Independent Test**: Sign in as an Organizer, navigate through the Workspace from top to bottom, verify there is exactly one place to manage events, one place to manage people/imports, and one obvious Open/Close Registration control; visit legacy staff URLs and confirm they redirect cleanly without errors.

**Acceptance Scenarios**:

1. **Given** an organizer opens Workspace, **When** they look at the main navigation and event dashboard, **Then** no duplicate event or member sections appear, and one clear lifecycle bar guides them through Registration → Brackets → Schedule → Live → Winners.
2. **Given** a staff member visits an older bookmarked workspace path, **When** the page loads, **Then** they are redirected cleanly to the corresponding unified screen with zero broken pages.

---

### Edge Cases

- **Same name across different families with the 2-sport cap:** Two different community members who share the same full name (different father's/husband's name, village/unit, or phone) must NOT falsely block each other from registering for their own 2 sports + 1 cultural event.
- **Participant withdraws or is removed from a sport:** If an organizer removes a participant from one of their 2 sports (or rejects/undoes a request), that slot immediately frees up so they can enter a different sport.
- **Participant switches from "New entry" to "Add events" or "Correction":** An existing participant who registered in 1 sport can still use *Add events* to add their 2nd sport and 1 cultural event — and gets flagged only if their *combined* total would exceed 2 sports or 1 cultural event.
- **Event with only sports (no cultural events) or only cultural events:** The live cap counter only shows relevant buckets (or displays `0 / 1` cleanly without requiring a cultural pick).
- **Closing registration while someone has the form open:** If a visitor already loaded the registration page before the organizer clicked **Close Registration**, submitting returns a clear bilingual *"Registrations are now closed"* message without creating an entry.
- **Bracket import with BYEs, doubles pairs, or Hindi names:** Imported Excel brackets must preserve Devanagari/English names verbatim, handle `BYE` slots cleanly, and match combined doubles pair names accurately.
- **Lunch break triggered while a match is mid-game:** Starting Lunch pauses upcoming queued items across all parallel tracks without discarding in-progress scores or completed results; resuming recalculates only unstarted items.
- **Multiple days (e.g., Day 1 and Day 2):** Dynamic start/pause/resume must work cleanly across multi-day events (e.g., ending Day 1 and starting Day 2 at a fresh dynamic start time the next morning).
- **Privacy guarantee across all new views and exports:** Public-safe registration exports, bracket exports, live schedules, and TV screens must never expose phone numbers, emails, addresses, dates of birth, approximate ages, father's/husband's names, or districts — showing only display names, avatars, pair/team names, and village/unit locality context (Constitution II).
- **Zero hardcoded names:** No sport, cultural event, group, or community name may be hardcoded in application logic; sport vs. cultural classification comes purely from each activity's configured kind/type (Constitution III).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Collapsible Activity Picker):** On the public registration form, each activity/game MUST render inside a collapsible accordion card with a clear arrow toggle, activity type label (Sport vs. Cultural Event), group count, and selected-group count badge. Activities with zero open groups MUST display a clear bilingual *"No groups open yet"* notice instead of an empty box.
- **FR-002 (Configurable Per-Person Participation Caps):** Each event MUST support configurable maximum participation limits per person — defaulting to **2 distinct sports/games** and **1 distinct cultural/stage event**, with an option for organizers to adjust the numbers or remove limits per event. Selecting multiple eligible groups within the same sport (such as Singles and Doubles of one sport) MUST count as 1 distinct sport toward the sport limit.
- **FR-003 (Client & Server Cap Enforcement + Anti-Bypass):** The registration form MUST display a live cap counter and prevent selecting beyond the event's limits in a single submission. On submission and during staff review/bulk import, the system MUST count the participant's combined active entries and pending requests for the event (matched via normalized identity signals) so the same person cannot bypass limits via repeat submissions; excess submissions MUST NOT auto-add and MUST be flagged with a clear *Entry limit exceeded* warning (allowing explicit organizer override only during staff review).
- **FR-004 (Unified Registration Open / Close Lifecycle Control):** The Event Workspace MUST display a prominent event-stage bar with a single **Open Registration / Close Registration** button. Closing registration MUST show a confirmation summary of waiting requests and unpaired doubles, immediately disable public intake, and offer a direct next-step action into **Bracket Creation**. Legacy overlapping registration settings MUST be consolidated behind this control (with date windows and member-only options tucked under optional *Advanced settings*).
- **FR-005 (Registrations Excel Export & Cap-Aware Import):** Authorized staff MUST be able to export event or group registrations to `.xlsx` in either **Public-Safe** mode (display name, village/unit, activity/group, partner status — zero private contact details) or **Staff Check Sheet** mode (authorized staff only). Bulk Excel registration import MUST validate rows against the event's participation caps and display clear preview warnings before saving.
- **FR-006 (Brackets / Draws Excel Export & Validated Import):** Authorized staff MUST be able to export any group's bracket/draw (or all brackets of an event in one multi-sheet `.xlsx` workbook) with zero private contact data, and import a bracket/draw from `.xlsx` with a pre-save validation preview checking participant/team membership, duplicate placements, BYE handling, and locked-bracket safety guards.
- **FR-007 (Parallel Duration-Based Dynamic Schedule):** Organizers MUST be able to configure parallel event-day tracks (defaulting to 1 track per activity, with optional extra named courts/stations under an activity when multiple courts or tables run simultaneously) holding ordered items (matches, rounds, or cultural slots), editable durations in minutes, and shared event-wide break blocks (such as **Lunch Break**).
- **FR-008 (Live Dynamic Timing Controls & Public Timetable):** Organizers MUST be able to tap **Start Event** (or **Start Track**), **Start Lunch / Break**, **Resume**, and **Shift / Recalculate** at actual event-day clock times (including across multi-day sessions), dynamically calculating and updating projected start/end times for all unstarted items across parallel tracks. The public **Schedule** page and venue **TV Display** MUST render this live parallel timetable in English and Hindi with zero private contact details.
- **FR-009 ("Mark Live" Operational Switch):** Each activity MUST have a clear **Upcoming / LIVE / Completed** state toggled via **Mark Live / End Live** (supporting multiple activities live in parallel). Marking an activity **LIVE** MUST expose it in public **Live Now** sections and the venue TV display and unlock active event-day scoring, judging, and lineup editing. When an activity is not LIVE (Upcoming or Completed), Scorers and Judges MUST be blocked from editing with a clear bilingual notice, while Organizers and Admins MAY override with an explicit confirmation prompt to correct mistakes without re-enabling public LIVE status.
- **FR-010 (Offline-First Event-Day Operations & Audit Trail):** Toggling Registration Open/Closed, toggling **Mark Live / End Live**, and triggering dynamic schedule actions (**Start**, **Start Lunch**, **Resume**, **Shift**) MUST work offline-first with automatic conflict-audited sync on reconnect and record who acted and when in the event history (Constitution I).
- **FR-011 (Workspace Consolidation & Clean Redirects):** Redundant/legacy workspace routes and duplicate navigation controls MUST be consolidated into the single Event Workspace and Members Register with clean redirects preserving existing links, keeping non-tournament tools out of the primary event-management flow.
- **FR-012 (Privacy, Bilingual & Ease-of-Use Compliance):** All new screens, exports, schedule displays, and messages MUST provide complete English and Hindi parity in plain non-technical wording, ≥ 48 px touch targets, ≥ 16 px body text, mobile-first cards, zero hardcoded activity/community names, and strict adherence to Constitution II's field visibility rules.

### Key Entities

- **Event Participation Rules**: Per-event settings holding the registration lifecycle state (`Draft`, `Registration Open`, `Registration Closed`, `Live`, `Finished`), maximum distinct sports per person (default `2`), and maximum distinct cultural events per person (default `1`).
- **Bracket Spreadsheet Payload**: A structured workbook representation of one or more category draws containing round labels, match order, Side A, Side B (or `BYE`), pair/team references, and optional scores/winners, strictly excluding private member contact details.
- **Schedule Track & Timed Block**: A parallel event-day lane linked to an event (and activity/station) containing an ordered sequence of scheduled items (matches, rounds, cultural blocks) with estimated durations in minutes, actual/projected start and end times, and live running state (`Not Started`, `Running`, `Paused for Break`, `Completed`).
- **Event-Wide Break (e.g., Lunch Break)**: A shared timed pause block across parallel tracks carrying a title (English/Hindi), planned duration in minutes, actual start timestamp, and actual resume timestamp used to recalculate afternoon timings automatically.
- **Activity Live State**: An operational status (`Upcoming`, `LIVE`, `Completed`) plus timestamps and actor audit trail on each activity governing public live spotlighting and active event-day editing access.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Fast Mobile Activity Selection):** On a phone with 8+ activities and 25+ total groups, a visitor can expand their chosen activities and complete a compliant 2-sport + 1-cultural-event selection in under 60 seconds with at least 60% less vertical scrolling compared to an uncollapsed list.
- **SC-002 (100% Cap Enforcement):** 100% of single-form attempts to exceed the event's configured sport or cultural limit are prevented on screen, and 100% of repeat submissions by the same participant exceeding the cap are blocked from auto-adding and surfaced clearly to staff.
- **SC-003 (Clean Excel Round-Trip):** An organizer can export registrations and a category bracket to `.xlsx`, edit pairings in Excel, and re-import the bracket in under 2 minutes with 100% validation of participant names and zero silent corruption of locked brackets.
- **SC-004 (Instant Dynamic Re-Timing):** Starting an event late or resuming after a shifted lunch break recalculates projected start and end times across all parallel tracks in a single tap (under 3 seconds) with zero manual per-match time edits required.
- **SC-005 (Zero Unintended Public Leaks or Premature Edits):** Automated checks confirm 0 private contact fields appear in any public-safe registration export, bracket export, live schedule, or TV screen, and 0 unintended edits by scorers/judges occur on activities not marked **LIVE**.
- **SC-006 (Streamlined Organizer Flow):** A 1–2 person organizing team can transition an event from Registration Open → Registration Closed → Bracket Creation → Live Parallel Schedule without visiting any legacy or duplicate workspace screen.

## Assumptions

- **Sport vs. Cultural classification is data-driven:** Whether an activity counts toward the *Sports/Games* cap or the *Cultural Events* cap is determined strictly by the activity's configured kind/template in the event setup (zero hardcoded activity names).
- **Parallel execution is the default on event day:** Multiple sports and cultural activities run simultaneously across separate courts, tables, or stages, while shared breaks (like Lunch) apply across the entire event.
- **Excel format standard:** Standard `.xlsx` workbooks are used for both export and import (compatible with Microsoft Excel, LibreOffice Calc, and Google Sheets).
- **Existing authentication & offline sync reused:** No new login system is introduced; staff continue signing in with the existing shared account and offline sync engine (Constitution I & VI).
- **Recommended two-wave delivery during implementation:** Because registration is active right now while event day comes after registration closes, implementation can ship in two clean vertical waves under this spec:
  - **Wave 1 (Immediate — Pre-Registration):** Collapsible picker, 2-sport + 1-cultural cap (client + server anti-bypass), Registration Open/Close button, and Registration Excel export.
  - **Wave 2 (Post-Registration — Brackets & Live Event Day):** Bracket Excel export/import, Parallel Duration-Based Dynamic Scheduler (with Lunch Break), **Mark Live** switch, and Workspace consolidation.
