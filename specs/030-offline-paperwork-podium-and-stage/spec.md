# Feature Specification: Offline-Ready Tournament Paperwork Kit, Mass-Start Direct Podium Scoring & Stage Calling Queue

**Feature Branch**: `030-offline-paperwork-podium-and-stage`

**Created**: 2026-12-21

**Status**: Ready for Implementation

> **Extended on 2026-12-22 by [spec 032](../032-registration-payment-readiness/spec.md)**: the pack must also hold the invoices, cash sheet, blank sign-up form, team
> sheets for every team game, volleyball score sheet, schedule and winners sheet, each with the organizing samaj's name.
> The invoice, cash sheet and filled sign-up forms hold private details, so FR-006 does not apply to them: they are for
> authorized staff (and an invoice for its own person) only.
>
> **Replaced on 2026-12-28 by [spec 081](../081-solid-scoring-and-clear-papers/spec.md)**: the page of the papers and every sheet, and how a race gets its winners.
> Heats are no longer entered on the site.


**Input**: User decision: because the home server may experience power outages during the event, provide complete ready-to-use printable offline paperwork for all games and cultural/literary events (brackets, fixtures, template-driven match scorecards, judge rubric sheets, stage calling sheets, and mass-start heat/podium sheets), plus mass-start / multi-heat direct podium scoring for race and floor-elimination games and a locked stage calling queue for scheduled cultural/literary programs.

## Clarifications

### Session 2026-12-21

- Q: Which staff roles should be allowed to open the Print Paperwork Pack hub and print tournament sheets (Brackets, Match Scorecards, Judge Rubrics, Mass-Start Heat Sheets, and Stage Calling Sheets)? → A: All scoped festival staff (Site Admins have unrestricted access across everything; Festival Organizers and Member Managers can print the whole festival pack; scoped Scorers and Judges can print paperwork for their assigned activities).
- Q: For Direct Podium / Heats fun games (such as Musical Chairs, Jalebi Race, and Lemon & Spoon Race), should creating heats be optional and should tied/shared podium places be allowed? → A: Heats are strictly optional (scorers may award 1st/2nd/3rd directly or run numbered heats → Final), shared/tied ranks (e.g., joint 3rd) are supported, and 3rd place is optional when fewer than 3 participants finish.
- Q: On a locked cultural or literary Stage Calling Queue, should the public page and performer strip show the Confirmed Slot # + Session Start Time + Live "Now On Stage" indicator, or also display auto-calculated clock times for every individual slot? → A: Show Confirmed Slot #, Session Start Time, and Live "Now On Stage" indicator publicly (keeping optional per-slot duration estimates for organizer planning and printed anchor cue sheets only, not promising fragile minute-by-minute clock times publicly).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One-Stop Printable Offline Tournament Paperwork Kit (Priority: P1)

Because the home server can lose power during the 2-day festival, organizers need a single **"Print Paperwork Pack"** hub in Event Manager where they can preview, print, or save as PDF every paper form needed across all sports courts, judge tables, and stages before leaving for the venue. Each document is generated automatically from the festival's live data (activities, categories, drawn brackets/fixtures, configured scoring templates, judge rubrics, and locked participant lists) in crisp English, Hindi, or bilingual EN+HI layouts—so every game and cultural event runs seamlessly on paper during any power cut and results can be entered afterward.

**Why this priority**: Power outages at a home server must never halt a live community festival. Giving court referees, judges, and stage anchors ready-made, pre-filled paper forms eliminates manual hand-drawn brackets and blank notebooks on event morning.

**Independent Test**: Open the **Print Paperwork Pack** hub for a festival containing knockout sports, round-robin sports, cricket, judge-rubric cultural events, mass-start fun games, and a showcase stage; generate and inspect each print document (Brackets/Fixtures, Match Scorecards, Judge Rubric Sheets, Mass-Start Heat/Podium Sheets, and Stage Calling Sheets); confirm clean A4 page breaks, bilingual EN/HI labels, blank score/signature boxes, and zero private personal contact details on public/court sheets.

**Acceptance Scenarios**:

1. **Given** an organizer opens the **Print Paperwork Pack** hub in Event Manager, **When** they choose either the whole festival or specific activities/categories and choose display language (`EN`, `HI`, or `EN + HI`), **Then** they can print or Save-as-PDF each ready-made document type cleanly with automatic page breaks per category/match and festival header metadata (title, dates, venue, activity, category, generated timestamp).
2. **Given** a category uses a **Knockout** or **Round-Robin** draw, **When** the organizer opens its **Bracket & Fixture Sheet**, **Then** the printout displays the drawn players/pairs (with village/unit) and BYEs—or clean numbered blank slots if the draw is not yet locked—alongside match numbers, blank score boxes, winner line, and referee/player signature lines.
3. **Given** an activity uses a specific scoring template (**Sets & Points**, **Win / Draw / Loss**, **Cricket Innings**, **Generic Score**, or **Mass-Start Direct Podium**), **When** the organizer selects **Print Match Scorecards**, **Then** the system generates clean, template-matched printable scorecards (for example, 3-set score tables with points boxes and winner/referee signature for Sets & Points; batting/bowling/overs summary boxes for Cricket; heat & 1st/2nd/3rd finish boxes for Mass-Start games), either pre-filled with scheduled matches or as ready-to-print blank court sheets.
4. **Given** a cultural or literary category uses a **Judge Rubric**, **When** the organizer opens **Print Judge Rubric Sheet**, **Then** the printout is pre-filled with that category's exact configured rubric criteria, max marks per criterion, total marks column, and the ordered participant/team list (with performance title/genre where configured), plus blank judge name and signature lines (supporting printing 1 clean sheet per judge).
5. **Given** any court, referee, or judge sheet is printed for venue tables, **When** it renders, **Then** it contains only competition-safe details (display names EN/HI, village/unit, seeds, match/slot numbers, titles/rubrics) and strictly excludes private phone numbers, emails, addresses, dates of birth, or payment receipts.

---

### User Story 2 - Mass-Start / Multi-Heat Direct Podium Scoring for Group Elimination & Race Games (Priority: P1)

Community festivals feature popular mass-start and floor-elimination games (such as Musical Chairs, Jalebi Race, Lemon & Spoon Race, and similar group contests) where 15 to 50 participants compete simultaneously on an open floor or across heats rather than in 1v1 brackets or 1-by-1 judge rubrics. Organizers configure any such category to use **Direct Podium / Heats** mode. On event day, scorers can either run the event on the printed Mass-Start Heat/Podium Sheet (during a power cut) and enter winners later, or record optional heats, finalists, and **1st / 2nd / 3rd Place** winners directly on a phone (offline-capable), immediately publishing winners to the public Category Results, Event Winners/Medals, and Activity pages.

**Why this priority**: Forcing 30-person race or chair-elimination events into 1v1 knockout trees or judge rubrics breaks both paper forms and mobile scoring; a dedicated Direct Podium / Heats mode makes them effortless both on paper and in the app.

**Independent Test**: Configure a category in **Direct Podium / Heats** mode with 12 participants; print its Heat & Podium sheet from the Paperwork Kit; then on mobile (while offline) divide participants into 2 heats, advance 3 finalists per heat, select 1st, 2nd, and 3rd place winners (including an optional tied 3rd place), reconnect to sync, and verify winners automatically publish to the public Results, Winners/Medals, and Activity pages without any 1v1 matches.

**Acceptance Scenarios**:

1. **Given** an organizer configures a category in Event Manager, **When** they choose **Direct Podium / Heats** competition format, **Then** no 1v1 knockout bracket or judge rubric is required, and the category automatically supports both a printable **Mass-Start Heat & Podium Sheet** and mobile scoring.
2. **Given** a category has many participants (e.g., 30 runners in a race), **When** a scorer optionally taps **Create Heats**, **Then** they can auto-group active/checked-in participants into balanced numbered heats (or adjust manually), print the numbered Heat Sheet, and tap **Qualified** on heat finishers to form the Final round.
3. **Given** a scorer is ready to record final winners (either straight from all participants for a single-floor game like Musical Chairs, or from finalists after heats), **When** they assign **1st Place**, **2nd Place**, and **3rd Place** (with optional shared/tied ranks and short result remark such as finish time) and tap **Save & Publish Podium**, **Then** placements save locally offline first, sync cleanly when online, and publish directly to the public Results and Winners pages.
4. **Given** an authorized scorer or organizer needs to correct a podium placement before the festival ends, **When** they edit placements with confirmation, **Then** the public Results and Winners pages update immediately and the edit is logged in the audit history.

