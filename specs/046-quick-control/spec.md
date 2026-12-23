# Feature Specification: Quick control of matches, results and times

**Feature Branch**: `feat/spec-046-quick-control`

**Created**: 2026-12-22

**Status**: Approved by the owner on 2026-12-23 and live since that day, except the open [tasks](tasks.md). Pictures: Control, Schedule, Score, Lemon Race and Running late on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Changed on 2026-12-23** by [decision 0020](../../docs/adr/0020-people-run-the-schedule.md), once [spec 057](../057-schedule-run-by-people/spec.md) is built. Replaced: story 2 and FR-006 for a finished match
(any event admin opens it again, and a tiny line says who), story 3 scenarios 1 and 3 and FR-008 (no "late" and "too long" alerts), story 8 (the schedule page). New: finish without a result.

**Input**: Owner, 2026-12-22: "I need to make super quick decisions and cant afford to go to workspace and search for
buttons … making matches live within 1 second, post quick results within 5 seconds … a solo guy is handelling such thousand
people hundred events alone."

**Related**: [The idea](../../docs/13-running-an-event-alone.md). Replaces stories 1 and 2 of
[spec 042](../042-live-schedule-and-controllers/spec.md). Helpers use the same screens through [spec 047](../047-helpers/spec.md).

## What exists today

- A schedule with places, live status for games, a quick result sheet, live points and ball by ball. Each is on a different
  staff screen, and a result can be refused because the game was not set live first.
- Public pages have no controls.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start in one tap, result in two (Priority: P1)

The organizer opens Control from any page. It lists each place with its match. Start makes it live. Result asks who won,
and one tap on a name saves it. The next match of that place then stands ready.

**Why this priority**: These two actions happen hundreds of times in two days.

**Independent Test**: Take ten made-up matches on three places from ready to done with one thumb, with a stopwatch.

**Acceptance Scenarios**:

1. **Given** a ready match, **When** Start is tapped, **Then** the phone shows it as live within 1 second, also without internet.
2. **Given** a match whose game was never set live, **When** Start is tapped, **Then** the game, its place and the match all
   become live by this one tap. No other screen is needed.
3. **Given** a live match, **When** Result and then a name are tapped, **Then** the winner is saved, goes on to the next
   round, and the next match of the place shows its Start button.
4. **Given** a saved winner, **When** nothing more is entered, **Then** the result is valid and shown without a score.
5. **Given** a match with live points or balls, **When** it reaches its end there, **Then** the result is saved and nobody
   has to enter it again.

---

### User Story 2 - Undo (Priority: P1)

**Why this priority**: Without a safe way back, nobody dares to work this fast.

**Independent Test**: Make each kind of action wrongly, undo it, and compare every screen with the state before.

**Acceptance Scenarios**:

1. **Given** any action of Control, **When** it is done, **Then** a line says what happened, with Undo beside it, until the
   next action.
2. **Given** a wrong result, **When** Undo is tapped, **Then** the match is live again, with its old start time and points,
   and the wrong winner leaves the next round.
3. **Given** the next-round match has already started, **When** someone undoes the earlier result, **Then** the site explains
   this and offers to open that match. Nothing is changed.
4. **Given** the last changes of the day, **When** the organizer opens them, **Then** each shows who did it and when, and can be
   undone while the rule above allows it.

---

### User Story 3 - Needs you (Priority: P1)

**Why this priority**: One person cannot read a list of all places again and again.

**Independent Test**: Let one match run longer than usual and start one late, among six normal places.

**Acceptance Scenarios**:

1. **Given** the places, **When** a match is late or runs longer than usual for its game, **Then** it is listed under
   "Needs you", and the number shows on every page of the organizer.
2. **Given** the open list, **When** a card is dealt with, **Then** it stays in its place until the list is opened again, so
   that a second tap never hits another match.
3. **Given** a place that a helper looks after, **When** its match is only a little late, **Then** the helper is reminded first,
   and the organizer sees it after 5 more minutes.

---

### User Story 4 - Black buttons on the public pages (Priority: P1)

**Why this priority**: The owner looks at the same pages as everyone, and wants to act there.

**Independent Test**: Open the front page, the schedule, a game and a match as visitor, helper and organizer.

**Acceptance Scenarios**:

1. **Given** an organizer, **When** they open these pages, **Then** each match has its Start or Result button in black, and a
   black bar opens Control, search and alerts.
2. **Given** a visitor or member, **When** they open the same page, **Then** no control is there, and the server refuses such a
   change from them.

---

### User Story 5 - A player is not here (Priority: P1)

**Why this priority**: Missing players are the most common reason for a waiting court.

**Independent Test**: Call both players again, then give the match to one side, then undo.

**Acceptance Scenarios**:

1. **Given** a ready match, **When** "Not here" is tapped, **Then** the organizer can call both again, say which side did not
   come, or say that nobody came.
2. **Given** one side did not come, **When** this is chosen, **Then** the other side goes on, and the result says that the match
   was not played.
3. **Given** nobody came, **When** this is chosen, **Then** the match is put aside, the next one gets ready, and it can be
   brought back later.

