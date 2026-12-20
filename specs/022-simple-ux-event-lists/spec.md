# Feature Specification: Simple UX, Modular Event Lists, and Cricket-Only Live Scoreboard

**Feature Branch**: `022-simple-ux-event-lists`

**Created**: 2026-12-20

**Status**: Draft (ready for owner review)

**Input**: User description: "Analyze UI/UX — it is very hard to navigate and we want it simple for new users. Drop live tracking for parallel games and feed match results directly instead, since the event is run mostly alone (1–2 helpers max). Keep live scoreboard only for cricket (single stadium/ground); for all other games, brackets allow entering win/lose/draw data directly while still feeding match information into the site. First create a participant list within each event for each game by combining reusable category modules (for example: Open, Doubles, Singles, Men, Women, age groups); that list becomes the single source of truth for event brackets. Then make the event page and navigation user-friendly."

## Why

The site has grown many overlapping menus, live-tracking widgets, and scattered organizer screens. New visitors struggle to find an event's games, participant lists, brackets, and winners because live-hub blocks and duplicate link bars crowd the page. At the same time, running live moment-by-moment tracking across many parallel games is unrealistic for one organizer with one or two helpers. Only a single-ground innings game (such as Cricket) can be scored live; every other game needs a fast, low-effort workflow: build modular category lists per game, generate brackets directly from those lists, and tap Win / Lose / Draw straight on the bracket.

## Clarifications

### Session 2026-12-20

- Q: How should the reusable category modules be structured in the site library when combining them for a game? → A: Three reusable library lists — Play format, Group, and Age tier — replacing flat groups for new combinations while keeping existing events intact.
- Q: On the simplified public event page, should members still be able to join game lists themselves, or will only staff enter participants? → A: Staff-entered by default for new events, with an optional per-event switch to turn on member self-join when desired (so public Join controls stay hidden unless turned on).
- Q: Should each game category's participant list be visible to all public visitors once an event is published, or restricted to signed-in members? → A: Public to everyone once the event is published, showing display names, pair/team names, and photos only (never phone, email, address, or date of birth).
- Q: When tapping a non-cricket match on the bracket to enter its result, should we show only the fast Win / Lose / Draw sheet or also keep a detailed set-by-set scoring link? → A: Inline quick-result sheet only — Side A Won, Side B Won, Draw, or Walkover, plus optional short score note and optional time/court info (no separate detailed scoring screen for non-cricket games).
- Q: What should happen if someone opens an old direct link to the removed event sub-pages (Schedule, Draws, Results, or TV Mode)? → A: Remove them from all menus and redirect old Schedule, Draws, and Results links into the simplified 3-tab event page; keep direct shareable bracket links working; disable TV Mode.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Combine modular building blocks to create an event's game categories (Priority: P1)

An Admin keeps reusable **category modules** in the site's library, grouped into three simple dimensions (all editable in English and Hindi, nothing fixed in code):
- **Play format** (for example: Singles, Doubles, Mixed Doubles, Team), which determines whether each entry is one person, a pair, or a team.
- **Group** (for example: Open, Men, Women, Boys, Girls), which optionally specifies gender eligibility.
- **Age tier** (optional, for example: All Ages, Under 12, Under 16, 45+), which optionally specifies an age range.

Inside an event, an Organizer picks a game and ticks the desired modules from each dimension (for example: `Singles` and `Doubles` combined with `Open`, `Men`, and `Women`). The site shows a live preview of the combined categories (such as *Open Singles*, *Men's Singles*, *Women's Singles*, *Men's Doubles*, *Women's Doubles*) where the Organizer can untick any unwanted combination and save them all in one step.

**Why this priority**: eliminates repetitive manual category creation and ensures every game has a consistent, modular structure without hardcoding category names.

**Independent Test**: On a new event, pick a game, select 2 play formats and 3 groups (6 combinations), untick 1 unwanted combination, and save: exactly 5 categories are created on that game with the right entry types (solo vs. pair) and eligibility rules, and can be viewed in both English and Hindi.

**Acceptance Scenarios**:

1. **Given** an event with a game added, **When** an Organizer combines `Singles` + `Doubles` with `Men` + `Women`, **Then** four categories are previewed (*Men's Singles*, *Women's Singles*, *Men's Doubles*, *Women's Doubles*) with Singles set to individual entries and Doubles set to pairs.
2. **Given** the preview list of combined categories, **When** the Organizer unticks *Women's Doubles* and saves, **Then** only the remaining three categories are created.
3. **Given** a category already exists on that game from an earlier combination, **When** the Organizer runs the combiner again to add a new module (such as `Open`), **Then** existing categories and their participant lists are preserved without creating duplicates.
4. **Given** an Admin renames or switches off a category module in the library later, **Then** past events keep the category names and rules they were run with.

