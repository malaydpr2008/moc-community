# Feature Specification: Public Source-of-Truth Participant Sheet, Edit Suggestions & Member Feedback

**Feature Branch**: `026-public-participant-sheet-feedback`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "Make the public event and activity pages simple and easy to understand for non-technical users: put the Participants tab first and open it by default so visitors immediately see who is registered; add an interactive, mobile-friendly participant spreadsheet view displaying all source-of-truth fields where people can easily navigate on phones, understand every section via plain language and info icons, and directly suggest edits for staff/admin approval before the list is locked for draws; and allow signed-in community members to post comments, critiques, and improvement notes on the event."

## Clarifications

### Session 2026-12-21

- Q: Which fields should be visible in the public participant spreadsheet given Constitution Principle II's strict privacy rule? → A: Public views display all 9 public-safe source-of-truth fields (`Game / Activity`, `Play Format`, `Group`, `Age Tier`, `Category`, `Player Name`, `Partner / Team`, `Village / Unit`, `Status`); the **Suggest Edit** form lets users submit private corrections (`Mobile No.`, `Date of Birth` / `Age`, `Gender`, `Father's / Husband's Name`, `District`) blindly for staff approval without exposing anyone's existing private details; authorized Staff/Admins viewing the sheet see all 17 fields.
- Q: Should submitting a row edit suggestion be open to anyone (no login required) or require signing in as a member? → A: Anyone (signed in or guest, rate-limited) can submit a row **Suggest Edit** request into the staff approval inbox; posting **Comments / Critiques / Improvement Notes** strictly requires signing in as a community member.
- Q: Who should be able to read submitted member comments, critiques, and improvement notes? → A: Publicly readable community board — anyone viewing the event or activity page can read visible notes and official organizer replies, while only signed-in community members can post, and Admins/Organizers can moderate/hide inappropriate notes.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Participants-First Simple Public Activity Page (Priority: P1)

A community member opens a shared WhatsApp link to a festival activity (such as Badminton or Carrom) on their phone. Instead of landing on an empty "Matches (0)" or "Draw" screen and hunting for the player list, the **Participants** tab appears **first** and opens **by default** whenever no draw or matches have started yet. Plain, everyday language and optional tap-to-read **Info (`i`)** tooltips explain what the list is (*"This official participant list will be used to build the tournament draw once registration closes — please check your name and details"*), what each tab means, and how to suggest a fix without computer jargon.

**Why this priority**: Before tournament day, 95% of visitors open the activity link solely to verify whether their name, partner, village, and division are listed correctly. Showing Participants first immediately eliminates confusion and support calls.

**Independent Test**: Open a published activity link on both a phone screen and a desktop screen before matches exist, and verify that Participants is the first tab and active by default, plain EN/HI helper text and Info (`i`) explanations work with one tap, and once matches are underway visitors can still switch cleanly to Matches or Draw.

**Acceptance Scenarios**:

1. **Given** a published festival activity whose registrations are open or closed (and matches have not yet started), **When** any visitor opens the activity page, **Then** the **Participants** tab is positioned first in the tab bar and is selected by default so the participant list is immediately visible without extra clicks.
2. **Given** an activity whose tournament draw has been locked and matches are actively being played or completed, **When** a visitor opens the activity page, **Then** Participants remains first in the tab order while visitors can still switch effortlessly to Draw, Standings, or Matches (and the page clearly indicates whether the list is still open for edits or locked for the draw).
3. **Given** a non-technical visitor viewing the page in English or Hindi, **When** they tap any **Info (`i`)** icon next to the participant sheet, status badge, or edit action, **Then** a short, plain-language explanation opens in their chosen language explaining what that section means and what action they can take.
4. **Given** a published activity page viewed on a mobile phone, **When** a visitor switches between divisions/categories (e.g., *Men Singles*, *Men Doubles*, *Women Singles*) or searches for their name/village, **Then** every button, tab, and search control is large enough for comfortable thumb tapping and requires zero pinching or horizontal wrestling.

---

### User Story 2 - Mobile-Friendly Interactive Participant Sheet & Suggest-Edit Workflow (Priority: P1)

A participant or unit coordinator reviews the official participant sheet across one activity or the entire festival to verify spellings, village/unit names, doubles partners, divisions, or missing details before draws are locked. On desktop, they see a clean, searchable, filterable spreadsheet table displaying all approved source-of-truth fields. On a phone, they can effortlessly navigate either via compact **tappable participant cards** (with search, category/village filter, and expandable details) OR a smooth **Sheet View** toggle (with a frozen Player Name column and horizontal scroll cue) so finding and checking any row takes seconds.