---

### User Story 6 - Running late (Priority: P1)

**Why this priority**: The times will slip, and wrong times on the site are worse than none.

**Independent Test**: Move one place by 10 minutes and all by 30, and compare the times on a second phone.

**Acceptance Scenarios**:

1. **Given** the schedule, **When** the organizer moves one place or all by 5 to 45 minutes, **Then** matches that have not
   started move, and the new end of the day is shown before saving.
2. **Given** a break or rain, **When** it is started, **Then** the places stop, everyone sees why, and one tap goes on and moves
   all times by the length of the break.
3. **Given** moved times, **When** the organizer leaves the tick, **Then** only people whose match moved get one alert.

---

### User Story 7 - Races, stage programs and fun games (Priority: P2)

**Why this priority**: They are many, but each has only one result.

**Independent Test**: Enter the first three of a race with three taps, and run six performances one after another.

**Acceptance Scenarios**:

1. **Given** a race, **When** names are tapped in the order of finish, **Then** they become 1st, 2nd and 3rd. A second tap takes
   one back.
2. **Given** a stage program, **When** "Done, call the next one" is tapped, **Then** the next performer is shown as live.
3. **Given** a program with judges, **When** all performances are done, **Then** places come from the marks. Control offers to
   post the winners and never invents an order.

---

### User Story 8 - Schedule for everyone (Priority: P1)

**Why this priority**: It answers "when do I play" for a thousand people, so that they do not ask the organizer.

**Independent Test**: Find a given player's next match on a phone within 10 seconds.

**Acceptance Scenarios**:

1. **Given** the schedule page, **When** it opens, **Then** it shows Live now, Next and Done, with a day switch and "My matches".
2. **Given** moved times, **When** they are saved, **Then** the page says how late the day runs and shows the new times.
3. **Given** a place without fixed times, **When** it is shown, **Then** it gives the order only.

### Edge Cases

- Two people act on the same match at the same moment: the organizer's action wins over a helper's. The other person is told.
- Start is tapped while another match is live at that place: the site asks for that match's result, or "both are playing".
- A player is live at two places: Start works, with a warning.
- A phone without internet for an hour sends 20 changes: they arrive in order, with the times at which they were made.
- A draw in a knockout: the site asks who goes on.
- The two sides are not known yet: the match cannot start, and the site says which match it waits for.
- The day passes midnight: a match belongs to the day on which it was planned.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Control MUST open with one tap from every page, for organizers and helpers with a place.
- **FR-002**: Start MUST take one tap, and the result two, without typing, waiting or a question, except for the cases above.
- **FR-003**: One Start MUST set everything that belongs to it (match, place, game, event day). One Undo MUST take exactly
  this back.
- **FR-004**: Start, result, undo, not here, moving times and breaks MUST work without internet and be sent later in order.
- **FR-005**: A result MUST be valid with only a winner. Score, points and photo MUST be possible later.
- **FR-006**: A correction of the winner MUST correct the next round, as long as that match has not started.
- **FR-007**: The usual length of a match MUST come from the plan at first, and from finished matches of the same game after
  five of them.
- **FR-008**: "Late" MUST mean 5 minutes after the planned time, and "too long" one third more than usual. An organizer MUST be
  able to change both.
- **FR-009**: Cards MUST keep their place on the screen while the list is open.
- **FR-010**: Controls on public pages MUST be black, and nothing else on those pages MAY be.
- **FR-011**: Every change MUST be in the history with name, time and place.
- **FR-012**: The server MUST check every change against roles. Hiding a button is not enough.
- **FR-013**: Control MUST be usable with one thumb on a 360 px phone, in both languages, in sunlight (dark text on white).
- **FR-014**: Alerts about a result MUST go out only after the time for Undo has passed ([spec 048](../048-alerts/spec.md)).
- **FR-015**: Public pages MUST show no private details, also in the replies of the server.
- **FR-016**: A match that people report as being played (spec 051, story 8) MUST be under "Needs you", with "Make it live" as its button.

### Key Entities

- **Place**: a court, table, board, ground or stage, with a name in both languages. It is the same place on every day.
- **Match of a place**: ready, live, done, not played, put aside; with planned and real times.
- **Action**: what was done, by whom, when, what it changed, and whether it was undone.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From a locked phone with the site open, Start takes under 3 seconds. From the open list it takes under 1 second.
- **SC-002**: A result takes under 5 seconds, measured on 20 matches with a cheap phone.
- **SC-003**: With internet, other staff see a change within 5 seconds, visitors within 15 seconds.
- **SC-004**: A practice day with 40 made-up matches on 8 places is run by one person with 2 helpers, and no match is left
  live for more than 10 minutes after its end.
- **SC-005**: With flight mode on for 15 minutes, no action is lost or counted twice.

## Assumptions

- The draws and the first schedule are made before the day.
- Places have names, and each match is given to a place or waits without one.

## Out of scope

- Moving matches by hand on the laptop schedule, and making the plan (spec 041).
- Setting points while playing (existing screens, see spec 047 story 5).