---

### User Story 2 - Per-game participant lists as the single source of truth for brackets (Priority: P1)

Inside an event, each game's categories appear under one clean **Lists** screen. For any category, the Organizer (or a helper) manages the official participant list in one place:
- **Individual (Singles / Solo) lists**: tick many people at once from the member register, search and add, import from an Excel sheet, or quick-add a walk-in guest.
- **Pairs (Doubles / Mixed Doubles) lists**: either pick two members together from the register (with a quick search for partner 1 and partner 2) **or** type a quick pair name (for example, *"Ramesh & Suresh"*) when in a hurry.
- **Team lists**: pick from lasting teams or add an event team entry.

When the list is ready, the Organizer taps **Build bracket from list** directly on that category. The bracket draw uses that exact list—no re-entering names and no switching to a separate legacy screen. If the list is updated before the bracket is locked, the unplaced/placed draw list reflects those changes automatically.

**Why this priority**: makes the participant list the single source of truth for brackets, cutting organizer effort dramatically.

**Independent Test**: Add 8 entries to a Singles list and 4 pairs to a Doubles list (mixing 2 member-picked pairs and 2 quick-typed pair names), then tap **Build bracket from list** on each: both brackets open pre-populated with the exact entries from their lists, and adding a 9th person before locking immediately makes them available in the draw.

**Acceptance Scenarios**:

1. **Given** a Doubles category list, **When** an Organizer picks Member A and Member B as a pair, **Then** one pair entry appears on the list showing both members' names (and photos when available).
2. **Given** a Doubles category list, **When** an Organizer types a quick pair label without selecting registered members, **Then** the pair entry is added immediately and behaves like any other entry in the bracket.
3. **Given** a category list with 8 participants, **When** the Organizer taps **Build bracket from list**, **Then** all 8 entries are loaded into the bracket builder automatically.
4. **Given** a bracket has already been locked, **When** the Organizer tries to delete an entered participant from the list, **Then** the system warns that the bracket is locked and asks whether to unlock or mark a walkover instead of silently breaking the bracket.

---

### User Story 3 - Direct Win / Lose / Draw result entry on brackets, and Live Scoreboard only for innings-style games (Priority: P1)

During and after the event, result feeding matches how a 1–2 person team actually works:
- **For parallel games (non-innings games)**: There is **no live moment-by-moment tracking**. The Organizer or helper can still enter match details (such as scheduled time, court/table/board label, and short notes). When a match finishes, they tap the match right on the bracket or match list and record **Side A Won**, **Side B Won**, or **Draw** (for league/group matches) in two taps, with an optional short score note (such as *"21–18, 21–15"* or *"Walkover"*). Winners advance automatically in knockout brackets and update points tables in league/group stages.
- **Quick Podium Shortcut**: If an Organizer does not have time to enter individual round results for a category, they can directly pick **1st / 2nd / 3rd** place winners from that category's participant list and publish them.
- **For single-ground innings games (such as Cricket)**: The **Live Scoreboard** and full innings scorecard remain available. Only innings-style games can be marked "Live" and appear in the live scoreboard banner on the event page while in progress.

**Why this priority**: removes the operational burden of live-tracking parallel courts while preserving the high-value live scoreboard for the single stadium/ground cricket game.

**Independent Test**: (a) On a knockout bracket for a non-innings game, tap a Round 1 match, tap **Side A Won**, and confirm: the winner immediately advances to Round 2 without opening a detailed scoring form, and no "Live now" banner appears on the event page. (b) Start an innings-style match (Cricket) and update its score: a **Live Scoreboard** card appears at the top of the event page showing the current score and linking straight to the full scorecard; once the match is marked completed, the live card disappears cleanly.

**Acceptance Scenarios**:

1. **Given** a knockout bracket match in a non-innings game, **When** an Organizer taps the match and chooses **Side A Won** (or **Walkover**), **Then** the match is marked completed, the winner advances to the next round automatically, and the update works offline and syncs on reconnect.
2. **Given** a league or group-stage match in a non-innings game, **When** an Organizer taps **Draw**, **Then** the match is recorded as a draw and the group points table updates automatically.
3. **Given** an Organizer wants to add match info before a non-innings match is played, **When** they set time and court/board on the match, **Then** visitors see that match info on the bracket and match list without any "Live" or "Delayed" countdown noise.
4. **Given** an innings-style match is in progress, **When** a visitor opens the event page, **Then** a clean **Live Scoreboard** strip appears above the tabs showing the match score and opening the full scorecard on tap.
5. **Given** no innings-style match is in progress, **When** a visitor opens the event page, **Then** no live section, no "Nothing live right now" empty box, and no auto-refresh freshness banner appear.