Spotting a mistake (for example, a misspelled name, wrong village, missing doubles partner, or wrong age division), the user taps **"Suggest Edit"** right on that row. A simple, step-by-step drawer opens pre-filled with that participant's current visible details, letting them enter the corrected values and a short reason. Submitting sends the suggestion straight to the organizer approval inbox (never overwriting the live list directly) and shows a clear confirmation notice with a reference code.

**Why this priority**: This participant list is the single source of truth that drives every bracket, draw, and schedule once locked. Letting families and unit coordinators spot and submit corrections directly on the sheet — while keeping Staff/Admin approval in control — eliminates WhatsApp back-and-forth and guarantees accurate draws on event day.

**Independent Test**: Open the participant sheet on both mobile and desktop, switch between Card View and Sheet View, search for a participant by name or village, tap **Suggest Edit** on a row, change the spelling and doubles partner, submit, verify the live list stays unchanged until staff approves, and confirm an organizer sees the before/after diff in the review inbox and can approve or reject in one tap.

**Acceptance Scenarios**:

1. **Given** an activity or festival with imported or registered participants, **When** a visitor opens the Participant Sheet, **Then** public visitors and regular members see all 9 public-safe source-of-truth fields (`Game / Activity`, `Play Format`, `Group`, `Age Tier`, `Category`, `Player Name`, `Partner / Team`, `Village / Unit`, `Status`) — with zero personal contact or demographic details exposed — while authorized Staff/Admins see all 17 fields (including contact/demographic details and staff notes), all with live search (by name, partner, or village/unit) and quick filters (by game/activity, category/division, and village/unit).
2. **Given** a visitor on a mobile phone (`< 768 px`), **When** viewing the Participant Sheet, **Then** it opens in a clean, thumb-friendly **Card View** showing key details at a glance with a single tap to expand full visible fields, plus an optional **Sheet View** switch with a sticky player-name column for people who prefer scanning rows like Excel.
3. **Given** any visitor or signed-in member spots an error on a participant row while the list is not yet locked for a draw, **When** they tap **"Suggest Edit"** on that row (no login required, rate-limited), **Then** a simple bilingual form opens showing the row's current public details and plain-language fields for what to change (name spelling, village/unit, partner, division/category, withdrawal request, or blind private updates for phone, DOB/age, gender, father's name, or district), plus an optional note explaining the correction.
4. **Given** a user submits an edit suggestion, **When** the submission succeeds, **Then** the official live list does **not** change immediately; instead, the suggestion enters the staff/admin approval inbox showing a clear side-by-side "Current vs. Suggested" comparison, and the row subtly indicates a pending review if relevant while the submitter receives a plain confirmation message.
5. **Given** an Admin or Festival Organizer reviews a pending edit suggestion in the approval inbox, **When** they click **Approve**, **Then** the official participant profile and/or event registration updates immediately (and syncs to offline devices), updating the single source of truth used for draws; if they click **Reject** with an optional reason, the official list stays untouched.
6. **Given** a category's draw has already been locked or its activity is marked **Live / Completed**, **When** a visitor views that list, **Then** a clear banner explains that the official list is now locked for the tournament draw and row edit suggestions for that locked division are disabled (preventing mid-tournament drift).

---

### User Story 3 - Signed-In Member Comments, Critiques & Improvement Notes (Priority: P2)

A signed-in community member wants to leave general feedback, a constructive critique, an improvement suggestion, or a question about the event or a specific game (for example, *"Can 60+ Badminton start after 10 AM?"* or *"Great organization — please add drinking water near Court 2"*). Visitors who are not signed in see a friendly prompt (**"Sign in to leave a note or suggestion"**) with an Info (`i`) tooltip explaining why membership sign-in is required; signed-in members can pick a simple topic tag (*Suggestion / Improvement*, *Question*, *Appreciation*, *Issue / Concern*), write their note in English or Hindi, and submit it cleanly. Event organizers and admins can reply officially and moderate inappropriate posts.

**Why this priority**: Giving community members an organized, accountable channel for ideas and constructive feedback builds trust and captures real improvement insights without polluting WhatsApp groups — while requiring sign-in keeps feedback respectful and spam-free.

**Independent Test**: Visit the event/activity page while signed out (verify posting is blocked with a clear sign-in prompt), sign in as a member, post a categorized improvement note, verify it appears according to the visibility rule, reply as an organizer with an official organizer badge, and verify an admin can hide/remove an abusive note.

**Acceptance Scenarios**:

1. **Given** an anonymous visitor who is not signed in, **When** they view the Feedback & Notes section on an event or activity page, **Then** they cannot submit a note and see a clear **"Sign in to post a note or suggestion"** button alongside a short Info (`i`) explanation.
2. **Given** a signed-in community member, **When** they choose a note type (*Improvement / Idea*, *Question*, *Critique / Issue*, *Appreciation*), type a note (up to 1,000 characters), and submit, **Then** the note is saved with their member name, locality (if set), timestamp, and topic label, and is publicly readable on the event/activity community feedback board (alongside any official organizer replies) unless hidden by a moderator.
3. **Given** a signed-in member who posted a note, **When** they decide to edit or delete their own note, **Then** they can update or delete their own note with a confirmation prompt.
4. **Given** a Festival Organizer or Global Admin reviewing community notes, **When** they post an official reply or hide an inappropriate/off-topic note, **Then** their reply is highlighted with an **Organizer** badge, and hidden notes are removed from member/public view while preserving an audit trail.

---

### User Story 4 - Festival-Wide Master Sheet & Source-of-Truth Lock Indicator (Priority: P2)

An organizer or community member wants to inspect the **entire festival's** participant sheet across all games and cultural events in one place (not just one game at a time), filter by their own village/unit (e.g., *Baroda* or *Sagwara*) to verify all entries from their unit at once, and clearly see whether each division is still **Open for Verification** or **Locked for Draw**.

**Why this priority**: Unit coordinators and families often play in 2–3 different activities. A festival-level participant sheet with Activity + Division + Village filters lets a coordinator verify their entire unit's entries in under two minutes.

**Independent Test**: Open the festival's master Participants Sheet, filter by a single village/unit (e.g., *Sagwara*), verify entries across multiple activities appear together, check the open/locked status indicator on each row, and submit a row edit suggestion directly from the master sheet.

**Acceptance Scenarios**:

1. **Given** a published festival with multiple activities, **When** a user opens the festival-level **Participants** view, **Then** they can view all registered entries across activities, filter by **Game / Activity**, **Category / Division**, and **Village / Unit**, and search by player or partner name.
2. **Given** some divisions have locked draws while others are still open, **When** viewing the master sheet, **Then** each row clearly displays whether its list is **Open for checks** or **Locked for draw**, enabling **Suggest Edit** only on unlocked rows.
3. **Given** an Organizer approves a pending edit suggestion submitted from either the activity sheet or the festival master sheet, **When** the organizer later locks the draw for that division, **Then** the draw is generated directly from that exact updated participant list (single source of truth).

---

### Edge Cases

