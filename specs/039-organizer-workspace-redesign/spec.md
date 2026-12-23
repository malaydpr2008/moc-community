# Feature Specification: A clear workspace for organizers

**Feature Branch**: `feat/spec-039-workspace-redesign`

**Created**: 2026-12-22

**Status**: Drawn, and approved by the owner on 2026-12-23. The event page is being built; progress in [tasks.md](tasks.md)

**Input**: Owner request of 2026-12-22: "admin workspace for event is a total mess. redo full site ui ux and make it user friendly. you can rework everything to give our site a great asthetic as well as user friendly interface." Request of 2026-12-23: "redesign our workspace. draw pages and a good
structure, pay attention specially to event management page [...] and also expose features properly if we forget to wire some of them."

**Pictures**: [New workspace for organizers](https://claude.ai/artifact/UQJcgewyd6GEirTZ7L6MXb)

**Related**: Public side in [spec 038](../038-public-site-redesign/spec.md). Live schedule and controllers in [spec 042](../042-live-schedule-and-controllers/spec.md).

## What exists today

- One page holds everything about an event. On a phone, eight buttons, five stages, the registration box, four sheet buttons, warnings and the import box come first. The six sections begin after about two screens.
- "Requests" then has four more sections, and nominations have four more inside. The reader is three levels deep.
- The same papers open from three places. People and papers are separate pages without a way between them.
- Settings used once, such as dates and fees, take the same space as work done every day.
- Nothing says what has to be done next.

Measured on 2026-12-23 on a 360 x 740 phone, with a made-up event of 92 matches:

| Page | Phone screens | Buttons and fields |
|---|---|---|
| Workspace | 30 | 211 |
| Event, Lists | 8 | 115 |
| Event, Draws & Results | 9 | 67 |
| Event, Schedule & Live | 16 | 232 |
| Papers | 161 | 45 |

Features without a proper way to them: the change history has no page at all. Notices and information for visitors are written
only on the public page. Awards, the honours list, the big screen, codes for scorers and undoing an import are each
hidden inside another page.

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

**Independent Test**: Ask an organizer to print a check-in sheet, approve a request, change a last date and enter a result.

**Acceptance Scenarios**:

1. **Given** the event, **When** the menu is shown, **Then** it has these places and no others:

| Place | Holds |
|---|---|
| Today | Tasks, four quick actions, key numbers. On event days: Control, live matches |
| Entries | Requests, People, Lists (import, undo, export, lock the final lists) |
| Games | All games. **One page for each game**: Entries, Draw, Matches, Winners, and its settings |
| Schedule | Plan, Matches, Control |
| Papers | Every printout in one list. A paper opens only when it is chosen |
| More | This event: settings, volunteers, event admins, news, notices and information for visitors, awards and honours, big screen. Website: members, teams, roles, change history, games and draw shapes, volunteer record, all events, site settings |

   On a phone the bar at the bottom has Today, Entries, Games, Schedule and More; Papers is in More. On a computer all are at the side.

2. **Given** any of these places, **When** it opens, **Then** there is at most one row of sections inside, never a second.
3. **Given** a phone, **When** the menu is used, **Then** it is reached with the thumb. On a computer it stands at the side.
4. **Given** a paper or tool, **When** it is looked for, **Then** it has one home. Other pages may link to it.

---

### User Story 3 - Volunteers see only their work (Priority: P2)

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
2. **Given** that person, **When** the page opens, **Then** staff can add an entry, correct a detail and see the history.

### Edge Cases

- No internet: places that work offline stay open, and the others say that they need internet.
- Unsaved changes: leaving the page asks first.
- An organizer of one event sees only that event.
- Old bookmarks and links in printed guides still lead to the right place.
- Closing digitization, publishing and deleting ask before they happen and say what they change.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Each event MUST open on "Today" with its tasks, ordered by urgency.
- **FR-002**: Tasks MUST include waiting requests, possible repeats, people over the limit, players without a partner, games without a draw, missing schedule, results not yet published, people who ask to volunteer, and news that waits. On event days: matches without a scorer, missing results and places that run late.
- **FR-003**: The workspace MUST have the six places of story 2, each with its own address.
- **FR-004**: There MUST be at most one row of sections inside a place.
- **FR-005**: Every function of today MUST have exactly one home. The table "Old place and new place" below MUST be kept complete, and nothing may be lost.
- **FR-006**: What each person sees MUST follow their role. The server MUST refuse as well.
- **FR-007**: One search MUST find people by name in either language, mobile, village and number.
- **FR-008**: A person's page for staff MUST have all entries, details and history, with the actions the role allows.
- **FR-009**: Lists MUST be tables on computers and cards on phones, and allow the same choice for many entries at once.
- **FR-010**: Old addresses MUST lead to the new places.
- **FR-011**: Scoring, judging, lineups, walk-ins and schedule control MUST keep working without internet, and queued changes MUST NOT be lost by the change.
- **FR-012**: The very large screens MUST be divided, so that opening one place loads only that place.
- **FR-013**: The owner MUST see and approve pictures of Today, Entries, Games, one game, and a person's page before they are built.
- **FR-014**: The words of spec 038 MUST be used here too, in both languages.

- **FR-015**: The change history MUST have a page for global admins, and private values MUST NOT appear in it.
- **FR-016**: The settings, volunteers and rules of an event MUST NOT be repeated on its other pages. No button may float over the content.
- **FR-017**: All kinds of requests (new entry, correction, "This is me", nomination) MUST be in one list with one choice of kind.

### What is redesigned

- **Drawn new**: the event page with Details, Lists, Requests, Draws & Results, Schedule & Live and Winners; Print papers; a
  first page for the change history.
- **Small repair**: Workspace home, Events, Games and dates, People and limits, People and roles; the floating button goes.
- **Stays as it is**: Control and All matches, Plan the days, Event admins, Volunteers, News, Awards, Teams, Library, Draw shapes,
  New event, Practice event, Start fresh, Site settings, Volunteer record.

### Old place and new place

| Old place | New place |
|---|---|
| Event page, buttons at the top | Today, More, and the page each belongs to |
| Event page, Details | More, Event settings. For a game: Game settings |
| Event page, Lists | One game, Entries |
| Event page, Draws & Results | One game, Draw and Matches |
| Event page, Winners | One game, Winners |
| Event page, Requests, with its four inner sections | Entries, Requests |
| Event page, Schedule & Live | Schedule: Plan, Matches, Control. "Mark Live" goes, because Control does it |
| Import and export box, undo an import, final lists | Entries, Lists |
| Participants and members (`/people`) | Entries, People, with a page for each person |
| Games and dates (`/games`), hide empty groups | Games |
| Paper pack and the separate print pages | Papers |
| Control and its floating button | Schedule, Control; on event days also Today |
| Volunteers, event admins, news | More, This event |
| Notices and information for visitors | More, This event (was only on the public page) |
| Awards, honours list | More, Awards and honours |
| Big screen | Schedule and More |
| Codes for scorers | Papers; on event days also Today |
| Change history | More, What changed (had no page) |
| Members, teams, roles | More, Website |
| Library, draw shapes | More, Games and draw shapes |
| Site settings, start fresh | More, Site settings |
| Events list, new, delete, practice event | More, All events, and the name of the event at the top |
| Volunteer record | More, Website (owner only) |
| Offline conflicts | Today, when there are some |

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