---

### User Story 4 - Simple, clutter-free event page and site navigation for new users (Priority: P1)

A first-time visitor opens the site on a phone or computer and immediately understands where to go:
- **Simple Top-Level Menu**: At most four clear destinations — **Home**, **Events** (with the current event highlighted prominently at the top of Home and Events), **Winners**, and **About** — plus **Sign in / My profile**. Half-built or secondary sections are kept out of primary navigation so new users are never confused.
- **Clean Event Page**: Opening an event shows:
  1. A compact **Event Header** (title, dates, venue, share button).
  2. The **Live Scoreboard** card *only* when an innings-style match is live.
  3. At most **three clean tabs** (no duplicate quick-link pill row below the tabs):
     - **Games & Lists** *(default)*: Clear cards for every game in the event. Tapping a game opens one unified page where the visitor switches between its categories (for example, *Men's Singles*, *Women's Doubles*) and views **Bracket & Matches**, **Participants List**, and **Results / Standings** in one consistent place (with Share and Print on brackets).
     - **Winners**: Published podiums, medals, and tournament awards for the event, ready to share.
     - **Info** *(shown only when filled)*: Venue directions, timings, contacts, and static organizer notices.
- **No Live-Ops Clutter**: Push-notification prompt cards ("Notify me"), per-player follow stars, "My Event" tracking panels, TV Mode staff boxes, and 15-second live polling for non-innings games are hidden from the public event page.

**Why this priority**: directly resolves the owner's primary complaint ("very hard to navigate; we want it simple for new users").

**Independent Test**: Give the site to a first-time user on a phone: from the home page, they reach a specific game's participant list or bracket in at most 3 taps, see zero duplicate menus or empty live-tracking boxes, and can switch between any category of that game without leaving the game view.

**Acceptance Scenarios**:

1. **Given** a visitor opens an event page with 5 games and no live cricket match, **When** the page loads, **Then** the game cards appear immediately below the header and 3-tab bar with zero live-hub widgets, zero push-alert cards, and zero duplicate quick links above them.
2. **Given** a visitor taps a game card, **When** the game view opens, **Then** they see clear category pills (for example, *Open Singles*, *Men's Doubles*) and can view that category's **Bracket & Matches**, **Participants List**, and **Results** without bouncing to different sections of the site.
3. **Given** someone receives a shared WhatsApp link to a specific category bracket, **When** they open it, **Then** the bracket still opens directly with Print and Share actions and a clear link back to that game and event.
4. **Given** a visitor is on a phone, **When** they look at the bottom navigation bar, **Then** they see 4 clear, non-overlapping tabs (**Home**, **Events**, **Winners**, **Me / Sign in**) with touch targets at least 48 px tall.
5. **Given** an event has no Info or Notices filled in, **When** a visitor opens the event, **Then** the **Info** tab is hidden automatically so there are no empty pages.

---

### User Story 5 - Focused organizer workspace for a 1–2 person team (Priority: P2)

When an Organizer or Admin opens **Workspace**, instead of 8 scattered cards and a legacy 1,700-line management screen, they see **three clear areas**:
1. **Events** — Create or open an event. Opening an event displays **one unified Event Manager** with four ordered tabs: **Details** (basics, publish, info & notices), **Lists** (pick games, combine category modules, fill participant/pair/team lists), **Brackets & Results** (generate draws from lists, enter Win/Lose/Draw inline, or open Live Cricket Scoreboard), and **Winners** (publish podiums & awards).
2. **People & Teams** — Member register, Excel import, lasting teams, and helper roles.
3. **Setup & Library** — Site settings, Games library, Category modules (Play format / Group / Age), and Bracket templates.

Sync conflicts only surface as a clear alert banner when unresolved conflicts actually exist, rather than occupying permanent card space when the count is zero.

**Why this priority**: eliminates bouncing between five different organizer screens and retires the monolithic legacy event-management page, making solo operation practical on a phone or laptop.

**Independent Test**: An Organizer creates a new event, adds 2 games with modular categories, fills their participant lists, builds a bracket, records 3 match results with Win/Lose/Draw, and publishes winners — completing the entire flow inside the single unified Event Manager without ever opening the legacy management screen.

**Acceptance Scenarios**:

1. **Given** an Organizer opens an event in Workspace, **When** they move from **Lists** to **Brackets & Results** to **Winners**, **Then** every step stays inside the same event workspace without redirecting to a separate legacy page.
2. **Given** there are zero sync conflicts, **When** an Organizer opens Workspace, **Then** no permanent Conflicts card clutters the screen; if a conflict occurs, a highlighted alert banner appears at the top linking straight to resolution.
3. **Given** a helper with a limited role (such as Scorer or Member Manager) opens Workspace, **Then** they see only the areas and assigned matches relevant to their role.

---

### Edge Cases

- **Editing a list after a bracket is generated (unlocked vs. locked):** Before a bracket is locked, adding or removing a participant on the list updates the available entries in the draw immediately. Once a bracket is locked, removing an entry in use is blocked with a clear choice (unlock the draw or mark a walkover on their match).
- **Duplicate category combinations:** Combining modules that produce a category already on the game must skip the duplicate rather than creating two identical categories.
- **Doubles with one registered member and one walk-in guest:** Allowed — the pair shows both names, links the registered member's profile, and keeps private details hidden publicly.
- **Draw chosen on a knockout match:** Disallowed on knockout rounds (where someone must advance); **Draw** is offered only on league/group-stage or manual matches, while **Walkover** is available on all matches.
- **Switching an innings match from Live to Completed:** The Live Scoreboard card disappears from the event header area within one refresh cycle and the finished match moves cleanly into the game's Results and Scorecard view.
- **Offline result entry:** Tapping Win / Lose / Draw or updating a Cricket scorecard while offline saves locally immediately, advances the local bracket preview, and syncs automatically when connectivity returns (Constitution I).
- **Privacy on public participant lists:** Public participant lists show only display names, photos (if set), and team/pair names — never phone numbers, emails, addresses, or dates of birth (Constitution II).
- **Hindi parity:** Every new label, category-module combination name, tab name, and result button renders in both English and Hindi (Constitution V).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Modular Category Building Blocks):** The system MUST allow Admins to manage reusable category modules in three separate library lists — **Play format** (with its entry style: individual, pair, or team), **Group** (optional gender rule), and **Age tier** (optional minimum/maximum age) — in English and Hindi as site-managed data, replacing flat single-field groups for new category combinations while preserving all existing event categories, with an editable starter set and zero hardcoded category or game names in code.
- **FR-002 (Category Combination Builder):** Within an event, Organizers MUST be able to select a game, tick modules across the three dimensions, preview the generated category combinations, deselect any unwanted combinations, and create all remaining categories in a single action without duplicating existing categories.
- **FR-003 (Unified Participant List per Category):** Each event game category MUST provide a single List view for managing its entries: bulk member selection, search-add, walk-in guest entry, and Excel import for individuals; two-member pairing or quick pair-name entry for doubles/pairs; and team selection for team categories. New events MUST default to staff-entered lists (hiding public self-join controls), while keeping an optional per-event setting to enable member self-join when desired.
- **FR-004 (List as Single Source of Truth for Brackets):** Generating or updating a category's bracket draw MUST pull directly from that category's participant list; removing a participant already placed in a locked bracket MUST require unlocking or recording a walkover rather than silently corrupting the draw.
- **FR-005 (Direct Win / Lose / Draw Result Entry):** For all non-innings games, Organizers and Scorers MUST be able to record a match result directly from the bracket or match list through an inline quick-result sheet with **Side A Won**, **Side B Won**, **Draw** (where format permits), or **Walkover**, plus an optional short score note and optional match details (scheduled time, court/board label) — without routing through a separate set-by-set scoring screen — while preserving offline-first saving and automatic knockout advancement / league points updates.
- **FR-006 (Quick Podium Publishing):** Organizers MUST be able to select and publish 1st, 2nd, and 3rd place winners directly from a category's participant list even when individual match scores were not entered.
- **FR-007 (Cricket / Innings-Only Live Scoreboard):** Live in-progress status and the live scoreboard banner on the event page MUST apply exclusively to innings-style games (such as Cricket); non-innings games MUST NOT show live-tracking banners, live match counters, or 15-second live-hub polling.
- **FR-008 (Simplified Public Event Page):** The public event page MUST display a compact header, an optional live scoreboard banner (only when an innings-style match is live), and at most three tabs — **Games & Lists** (default), **Winners**, and **Info** (hidden when empty) — without duplicate quick-link rows, push-alert prompt cards, follow stars, or staff TV-mode boxes. Legacy direct links to removed event sub-pages (Schedule, Draws, Results) MUST redirect cleanly into the matching tab of the simplified event page, direct shareable bracket links MUST continue working, and TV Mode MUST be disabled.
- **FR-009 (Unified Public Game View):** Tapping a game on an event page MUST open one unified view with category selectors showing that category's **Bracket & Matches**, **Participants List** (publicly visible once the event is published, displaying names, pair/team names, and photos only), and **Results / Standings** together, while keeping direct shareable/printable bracket links working.
- **FR-010 (Simplified Site Navigation):** Top-level navigation MUST be reduced to clear primary destinations (**Home**, **Events**, **Winners**, **About** on desktop; **Home**, **Events**, **Winners**, **Me / Sign in** on mobile bottom bar), featuring the current event prominently on Home and Events and keeping unfinished sections out of primary navigation.
- **FR-011 (Focused Organizer Workspace):** Workspace MUST organize tasks into three top-level areas (**Events**, **People & Teams**, **Setup & Library**), provide a single four-tab Event Manager (**Details**, **Lists**, **Brackets & Results**, **Winners**) per event, retire the monolithic legacy event screen once replaced, and show sync conflicts only when conflicts exist.
- **FR-012 (Privacy, Offline & Bilingual Compliance):** All public lists, brackets, and scoreboards MUST expose only public display names, photos, and results (never phone, email, address, or date of birth); result entry and walk-in entries MUST remain offline-capable; and all UI text MUST support English and Hindi with plain words, 48 px minimum touch targets, and 16 px body text.

