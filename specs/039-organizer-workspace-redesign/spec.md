# Feature Specification: A clear workspace for organizers

**Feature Branch**: `feat/spec-039-workspace-redesign`

**Created**: 2026-12-22

**Status**: Ready for planning. The owner approves the look before it is built (FR-013)

**Input**: Owner request of 2026-12-22: "admin workspace for event is a total mess. redo full site ui ux and make it user friendly. you can rework everything to give our site a great asthetic as well as user friendly interface."

**Related**: Public side in [spec 038](../038-public-site-redesign/spec.md). Live schedule and controllers in [spec 042](../042-live-schedule-and-controllers/spec.md).

## What exists today

- One page holds everything about an event. On a phone, eight buttons, five stages, the registration box, four sheet buttons, warnings and the import box come first. The six sections begin after about two screens.
- "Requests" then has four more sections, and nominations have four more inside. The reader is three levels deep.
- The same papers open from three places. Invoices, people and papers are separate pages without a way between them.
- Settings used once, such as dates and fees, take the same space as work done every day.
- Nothing says what has to be done next.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - What needs me now (Priority: P1)

The organizer opens the event and sees a short list of what to do, most urgent first.

**Why this priority**: One or two people run the event. They need the next step, not every tool.

**Independent Test**: Give a test event 3 waiting requests, 2 possible repeats and a game without a draw. All appear, and each opens the right place.

**Acceptance Scenarios**:

1. **Given** open work, **When** the event opens, **Then** each task has a number, a plain sentence and one button.
2. **Given** a finished task, **When** the organizer returns, **Then** it is gone.
3. **Given** the days before, the event days or the time after, **When** the event opens, **Then** the tasks fit that time.

---

### User Story 2 - One place for each job (Priority: P1)

**Why this priority**: Searching costs the most time today.

**Independent Test**: Ask an organizer to print a cash sheet, approve a request, change a fee and enter a result.

**Acceptance Scenarios**:

1. **Given** the event, **When** the menu is shown, **Then** it has these places and no others:

| Place | Holds |
|---|---|
| Today | Tasks, key numbers, notices |
| Entries | Participants, requests, people and repeats, sheets in and out |
| Draws and results | Games, categories, draws, results, winners |
| Schedule | Plan, courts, breaks, live control |
| Papers | Invoices, cash sheet, check-in, all printouts |
| Settings | Dates, registration, fees, honors, helpers, info for visitors |

2. **Given** any of these places, **When** it opens, **Then** there is at most one row of sections inside, never a second.
3. **Given** a phone, **When** the menu is used, **Then** it is reached with the thumb. On a computer it stands at the side.
4. **Given** a paper or tool, **When** it is looked for, **Then** it has one home. Other pages may link to it.

---

### User Story 3 - Helpers see only their work (Priority: P2)

**Why this priority**: A scorer should not have to look past settings on the event day.

**Independent Test**: Sign in as a scorer for one game, a judge and a member manager.

**Acceptance Scenarios**:

1. **Given** a scorer or judge, **When** they open the workspace, **Then** they start with their own matches or performances of today.
2. **Given** a member manager, **When** they open the event, **Then** they see Entries and Papers only.
3. **Given** a place someone may not use, **When** they open its address, **Then** they are refused in plain words.

---

### User Story 4 - Find a person or game from anywhere (Priority: P2)

**Why this priority**: At the desk, people ask about names.

**Independent Test**: Search a name in Hindi, part of a mobile number and a person number.

**Acceptance Scenarios**:

1. **Given** any page of the event, **When** staff search, **Then** they find people, teams and games, and open the person with all entries.
2. **Given** that person, **When** the page opens, **Then** staff can add an entry, correct a detail, print the invoice and see the history.

### Edge Cases

- No internet: places that work offline stay open, and the others say that they need internet.
- Unsaved changes: leaving the page asks first.
- An organizer of one event sees only that event.
- Old bookmarks and links in printed guides still lead to the right place.
- Closing registration, publishing and deleting ask before they happen and say what they change.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Each event MUST open on "Today" with its tasks, ordered by urgency.
- **FR-002**: Tasks MUST include waiting requests, possible repeats, people over the limit, players without a partner, games without a draw, missing schedule, and results not yet published.
- **FR-003**: The workspace MUST have the six places of story 2, each with its own address.
- **FR-004**: There MUST be at most one row of sections inside a place.
- **FR-005**: Every function of today MUST have exactly one home. A table of old place and new place MUST be part of the plan, and nothing may be lost.
- **FR-006**: What each person sees MUST follow their role. The server MUST refuse as well.
- **FR-007**: One search MUST find people by name in either language, mobile, village and number.
- **FR-008**: A person's page for staff MUST have all entries, details, invoice and history, with the actions the role allows.
- **FR-009**: Lists MUST be tables on computers and cards on phones, and allow the same choice for many entries at once.
- **FR-010**: Old addresses MUST lead to the new places.
- **FR-011**: Scoring, judging, lineups, walk-ins and schedule control MUST keep working without internet, and queued changes MUST NOT be lost by the change.
- **FR-012**: The very large screens MUST be divided, so that opening one place loads only that place.
- **FR-013**: The owner MUST see and approve pictures of Today, Entries, Draws and results, and a person's page before they are built.
- **FR-014**: The words of spec 038 MUST be used here too, in both languages.

### Key Entities

- **Task**: worked out from the data each time, not stored: what, how many, how urgent, where to go.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An organizer reaches each of ten common jobs in at most two taps from "Today".
- **SC-002**: Each place shows its own content on the first phone screen.
- **SC-003**: Each function in the table of FR-005 is tried after the change, with none missing.
- **SC-004**: A scorer reaches the scoring of their next match in one tap after opening the workspace.

## Assumptions

- Permissions, rules and data stay as they are. This is about where things are and how they look.
- It is built place by place. A place that is not ready keeps its old page.

## Out of scope

- New scoring or schedule functions.
