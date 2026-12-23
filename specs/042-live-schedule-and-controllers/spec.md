# Feature Specification: Live schedule display, controllers and TV

**Feature Branch**: `feat/spec-042-live-schedule`

**Created**: 2026-12-22

**Status**: Split on 2026-12-22. Stories 1 and 2 are now [spec 046](../046-quick-control/spec.md), story 3 is
[spec 047](../047-helpers/spec.md), and the organizer's screen is [spec 049](../049-monitor/spec.md). Only **story 4, the TV for the
hall**, stays here, for after the event

**Changed on 2026-12-23** by [decision 0020](../../docs/adr/0020-people-run-the-schedule.md), once [spec 057](../057-schedule-run-by-people/spec.md) is built. The states of FR-001 are now those of 057, and FR-006 (undo) is
replaced by its story 4. Only the TV stays here.

**Input**: Owner request of 2026-12-22: "build a schedule display and allow admin to mark them done , live while upcoming will keep flowing till all matches pass through live and done pipeline … always allow admin full control while put a controller for admin on same page to provide controls to others and they get controller for them selves. This feature will come after ui ux redesign so just record this. live tv feature will show live cricket and volleyball status."

**Related**: [Spec 038](../038-public-site-redesign/spec.md), [spec 039](../039-organizer-workspace-redesign/spec.md), [spec 041](../041-schedule-without-clashes/spec.md)

## What exists today

- A public schedule page, a TV page, and a staff screen for starting, pausing and shifting the schedule.
- Live scoring point by point for games played in sets, and ball by ball for cricket.
- Roles can be limited to an event or a game, but are given on another page.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Watch matches move through the day (Priority: P1)

Everyone sees three parts: Live, Upcoming and Done. When a match ends, the next one moves up.

**Why this priority**: It answers "what is on now, and what comes next" for everyone in the hall.

**Independent Test**: Take ten made-up matches on two courts from upcoming to done, and watch on a second device.

**Acceptance Scenarios**:

1. **Given** a match is set live, **When** others look at the display, **Then** it moves to Live without reloading the page.
2. **Given** a match is done, **When** it moves, **Then** its result is shown and the next match on that court is marked "Next".
3. **Given** the last match is done, **When** the display is opened, **Then** it says that the day is complete.

---

### User Story 2 - Control from the same page (Priority: P1)

An organizer sees the same page with buttons: Start, Done, Pause, Move, Undo.

**Why this priority**: The display is only right if it is easy to keep right.

**Independent Test**: Control a whole day on a phone with one hand.

**Acceptance Scenarios**:

1. **Given** an organizer, **When** they open the display, **Then** the controls are on it, and visitors never see them.
2. **Given** a wrong tap, **When** they press Undo, **Then** the match is back where it was.
3. **Given** a match without a result, **When** Done is pressed, **Then** they are asked for the result or "enter later".

---

### User Story 3 - Give control to others (Priority: P1)

On the same page the organizer gives a person the control of a court or a game, for a time.

**Why this priority**: One person cannot stand at every court.

**Independent Test**: Give control of one court, try another court with it, then take it back.

**Acceptance Scenarios**:

1. **Given** a signed-in helper, **When** they get control of a court, **Then** they see controls for that court only.
2. **Given** a given control, **When** the organizer takes it back or its time ends, **Then** it stops at once on a device with internet, and later changes from other devices are refused with a clear message.
3. **Given** a helper and the organizer change the same match, **When** both arrive, **Then** the organizer's change wins and the helper sees it.

---

### User Story 4 - TV for the hall (Priority: P2)

A screen shows live cricket and volleyball with the current status, then the schedule.

**Why this priority**: It makes the event feel alive, but the event runs without it.

**Independent Test**: Run the TV page for two hours with a live match of each kind, and cut the internet for a minute.

**Acceptance Scenarios**:

1. **Given** a live cricket match, **When** the TV shows it, **Then** score, wickets, overs, batters, bowler and target can be read from the back of the hall.
2. **Given** a live match in sets, **When** the TV shows it, **Then** sets, points and serving side are shown.
3. **Given** several live matches, **When** no choice is made, **Then** they change in turn. An organizer can hold one.
4. **Given** the internet is cut, **When** the TV stays on, **Then** it keeps the last status with its time.

### Edge Cases

- Two matches live on one court; a match stopped by rain; a walkover; a cultural performance instead of a match.
- The controlling device is offline: its changes are kept and sent later, and the display shows the time of its last news.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Each match or performance MUST be Upcoming, Live or Done, and may be Paused or Moved.
- **FR-002**: The display MUST follow changes without reloading.
- **FR-003**: Organizers MUST have full control at all times, on the display itself.
- **FR-004**: Organizers MUST be able to give and take back control for one court, game or match, with an end time, on the same page.
- **FR-005**: Controls MUST rest on the existing roles, and the server MUST refuse everyone else.
- **FR-006**: Every change MUST be able to be undone and MUST be in the history with name and time.
- **FR-007**: Control MUST work without internet, and no change may be lost.
- **FR-008**: The TV page MUST show live status for cricket and for games in sets, need no touch, and recover by itself.
- **FR-009**: Display and TV MUST show no private details.

### Key Entities

- **Controller**: a person, what they may control, until when, given by whom.
- **Status change**: match, from, to, by whom, when.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A change is seen on other devices within 5 seconds with internet.
- **SC-002**: Marking a match live or done takes one tap, and a confirmation only where a result is missing.
- **SC-003**: Giving control takes under 30 seconds.
- **SC-004**: The TV page runs for a whole day without help.

## Assumptions

- Helpers who control sign in with their own account.

## Out of scope

- Video streaming.
