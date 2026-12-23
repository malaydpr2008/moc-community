# Feature Specification: A schedule in which nobody is called to two places

**Feature Branch**: `feat/spec-041-schedule-without-clashes`

**Created**: 2026-12-22

**Status**: Story 2 and most of story 1 are built (2026-12-23), see [tasks](tasks.md)

**Changed on 2026-12-23** by [decision 0020](../../docs/adr/0020-people-run-the-schedule.md), once [spec 057](../057-schedule-run-by-people/spec.md) is built. The plan stays as a help before the event. It is an order with
"about" times, never a fixed timetable. FR-007 (ends corrected during the day) is dropped.

**Input**: Owner request of 2026-12-22: "we need to provide everyone a unique id to prevent timing conflicts. we need to do all kinds of advance mathematical calculation on our spread sheets and analysis for scheduling."

**Related**: Decision [0009](../../docs/adr/0009-calculations-apart-from-data.md). Needs [spec 037](../037-person-number-and-same-person/spec.md). Shown live by [spec 042](../042-live-schedule-and-controllers/spec.md).

## What exists today

- Staff place games and matches on courts and move them. Times shift when something runs late.
- Nothing checks whether one person is needed in two places. In the staff sheets, five people play both carrom and table tennis, and four play both badminton and table tennis.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Be warned of clashes (Priority: P1)

Staff see who is needed at two places at once or has too little rest, before the schedule is published.

**Why this priority**: This is the harm to avoid. It also helps with a schedule made by hand.

**Independent Test**: Place two matches of one person at the same time, then 5 minutes apart.

**Acceptance Scenarios**:

1. **Given** a clash, **When** staff look at the schedule, **Then** they see the person, both matches and the times.
2. **Given** a match whose players are not known yet, **When** someone who may reach it plays elsewhere, **Then** it is shown as "possible", apart from sure clashes.
3. **Given** a match is moved on the event day, **When** this makes a clash, **Then** staff are warned before saving, and may still save.

---

### User Story 2 - Get a proposal (Priority: P2)

Staff enter courts, hours, breaks and the length of a match. The site proposes a schedule.

**Why this priority**: It saves hours, but staff can also plan by hand with the warnings of story 1.

**Independent Test**: Plan a made-up event with 5 games, 250 people and 20 people in several games.

**Acceptance Scenarios**:

1. **Given** enough time, **When** a proposal is made, **Then** it has no sure clash and everyone has the rest that was set.
2. **Given** too little time, **When** a proposal is made, **Then** it says what does not fit, by how much, and what would help: another court, shorter matches or an earlier start.
3. **Given** parts that staff have fixed, **When** a new proposal is made, **Then** these stay.
4. **Given** a proposal, **When** staff do not accept it, **Then** nothing changes.

---

### User Story 3 - Know my own times (Priority: P2)

**Why this priority**: Players ask "when is my match" more than anything else.

**Independent Test**: Open the times of a person in three games.

**Acceptance Scenarios**:

1. **Given** a published schedule, **When** a person is opened on the list, **Then** all their matches are there in order, with place and expected time.

### Edge Cases

- A pair or team: every member counts. Helpers and judges who also play count too.
- Matches take longer than planned; a court is lost; rain; a player withdraws.
- Two cards of one person that were not joined: the clash cannot be seen. The page says how many possible repeats are open.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The schedule MUST be checked for people needed at two places at once and for too little rest.
- **FR-002**: Sure and possible clashes MUST be shown apart, and warnings MUST never block staff.
- **FR-003**: Staff MUST be able to set courts, hours, breaks, match length and rest for each game.
- **FR-004**: A proposal MUST respect parts that are fixed, and MUST be saved only when staff accept it.
- **FR-005**: The same facts MUST give the same proposal.
- **FR-006**: When it does not fit, the reason MUST be given in numbers.
- **FR-007**: An expected end MUST be shown for each day and court, corrected during the day by the real length of matches.
- **FR-008**: Warnings MUST work without internet on the device that controls the schedule, as far as its data reaches.
- **FR-009**: The public schedule MUST show names and numbers only.

### Key Entities

- **Need**: a match with its people, possible people, length and kind of place.
- **Clash**: person, two needs, sure or possible, minutes missing.
- **Proposal**: times and places for all needs, and what did not fit.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A published schedule has no sure clash that staff were not shown.
- **SC-002**: A proposal for 300 matches is ready within 30 seconds.
- **SC-003**: Staff make a schedule for two days in under 30 minutes.

## Assumptions

- Match lengths are estimates of the organizers at first, and later come from played matches.

## Out of scope

- Deciding who plays whom. Draws stay as they are.