### Key Entities

- **Category Module**: A reusable building block in the site library belonging to one dimension (`Play format`, `Group`, or `Age tier`), with English and Hindi names, display order, active flag, and its corresponding rule (entry style, gender rule, or min/max age).
- **Event Category (Game List)**: A specific category created inside an event's game by combining one or more Category Modules (for example, `Doubles` + `Men` + `All Ages`), storing its resolved English/Hindi name, entry style, and eligibility rules as a snapshot for that event.
- **List Entry**: A participant (single member or guest), pair (two linked members/guests or a quick pair label), or team registered in an Event Category's list — serving as the single source of truth for that category's bracket and podium.
- **Match Result**: The outcome of a bracket or league match — either a fast direct outcome (`Side A Won`, `Side B Won`, `Draw`, `Walkover`, plus optional short score note and match time/court info) for parallel games, or a live/completed full innings scorecard for innings-style games.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Fast Modular Event Setup):** One Organizer can add a game, combine category modules to generate 6 categories (such as Singles/Doubles × Open/Men/Women), and save them on a phone in under 2 minutes.
- **SC-002 (Effortless List-to-Bracket Flow):** One Organizer can enter 16 Singles participants (or 8 Doubles pairs) into a category list and generate a locked bracket in under 3 minutes without leaving the Event Manager.
- **SC-003 (Solo Result Entry Speed):** One Organizer can record Win / Lose / Draw results for an entire 8-player knockout bracket (7 matches) in under 2 minutes directly from the bracket view.
- **SC-004 (New-User Navigation Clarity):** From the home page on a phone, a first-time visitor reaches any game's participant list, bracket, or winners in at most 3 taps, with zero empty live-tracking boxes or duplicate menu bars shown.
- **SC-005 (Cricket Live Scoreboard Focus):** When an innings-style match is live, visitors see the live score within 1 tap of opening the event page; when no innings-style match is live, zero live-tracking widgets appear on the event page.
- **SC-006 (Zero Regressions on Core Guarantees):** All existing privacy tests (no private data on public lists/pages), offline-first sync tests, cricket scorecard tests, and no-hardcoded-names checks pass completely.

## Assumptions

- Existing backend capabilities for live hub, web push alerts, follows, and TV mode will be **hidden/disabled from the default UI** rather than destructively purged in the first pass, keeping existing data safe and reversible while immediately eliminating UI clutter.
- Existing events and categories created prior to this spec will continue to display and work seamlessly alongside newly combined modular categories.
- Cultural/stage activities (judged performances and participation-only programmes) keep their existing lineup and judging flows inside the same simplified Games & Lists and Event Manager tabs.
- Draft specs `013` (News Feed), `014` (Gallery), and `016` (Stats & Rankings) are paused until this simplification is complete, after which they will plug into the simplified navigation and event layout.
