# Feature Specification: Game statistics and chances of winning

**Feature Branch**: `feat/spec-043-game-statistics`

**Created**: 2026-12-22

**Status**: Recorded. For cricket, stories 1 and 3 are built with [spec 050](../050-cricket-pages/spec.md). Chances of winning wait
until after the event

**Input**: Owner request of 2026-12-22: "we may need math engine and data collection separation for that. you decide the best architecture. we'll also use it for cricket math , win probabilities and statistics as well."

**Related**: Decision [0009](../../docs/adr/0009-calculations-apart-from-data.md). Shown on the TV of [spec 042](../042-live-schedule-and-controllers/spec.md).

## What exists today

- Cricket is scored ball by ball, with run rates, batting and bowling figures. Games in sets are scored point by point.
- There are no chances of winning. There are very few played matches to learn from.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Follow a cricket match in numbers (Priority: P1)

**Why this priority**: The data is already there, and people love these numbers.

**Independent Test**: Work out one full made-up match by hand and compare every number.

**Acceptance Scenarios**:

1. **Given** a live match, **When** it is opened, **Then** run rate, required rate, partnerships, expected total and the course of both innings are shown.
2. **Given** a ball is corrected, **When** the numbers are shown again, **Then** they all fit the correction.

---

### User Story 2 - See the chance of winning (Priority: P2)

**Why this priority**: It is exciting to watch, but only if it is honest.

**Independent Test**: Try clear situations: 2 runs needed from 30 balls, and 60 runs from 6 balls.

**Acceptance Scenarios**:

1. **Given** the second innings, **When** a ball is bowled, **Then** both chances are updated and make 100% together. With a possible tie, it is shown.
2. **Given** a game in sets, **When** a point is won, **Then** the chances follow the points, the sets and the length of the last set.
3. **Given** the start of a match without earlier data, **When** the chance is shown, **Then** it is even, and is marked as an estimate.
4. **Given** a finished match, **When** it is opened, **Then** the course of the chances shows the turning points.

---

### User Story 3 - Records of the event (Priority: P3)

**Why this priority**: A good memory of the event, needed only at the end.

**Independent Test**: Compare the best lists with the score sheets.

**Acceptance Scenarios**:

1. **Given** played matches, **When** the records are opened, **Then** top scorers, wicket takers, best partnerships and closest matches are shown.
2. **Given** a person in several events, **When** staff or visitors open them, **Then** the results of all events stand together under one number.

### Edge Cases

- Short matches, fewer players, a match stopped by rain, a tie, a walkover, extras, a match entered only as a result.
- Children: records show the name as on the public list, and nothing more.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Each number MUST come from the scored balls and points, and MUST follow every correction.
- **FR-002**: Chances MUST be between 0 and 100% and agree with the rules: a match that is won shows 100%.
- **FR-003**: The rules of a match, such as overs, players, points and sets, MUST be read from its settings.
- **FR-004**: Each chance MUST be marked as an estimate, with a sentence on how it is made.
- **FR-005**: Before a way of calculating is shown to the public, it MUST be tested on many simulated matches, and later on played ones. The result MUST be written down.
- **FR-006**: Chances MUST NOT influence draws, results or seeds.
- **FR-007**: An Admin MUST be able to turn chances off for an event or game.
- **FR-008**: The numbers MUST work on a scoring device without internet.

### Key Entities

- **Match state**: what is known after a ball or point. The only input of the calculation.
- **Estimate**: chances, the reason in words, and the version of the calculation.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All numbers of three matches worked out by hand agree.
- **SC-002**: In simulated matches, sides with a chance of 70% win about 70 of 100 times, at most 5 more or fewer.
- **SC-003**: New numbers appear within 2 seconds after a ball or point.

## Assumptions

- It starts with simple, explained calculations. Better ones follow when there are enough played matches.

## Out of scope

- Betting of any kind, odds and prizes for predictions.