---

### User Story 3 - Locked Stage Calling Queue, Anchor Cue Sheet & Confirmed Performer Slot Display (Priority: P2)

For cultural, literary, and evening showcase sessions (such as an evening poetry gathering starting at a fixed time with a strict pre-registered lineup to avoid on-the-spot stage disputes), organizers lock and publish the exact calling order ahead of time. Before the event, organizers print the **Stage Anchor & Backstage Calling Sheet** from the Paperwork Kit (showing Slot #, session time, performer EN/HI name, village/unit, performance title/genre, and check-in/done boxes). When the site is live, performers see their confirmed Slot # and live stage progress in their **My Entries & Status** strip and on the public schedule, while backstage volunteers advance **Up Next → On Stage → Done / Absent** in one tap on a phone (offline-capable).

**Why this priority**: Clear published slot numbers prevent backstage crowding and disputes during time-boxed cultural and evening literary programs, while the printable anchor cue sheet guarantees uninterrupted stage hosting even during a power outage.

**Independent Test**: Arrange and lock the calling order for a 6-performer showcase category with a session start time (e.g., Day 1, 7:00 PM); print the **Stage Anchor & Backstage Calling Sheet**; verify public activity view and signed-in performers' **My Entries & Status** strip display each performer's confirmed Slot # and session time; and step through **Up Next → On Stage → Done / Absent** offline on mobile and verify clean sync on reconnect.

**Acceptance Scenarios**:

1. **Given** an organizer opens a cultural, literary, or showcase category in Event Manager, **When** they order participants into numbered slots, optionally set a session date/start time and estimated slot duration, and lock/publish the calling list, **Then** every registered participant receives a confirmed **Slot #** and session time.
2. **Given** the calling list is locked, **When** the organizer opens **Print Stage Calling & Anchor Sheet** from the Paperwork Kit, **Then** it renders a clean A4 stage cue sheet displaying Slot #, scheduled time, performer EN/HI name, village/unit, public performance title/genre, and blank **Reported / On Stage / Done** check boxes.
3. **Given** a signed-in participant is on a published calling list, **When** they view **My Entries & Status** (or the public activity page), **Then** they see their confirmed **Slot #**, session time, and live stage indicator (e.g., *"Now on stage: Slot #2 · Your slot: #5"*).
4. **Given** a backstage volunteer runs the calling queue on a mobile phone, **When** they tap **Up Next**, **On Stage**, **Done**, or **Absent / Skip** (even while offline), **Then** the change saves locally immediately and syncs automatically once reconnected.

---

### Edge Cases

- **Server power off mid-event**: Because organizers printed the Paperwork Pack (Brackets, Scorecards, Judge Rubric Sheets, Mass-Start Heat Sheets, and Stage Calling Sheets) beforehand, all courts and stages continue uninterrupted on paper; once power returns, scorers enter final scores/winners and podiums quickly from the paper sheets.
- **Unpopulated / pre-draw printing**: Organizers can print blank template scorecards (e.g., 10 blank Sets & Points cards or 5 blank Cricket sheets) and blank bracket templates even before a category's draw is locked.
- **Multi-judge rubric printing**: Organizers can specify the number of judges (e.g., 3 judges) when printing a Judge Rubric Sheet so the print layout cleanly generates 3 identical titled copies (`Judge 1`, `Judge 2`, `Judge 3`) with page breaks between judges.
- **Large mass-start categories (50+ entries)**: Direct Podium / Heats search and filter controls let scorers quickly find any player by English/Hindi name, village, or serial number without endless scrolling on mobile.
- **Ties & partial podiums**: Direct Podium supports optional shared/tied places (e.g., joint 3rd place) and categories with fewer than 3 finishers without breaking medal tables or Winners pages.
- **Conflict resolution after offline scoring**: Concurrent offline edits to heats, podium placements, or stage calling statuses are caught by version-checked sync and surfaced as reviewable conflicts rather than silently overwriting data.
- **No hardcoded game or activity names**: Every scorecard layout, rubric sheet, heat sheet, and calling sheet adapts dynamically to the activity's configured template and data (zero hardcoded game or community names).

## Requirements *(mandatory)*

### Functional Requirements

#### Offline-Ready Printable Tournament Paperwork Kit

- **FR-001**: Event Manager MUST provide a unified **Print Paperwork Pack** hub accessible to scoped festival staff—global Site Admins (unrestricted across all festivals and actions), Festival Organizers and Member Managers (whole festival pack), and scoped Scorers and Judges (their assigned activities)—allowing them to select their permitted scope, choose display language (`EN`, `HI`, or `EN + HI`), and open clean browser print-ready / Save-as-PDF layouts (without a server-side PDF generator) with proper A4 page breaks and festival/activity/category headers.
- **FR-002**: The Paperwork Pack MUST generate **Knockout Bracket & Round-Robin Fixture Sheets** showing drawn matchups/BYEs (or blank numbered slots if undrawn), match numbers, player/pair bilingual names and villages, blank score boxes, winner line, and referee/player signature lines.
- **FR-003**: The Paperwork Pack MUST generate **Template-Driven Match Scorecards** tailored to each activity's configured scoring template (**Sets & Points**, **Win / Draw / Loss**, **Cricket Innings**, **Generic Score**, and **Mass-Start Direct Podium / Heats**), supporting both pre-filled match cards and configurable blank court sheet packs.
- **FR-004**: The Paperwork Pack MUST generate **Cultural & Literary Judge Rubric Sheets** pre-filled with each category's configured rubric criteria, max marks, total column, participant calling order (with performance title/genre where configured), and judge name/signature block, supporting multi-copy per-judge printing (`Judge 1..N`).
- **FR-005**: The Paperwork Pack MUST generate **Stage Anchor & Backstage Calling Sheets** showing locked Slot #, session time, performer EN/HI names, village/unit, public title/genre, and blank **Reported / On Stage / Done** check boxes.
- **FR-006**: All court, referee, judge, and stage paperwork printouts MUST strictly exclude private personal data (phone numbers, emails, addresses, dates of birth, ages, father/spouse names, staff notes, and payment details).

#### Mass-Start / Multi-Heat Direct Podium Scoring

- **FR-007**: Organizers MUST be able to configure any category to use a **Direct Podium / Heats** competition format suited for mass-start races, floor-elimination games, and non-1v1 contests.
- **FR-008**: For **Direct Podium / Heats** categories, authorized scorers, organizers, and Site Admins MUST be able to jump directly to recording **1st, 2nd, and 3rd place** winners (with optional shared/tied places, optional 3rd place when fewer than 3 finish, and an optional short result note) via a searchable bilingual picker, OR optionally organize active/checked-in participants into numbered heats and advance qualifiers into subsequent rounds/finals before recording final placements.
- **FR-009**: Direct Podium and Heat progression updates MUST succeed locally offline first (persisting across page reloads), sync idempotently with conflict auditing upon reconnect, log edits in audit history, and automatically publish finalized winners to the public Category Results, Event Winners/Medals, and Activity pages.

#### Locked Stage Calling Queue & Confirmed Performer Slots

- **FR-010**: For cultural, literary, and showcase categories, organizers and Site Admins MUST be able to order, lock, and publish a numbered **Stage Calling Queue** with optional session date/start time, optional planning duration estimate (for organizer planning and printed anchor cue sheets only), and live backstage statuses displayed in plain language as *Scheduled*, *Up Next*, *On Stage*, *Done*, and *Absent* (stored as `SCHEDULED`, `UP_NEXT`, `PERFORMING`, `COMPLETED`, `ABSENT` for backwards compatibility with existing judge sheets).
- **FR-011**: Published calling queues MUST surface each performer's confirmed **Slot #**, **Session Start Time**, and live **Now On Stage** indicator on the public activity page and in signed-in performers' **My Entries & Status** strip without promising auto-calculated per-slot clock times publicly.
- **FR-012**: Backstage scorers and organizers MUST be able to advance the calling queue (`Up Next` → `On Stage` → `Done` / `Absent`) in one tap on mobile phones, working offline with automatic sync on reconnect.

#### Bilingual Parity, Accessibility & Privacy Guardrails

- **FR-013**: All Paperwork Pack views, Direct Podium/Heats screens, and Stage Calling Queue screens MUST support 100% English and Hindi parity, plain-language labels, ≥ 48 px interactive touch targets, ≥ 16 px body text, zero horizontal overflow on 360 px mobile screens, and zero hardcoded community or game names.
- **FR-014**: Automated tests MUST verify RBAC permissions (scorers/organizers only for scoring/queue writes), offline sync conflict handling, and zero private personal data leakage in all printable paperwork views.

### Key Entities *(include if feature involves data)*

- **Direct Podium Heat / Round**: Optional grouping of participants within a Direct Podium category (round number, heat number, participant list, qualifier flags, status, and sync version metadata) supporting multi-heat progression before finals.
- **Direct Podium Placement**: Versioned winner placement record (rank 1st/2nd/3rd, tie indicator, participant/team reference, optional result remark, published state, recorder/timestamp, and sync version metadata) feeding directly into public Results and Winners views.
- **Stage Calling Schedule & Slot**: Published sequence configuration on a performance/showcase category (session start timestamp, slot duration, lock state) and per-participant slot metadata (slot number, live backstage status `SCHEDULED`/`UP_NEXT`/`PERFORMING`/`COMPLETED`/`ABSENT` labeled *Scheduled* / *Up Next* / *On Stage* / *Done* / *Absent*, and sync version metadata).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An organizer opens the **Print Paperwork Pack** hub and generates clean, ready-to-print A4 documents for an entire multi-activity festival (brackets, template scorecards, judge rubrics, heat sheets, and stage calling sheets) in under 2 minutes with 0 private contact fields exposed.
- **SC-002**: Every game and cultural stage can run 100% on the printed paperwork during a server power outage without requiring any hand-drawn brackets, score grids, or judge tables.
- **SC-003**: Scorers run a 30-participant mass-start race (optional heats → final podium) or floor-elimination game and publish 1st/2nd/3rd winners in under 60 seconds after the finish, with 100% of offline writes surviving page reload and syncing cleanly on reconnect.
- **SC-004**: 100% of pre-registered showcase performers see their confirmed Slot # and live stage progress on mobile, and backstage volunteers advance the live queue in a single tap.
- **SC-005**: 100% of new interactive controls meet ≥ 48 px touch target height, ≥ 16 px body text, and full English/Hindi translation parity.

## Assumptions

- **Browser Print / Save as PDF**: Follows Spec 028/029's print-ready web view approach using existing self-hosted Noto Sans / Noto Sans Devanagari fonts (zero server-side PDF generator on the home server).
- **Clean separation from payment workflows**: Payment tracking and verified payment receipts live in **Spec 028** (`specs/028-pre-event-fees-lists-nominations/spec.md`) and **Spec 029** (`specs/029-verified-payment-receipts/spec.md`); Spec 030 focuses exclusively on competition/stage paperwork, mass-start direct podium scoring, and stage calling queues.
- Existing offline-first synchronization and conflict-review infrastructure (Specs 003, 010, 023) is reused for offline Direct Podium placements, heat progression, and Stage Calling Queue updates.
- Existing scoped RBAC roles (Organizers, Admins, Scorers) govern Direct Podium scoring and Stage Calling Queue operations.

## Related

- Innings game paperwork (fixtures, team sheets, score sheets with a super over sheet, squad forms) was added to this
  hub by spec 031 Part C (`specs/031-cricket-ball-by-ball/`); match-day steps are in
  `docs/runbooks/cricket-scoring.md`.
