# Feature Specification: Monitor

**Feature Branch**: `feat/spec-049-monitor`

**Created**: 2026-12-22

**Status**: Replaced by [069](../069-schedule-and-monitor/spec.md) on 2026-12-25, not built in this form. Picture: Monitor on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Input**: Owner, 2026-12-22: "we need a dedicated monitor page to monitor events professionally … vollyball can come under normal
monitor. cricket score in monitor will have a slot but that can take us to cricket page."

**Related**: [The idea](../../docs/13-running-an-event-alone.md). Uses the actions of [spec 046](../046-quick-control/spec.md),
[047](../047-helpers/spec.md) and [048](../048-alerts/spec.md). It adds no actions of its own.

## What exists today

- An organizer page with numbers, and a schedule list. No screen shows all places at once.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - All places at one look (Priority: P1)

**Why this priority**: It replaces walking from court to court.

**Independent Test**: Show 8 places in all states to a person for 5 seconds, and ask which need help.

**Acceptance Scenarios**:

1. **Given** the event is live, **When** the organizer opens Monitor on a laptop, **Then** each place has a fixed card with its state in
   words and color, both names, the time, the helper, the live points if there are any, and the next match.
2. **Given** a place is late or takes too long, **When** this begins, **Then** its card turns yellow and stays where it is.
3. **Given** more than 12 places, **When** Monitor opens, **Then** they can be filtered by game, and places that need help are
   counted for all.
4. **Given** a phone, **When** Monitor is opened, **Then** it is the Control list of spec 046.

---

### User Story 2 - Act without leaving (Priority: P1)

**Why this priority**: Seeing a problem and then searching for the button is what the owner wants to get rid of.

**Independent Test**: Run 10 matches from Monitor alone, with the mouse and then with the keyboard.

**Acceptance Scenarios**:

1. **Given** a live match, **When** "Rohan Joshi won" is clicked, **Then** the result is saved with this one click, and the card shows
   the next match.
2. **Given** the last changes at the side, **When** Undo is clicked, **Then** the change is taken back as in spec 046.
3. **Given** a place without a helper, **When** "Add a helper" is clicked, **Then** the sheet of spec 047 opens with the place filled in.
4. **Given** the keyboard, **When** the number of a card, then S, or 1 or 2 for the winner is pressed, **Then** the same happens. A slash
   goes to the search. No key works while someone types.

---

### User Story 3 - The cricket slot (Priority: P1)

**Why this priority**: Cricket runs for hours and has its own pages.

**Independent Test**: Follow a match for one over in the slot, then open the cricket page.

**Acceptance Scenarios**:

1. **Given** a cricket match scored ball by ball, **When** Monitor shows it, **Then** one line has the score, overs, what is needed,
   both batters and the scorer, with "Open cricket". There are no winner buttons, because the balls decide.
2. **Given** a cricket match without a scorer, **When** it is shown, **Then** the slot offers "Add a scorer" and "Enter the result only".
3. **Given** no ball for 5 minutes, **When** the match is not in a break, **Then** the slot turns yellow and names the scorer.
4. **Given** two cricket matches at once, **When** Monitor shows them, **Then** each has its line.

---

### User Story 4 - Coming trouble (Priority: P3)

**Why this priority**: Useful, but it needs a good plan first. It is built after the event.

**Independent Test**: Put one person into two places at the same time and check the warning.

**Acceptance Scenarios**:

1. **Given** a player is planned at two places within 30 minutes, **When** Monitor looks ahead, **Then** it names the player, both
   places and one way out.
2. **Given** a place will end more than an hour after the others, **When** another suitable place is free, **Then** it offers to move
   matches there.
3. **Given** an offer, **When** nobody clicks it, **Then** nothing changes.

### Edge Cases

- The connection is lost: a clear band says since when, and the cards show the time of their last news. Actions still work and wait.
- Two organizers have Monitor open: both see each other's changes within 5 seconds.
- A laptop goes to sleep: after waking, it shows the current state before it accepts clicks.
- The day has not begun, or is over: Monitor shows "Start the event", or the winners that are not posted yet.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Monitor MUST be only for organizers and admins of the event. The server MUST refuse others.
- **FR-002**: Cards MUST keep a fixed order, which the organizer can change. They MUST NOT move by themselves.
- **FR-003**: State MUST be shown by words and color, never by color alone.
- **FR-004**: The page MUST show how many places need help, are live, and how many matches are done and left today.
- **FR-005**: Search MUST find people, matches and places from one field.
- **FR-006**: The last 50 changes MUST be listed with name and time.
- **FR-007**: Drafts of news, photos that wait, requests to help and kept-aside changes MUST be counted in one place, each with a link.
- **FR-008**: Monitor MUST run a whole day without reloading and without growing slower.
- **FR-009**: Games are recognised by how they are scored, never by a name in the code. This includes the cricket slot.
- **FR-010**: Monitor MUST fit a laptop of 1366 px width with 8 places, without scrolling to see all states.

### Key Entities

- **Place card**, **last change**, **thing that waits**: all are views of what specs 046 to 048 store. Nothing new is stored except the
  order of cards.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After looking for 5 seconds, 3 of 3 people name the places that need help.
- **SC-002**: A result takes one click and is seen on another laptop within 5 seconds.
- **SC-003**: Monitor runs for 10 hours with 300 changes and still answers a click within 0.2 seconds.

## Assumptions

- The organizer has a laptop at a table for part of the day, and only the phone for the rest.

## Out of scope

- The TV for the hall ([spec 042](../042-live-schedule-and-controllers/spec.md)).
