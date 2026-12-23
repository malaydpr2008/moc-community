# Feature Specification: Event admins

**Feature Branch**: `feat/spec-054-event-admins`

**Created**: 2026-12-23

**Status**: Approved by the owner on 2026-12-23 and live since that day ([tasks](tasks.md)). Pictures: top row of the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Changed on 2026-12-23** by [decision 0020](../../docs/adr/0020-people-run-the-schedule.md), once [spec 057](../057-schedule-run-by-people/spec.md) is built. Story 3 also gets a list of steps for each match that all event admins
see, and the owner answers requests to open a finished match. Scenario 1 no longer holds for late and long matches. FR-007 (at most five) was dropped earlier (decision 169).

**Input**: Owner, 2026-12-23: "I would like to provide full controls for events and assign 3 people to do most of admin's work
while I'll keep full site control overall … approval tasks of volunteers and assigning them roles can be done by these three
admins as well and they can also manage scheduling … they surely can not create new event or drafts and other things, they remain
in power only during live event."

**Related**: [ADR 0016](../../docs/adr/0016-event-admins.md) with the full table of rights, quick control
[046](../046-quick-control/spec.md), volunteers [051](../051-volunteers-and-duty/spec.md). Takes the place of story 6 of 051.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The owner names event admins (Priority: P1)

**Why this priority**: The owner takes photos at the event and cannot stand at every court.

**Independent Test**: Choose a made-up person, sign in as them, and compare what they can reach with the table in ADR 0016.

**Acceptance Scenarios**:

1. **Given** a person who has signed in once, **When** the owner chooses them and what they are first for, **Then** they are event
   admin of this event only, until the evening after its last day.
2. **Given** an event admin, **When** it is not yet the first event day, **Then** they can approve volunteers, move times and
   approve news, but cannot start a game or enter a result.
3. **Given** the end of the last day, **When** the next evening comes, **Then** they have no rights any more, without anybody doing
   something.
4. **Given** anybody but a site admin, **When** they try to name, change or remove an event admin, **Then** it is refused.

### User Story 2 - Volunteers get a task in one step (Priority: P1)

**Why this priority**: This is the work that takes most of the owner's time today.

**Independent Test**: Approve a made-up volunteer as scorer of one game, sign in as them, then take the task back.

**Acceptance Scenarios**:

1. **Given** a waiting volunteer, **When** an event admin chooses task, game and time and taps once, **Then** the person is approved,
   has the right for just that, and gets an alert.
2. **Given** a given task, **When** it is taken back, or its time is over, **Then** the right is gone at once.
3. **Given** an event admin who volunteers too, **When** they try to give themselves a task, **Then** it is refused.

### User Story 3 - The owner keeps the overview (Priority: P1)

**Why this priority**: Trust needs a way to look and a way to stop.

**Independent Test**: Let an event admin do five things, look at them as owner, undo one, stop all.

**Acceptance Scenarios**:

1. **Given** something that needs somebody, **When** the event admin of that area does not answer for 5 minutes, **Then** all event
   admins get the alert, and after 10 minutes the owner.
2. **Given** the page "Everything at a glance", **When** the owner opens it, **Then** it shows only what nobody answered, how many
   things are live, done and late, and what the event admins did, with Undo.
3. **Given** the button "Stop all event admins", **When** it is tapped, **Then** they can do nothing any more, and one tap lets them
   go on.

### User Story 4 - A missing or late player (Priority: P2)

**Why this priority**: Missing players are the most common reason for a waiting court.

**Independent Test**: Call a made-up player, then add a late one to a group with room, one without room and one with a draw.

**Acceptance Scenarios**:

1. **Given** a match of today, **When** an event admin taps Call, **Then** the phone calls. The page never shows the number, and
   the call is in the history.
2. **Given** a group with room and without a draw, **When** a late person is added, **Then** the usual rules for age, limits and
   double entries hold. With a made draw it is refused with the reason.

### User Story 5 - A practice event (Priority: P1)

**Why this priority**: Event admins and helpers have to try every button before the real days, without touching real entries.

**Independent Test**: Make the practice event, name an event admin in it, start and finish matches, then start over and remove it.

**Acceptance Scenarios**:

1. **Given** a site admin, **When** they tap "Make the practice event", **Then** a hidden event is there with games of the main
   event, made-up people, 42 matches on 8 places from now on, and volunteers who wait, when the main event has a game with matches.
2. **Given** a visitor or a member without a task in it, **When** they open any page or address, **Then** they see nothing of it.
3. **Given** results in the practice event, **When** the site admin starts over, **Then** all is new, and the event admins and their
   alerts stay.
4. **Given** the practice event is removed, **Then** its made-up people and rights are gone, and real people and events are unchanged.

### Edge Cases

- An event without a date: nobody can be named, because the rights would have no end.
- A phone without internet: a change counts by the time it was made, but a stopped event admin sends nothing more.
- A person is event admin and scorer: they keep both.
- The event moves to another day: the rights move with it.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The role MUST belong to one event and MUST always have an end.
- **FR-002**: Every right MUST be opened by name. A new part of the site is closed to event admins until somebody opens it.
- **FR-003**: Event admins MUST NOT see birth dates, addresses, emails or father's names, also not in answers of the server.
- **FR-004**: Only site admins MAY name, change, remove or stop event admins.
- **FR-005**: Every change MUST be in the history with name and time.
- **FR-006**: The server MUST check role, event and time for every change, also for changes that come later from a phone.
- **FR-007**: At most five people MAY be event admin of one event.
- **FR-008**: There MUST be at most one practice event, and it MUST never become public or the main event. The database refuses it too.
- **FR-009**: Made-up people MUST NOT have a phone number, so that a call never reaches a stranger.
- **FR-010**: Practice MUST use the same pages and rules as the real event, and MUST be marked as practice in Control.

### Key Entities

- **Event admin**: person, event, first for (people, games, stage), begin, end, stopped or not.
- **Task**: person, what (scorer, match starter, judge, news writer), game or whole event, half day or all days.

## Success Criteria *(mandatory)*

- **SC-001**: The owner names an event admin in under 30 seconds.
- **SC-002**: A volunteer is approved with a task in under 10 seconds.
- **SC-003**: On the practice day at least 9 of 10 things that need somebody are answered before they reach the owner.

## Assumptions

- The three people are trusted, have a phone with internet most of the time, and have signed in once.

## Out of scope

- Own rights for each area: all event admins may do the same.
- "Mark an entry as not playing" (see ADR 0016).