- **Locked draw or Live activity during in-flight edit suggestion**: If a visitor opens the "Suggest Edit" drawer before a draw is locked, and an organizer locks the draw before the visitor clicks Submit (or before staff clicks Approve), the system clearly informs the user/staff that the division is now locked for the draw rather than silently altering a live bracket.
- **Duplicate or repeated edit suggestions on the same row**: If two people (or the same person twice) suggest edits for the same participant row before the first is reviewed, both suggestions appear clearly in the staff review inbox with timestamps so staff can approve the right one and reject duplicates without data corruption.
- **Doubles pair row edits**: When a visitor taps **Suggest Edit** on a paired Doubles row (`Player A & Player B`), the form lets them specify whether the fix is for Player A's details, Player B's details, or changing/splitting the partner, so staff can apply it cleanly without breaking the pair.
- **Unpaired Doubles (`Looking for a partner`)**: A participant marked `Looking for a partner` can tap **Suggest Edit** to propose a specific partner name; upon staff approval, organizers can pair them directly.
- **Very long participant lists on low-end phones**: Lists with 100–500 participants remain smooth and responsive on budget Android phones through clean search, category/unit filters, and progressive rendering/pagination without freezing the browser.
- **Hindi / Devanagari search and input**: Searching by Hindi or English names (e.g., `कन्दर्प`, `बांसवाड़ा`, `Sagwara`), entering edits in Devanagari or English, and posting Hindi feedback notes all work seamlessly and preserve exact user-entered text.
- **Rate limiting and abuse protection**: Public/member submission endpoints enforce reasonable rate limits and character caps so automated bots or accidental double-taps cannot flood the organizer review inbox or comments feed.
- **Privacy protection on edit suggestions**: When anyone submits a private-field correction (such as a corrected mobile number, DOB, or father's name), that private value is visible **only** to authorized Event Organizers/Admins in the staff review inbox — never publicly displayed on the sheet or to other members.
- **Offline viewing**: Previously loaded participant lists remain readable offline on the PWA; attempting to submit an edit suggestion or comment while offline shows a plain bilingual message asking the user to reconnect (no silent failures).

## Requirements *(mandatory)*

### Functional Requirements

#### Public Page Navigation & Plain-Language UX

- **FR-001**: On every public activity page, the **Participants** tab MUST be ordered **first** in the tab bar and MUST be selected **by default** whenever no draw has been locked and no matches/performances have started yet.
- **FR-002**: The public activity and festival pages MUST display a clear, plain-language source-of-truth status banner explaining whether the participant list is currently **Open for verification & edit suggestions** or **Locked for the tournament draw**, accompanied by a tap-friendly **Info (`i`)** helper explaining how the list connects to the official draw.
- **FR-003**: Key non-obvious controls and concepts on the public participant sheet and feedback area (Source-of-Truth list, Suggest Edit approval flow, Sheet vs. Card view, Sign-in requirement for notes, Locked for draw) MUST provide tap-friendly **Info (`i`)** tooltips/popovers written in plain, non-technical English and Hindi.

#### Interactive Participant Sheet & Mobile Navigation

- **FR-004**: The public event and activity pages MUST provide an interactive **Participant Sheet** displaying every active registered participant/pair/team in the selected division (or across the festival in the master view) with live search (by player name, partner/team, and village/unit) and quick filters (activity, category/division, village/unit, and status/pairing state).
- **FR-005**: In strict compliance with Constitution Principle II, the Participant Sheet MUST display **only** the 9 public-safe source-of-truth fields (`Game / Activity`, `Play Format`, `Group`, `Age Tier`, `Category`, `Player Name`, `Partner / Team`, `Village / Unit`, `Status`) to anonymous visitors and non-staff members, strictly omitting phone numbers, emails, dates of birth, ages, genders, father's/husband's names, districts, and staff notes; authorized Staff/Admins viewing the same sheet MAY display all 17 canonical fields (matching Staff Export).
- **FR-006**: On mobile phones (`< 768 px`), the Participant Sheet MUST default to a scannable, touch-friendly **Card View** (expanding on tap to show all visible fields and the **Suggest Edit** action), AND provide a one-tap toggle to **Sheet View** (a spreadsheet-style table with a sticky Player Name column and clear horizontal scroll affordance). On desktop (`≥ 1024 px`), it MUST default to the clean multi-column **Sheet View** with an optional Card View toggle.
- **FR-007**: All interactive controls (tabs, category chips, Info icons, view toggle, search/filter inputs, Suggest Edit buttons, and drawer actions) MUST meet touch-friendly accessibility standards (`≥ 48 px` minimum touch targets, `≥ 16 px` body text) with complete English and Hindi bilingual parity.

#### Direct Edit Suggestions & Staff/Admin Approval Flow

- **FR-008**: Every unlocked participant row in the Participant Sheet MUST expose a clear, one-tap **"Suggest Edit"** action (and a top-level **"Missing from list? Add entry"** link to the existing registration form).
- **FR-009**: Any visitor (anonymous guest or signed-in member) MUST be able to submit a row **Suggest Edit** request without signing in, protected by rate limiting and organizer approval; if the user is not signed in, the form MUST collect an optional submitter name and optional callback contact (stored strictly staff-only) so organizers can verify the correction if needed, whereas signed-in members have their profile linked automatically.
- **FR-010**: The **Suggest Edit** form MUST pre-fill the row's currently visible details and allow proposing changes to any supported field — `Player Name`, `Village / Unit`, `Category / Division` (move division), `Partner / Team` (request/fix partner), `Withdraw entry`, plus optional private-detail updates (`Mobile No.`, `Date of Birth` / `Age`, `Gender`, `Father's / Husband's Name`, `District`) — together with a plain-language reason/note (max 500 characters).
- **FR-011**: Submitting an edit suggestion MUST NEVER modify the live participant list directly; it MUST create a pending review item linked to the target registration/category, return a confirmation message (with reference code), and enforce rate limiting to prevent spam.
- **FR-012**: Pending edit suggestions MUST appear in the festival's existing staff/admin review inbox (or a dedicated tab within it), clearly displaying the **Current value vs. Suggested value** for each changed field, the submitter's name/contact (staff-only), and the reason note.
- **FR-013**: Authorized Event Organizers, Festival Admins, and Global Admins MUST be able to **Approve** (applying the approved field changes directly to the official member profile and/or event registration, bumping sync versions, and recording an audit entry) or **Reject** (with an optional staff note) each edit suggestion in one action.
- **FR-014**: Once a category's draw is locked or its activity is marked **Live** or **Completed**, new edit suggestions targeting that category MUST be disabled in the UI and rejected by the server with a clear explanation that the official list is locked for the draw.

#### Member Comments, Critiques & Improvement Notes

- **FR-015**: The public event and activity pages MUST include a dedicated **Comments & Improvement Notes** section where **only signed-in community members** can submit notes; unsigned visitors MUST see a clear sign-in call-to-action explaining that membership sign-in is required before posting.
- **FR-016**: Each submitted note MUST include a simple topic category (*Improvement / Idea*, *Question*, *Critique / Issue*, or *Appreciation*), note text (plain text, 5–1,000 characters), optional scope (whole festival or specific activity), author reference, and timestamp.
- **FR-017**: Visible (non-hidden) member comments, critiques, improvement notes, and official organizer replies MUST be publicly readable on the event and activity pages (exposing only author display name, optional village/unit locality, topic label, note text, timestamp, and organizer reply — zero private member contact details), while creating, editing, or deleting a note strictly requires signing in as a community member.
- **FR-018**: Signed-in members MUST be able to edit or delete their own notes (with confirmation before deleting).
- **FR-019**: Event Organizers and Admins MUST be able to post an official reply (badged as **Organizer**) to any note and hide/moderate inappropriate notes with an audit log entry.
- **FR-020**: All user-entered names, edit suggestions, and feedback notes MUST render verbatim as typed (supporting English and Hindi/Devanagari) while protecting against unsafe markup injection, and private fields submitted in edit suggestions MUST NEVER leak to public pages or non-staff users.

### Key Entities *(include if feature involves data)*

- **Participant Sheet Row (View)**: A unified, privacy-filtered projection of an active Event Registration combined with its Activity, Category/Division (Play Format, Group, Age Tier), Participant/Pair/Team names, Village/Unit, Pairing/Entry Status, and Draw-Lock state — serving as the visible representation of the event's single source of truth.
- **Registration Edit Suggestion**: A structured, pending change request linked to a specific Festival, Activity, Category, and Event Registration, storing the submitter identity (member profile or guest name/phone if anonymous allowed), proposed field changes (before/after snapshot), reason note, reference code, status (`Pending`, `Approved`, `Rejected`), reviewer, and review timestamp.
- **Event Feedback Note**: A member-authored comment, critique, question, or improvement suggestion attached to a Festival (and optionally a specific Activity), storing the author's member profile, topic category, text body, optional organizer reply (with replier & timestamp), visibility/moderation state (`Visible`, `Hidden`), and timestamps.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of visits to a pre-draw published activity link land directly on the **Participants** tab as the first and active tab with zero extra clicks required to see the participant list.
- **SC-002**: A first-time, non-technical mobile user can locate their own name on a 50+ participant list and submit a row edit suggestion in under **60 seconds** without needing instructions from an organizer.
- **SC-003**: On mobile viewports (`360 px`–`430 px`), users can read every visible field of a participant entry in Card View with **zero unintentional horizontal page overflow**, and can switch cleanly to Sheet View with a frozen Player Name column in one tap.
- **SC-004**: 100% of approved edit suggestions update the official participant list immediately and accurately flow into the locked draw with **zero manual re-typing** by organizers.
- **SC-005**: 100% of unauthenticated attempts to submit a comment/improvement note are blocked cleanly and guided to sign in, while signed-in members can post a note in under **30 seconds**.
- **SC-006**: Automated privacy verification confirms **0 private fields** prohibited by the Constitution ever appear to unauthorized viewers on the public participant sheet, edit suggestion flow, or comments section.
- **SC-007**: 100% of new tabs, sheet headers, Info (`i`) tooltips, edit suggestion labels, approval inbox labels, and feedback note prompts have complete English and Hindi bilingual parity with zero missing translation keys.

## Assumptions

- **Single source of truth preserved**: The existing Event Registration table (populated by Excel import, public pre-registration approval, walk-in entry, or self-join) remains the sole source of truth for draws and brackets; approved edit suggestions update those exact records in place rather than creating a separate shadow spreadsheet.
- **Reuse of existing authentication**: Member sign-in continues to use the platform's existing shared community sign-in flow (no separate password or sign-up mechanism is introduced).
- **Reuse of existing organizer review inbox**: Staff approval of row edit suggestions integrates cleanly into the existing Event Manager **Requests** review workflow so organizers have one unified approval queue instead of multiple scattered dashboards.
- **No external third-party spreadsheet embed**: The interactive participant sheet is built natively inside the community web/PWA app (no external Google Sheets embed that could expose private links, break Hindi localization, or lose sync with the event's source of truth).
