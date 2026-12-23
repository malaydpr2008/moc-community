# Feature Specification: Plan before the event, forecast on the day, one line for each game

**Feature Branch**: `feat/spec-052-one-line-for-each-game`

**Created**: 2026-12-22

**Status**: Story 1 and the plan of story 5 (scenarios 1 and 2) are built with [spec 041](../041-schedule-without-clashes/plan.md).
Most of the rest is dropped, see below. Pictures: "Does it fit?", "One line" and "Plan and now" on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Changed on 2026-12-23** by [decision 0020](../../docs/adr/0020-people-run-the-schedule.md), once [spec 057](../057-schedule-run-by-people/spec.md) is built. Dropped: story 2 (the free court takes the next match), story 3
(players are called by their place in the line), the warning of story 4, and story 6 (the forecast). Kept: story 1, story 5, and fixed times for finals as a note in the plan.

**Input**: Owner, 2026-12-22: "the toughest part is schedulling properly because i might be missing and never know whats going on
where … i am completely cluless for that situation".

Owner, 2026-12-22 (second message): "I think we have to make possible schedule before 2 jan and then predict on the match day."

**Related**: [The idea](../../docs/13-running-an-event-alone.md). Uses [spec 046](../046-quick-control/spec.md). Takes a small part of
[spec 041](../041-schedule-without-clashes/spec.md) before the event; its automatic proposal stays for later.

## What exists today

- A schedule in order, with expected times that move when something runs late.
- The first plan makes one line for each game, but only one place works on it. A second court needs a line filled by hand.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Does the day fit? (Priority: P1)

The organizer sets places, minutes for a match and hours of the day. The site says when each game ends.

**Why this priority**: A day that does not fit on paper cannot be saved by any button later.

**Independent Test**: Compare the end of three games with a calculation by hand.

**Acceptance Scenarios**:

1. **Given** draws or entries, **When** the page opens, **Then** each game shows its number of matches, places, minutes and end.
2. **Given** a game that ends too late, **When** it is shown, **Then** it says so, and that another place or the second day would help.
3. **Given** a change of places or minutes, **When** it is tapped, **Then** the end changes at once.
4. **Given** groups without a draw, **When** matches are counted, **Then** the number is marked as an estimate.

---

### User Story 2 - The free court takes the next match (Priority: P1)

**Why this priority**: Nobody has to plan courts or move matches when one court is slow.

**Independent Test**: Run 12 matches on two courts, with one court blocked for 20 minutes.

**Acceptance Scenarios**:

1. **Given** a game with several places, **When** one is free, **Then** it offers the next match of the line that can be played.
2. **Given** a player of the next match is still playing or has had less than the set rest, **When** a place gets free, **Then** the match after
   it is offered, and the first keeps its position.
3. **Given** two helpers tap at the same moment, **When** both would take the same match, **Then** one gets it and the other gets the next.
4. **Given** a place that is closed, **When** this is tapped, **Then** the others go on with the line, and expected times change.
5. **Given** the organizer wants a match on one place or first, **When** they set it, **Then** the line respects it.

---

### User Story 3 - Players know their turn (Priority: P1)

**Why this priority**: With an order in place of fixed times, players must know when to be there.

**Independent Test**: Follow one player from sixth in line to the match.

**Acceptance Scenarios**:

1. **Given** a match in the line, **When** it is shown, **Then** it has its position and "about 11:20", never an exact promise.
2. **Given** a match becomes third in line, **When** alerts are on, **Then** both sides get "Get ready". When it is first, "Come now" with the
   place as soon as one is free.
3. **Given** the line runs faster than expected, **When** a match would start more than 20 minutes earlier than was shown in the morning, **Then**
   both sides are told, and nobody loses the match for being late before the time shown in the morning.

---

### User Story 4 - Only a few fixed times (Priority: P1)

**Why this priority**: Finals and stage programs need an audience at a known time.

**Independent Test**: Fix a final, let the game run late, and see the warning.

**Acceptance Scenarios**:

1. **Given** a final, an opening or a stage program, **When** it gets a fixed time, **Then** the line never moves it.
2. **Given** the line will not end 30 minutes before a fixed match, **When** this is foreseen, **Then** the leader and the organizer see it, with the
   number of minutes missing.

---

### User Story 5 - A plan that people can see before the event (Priority: P1)

**Why this priority**: People travel and bring families. They need a possible time days before.

**Independent Test**: Make the plan of both days from made-up draws, show it to everyone, and then add a late entry.

**Acceptance Scenarios**:

1. **Given** draws, places and minutes, **When** the organizer taps "Make the plan", **Then** each match gets its position and a possible
   time on one of the days. Nobody but staff sees it yet.
2. **Given** a plan, **When** one person is needed in two games at nearly the same time, **Then** it is shown, with the choice to put one
   match later.
3. **Given** a plan, **When** the organizer taps "Show to everyone", **Then** the schedule page says "possible times", and each person finds
   their own matches.
4. **Given** a late entry, **When** it gets a match, **Then** it goes to a free position. Matches of others move only if the organizer agrees.

---

### User Story 6 - The forecast on the day (Priority: P1)

**Why this priority**: The plan will be wrong by noon. The question is then "when really".

**Independent Test**: Run a practice day in which matches take a quarter longer than planned, and compare forecasts with real starts.

**Acceptance Scenarios**:

1. **Given** the day runs, **When** a match starts or ends, **Then** all later times are calculated again, within 5 seconds for staff.
2. **Given** at least five finished matches of a game, **When** times are calculated, **Then** the real length counts, not the planned one.
3. **Given** the plan and the forecast, **When** the organizer looks at a game, **Then** both are there side by side. The plan is never
   overwritten.
4. **Given** the forecast says that a final or the end of the day is in danger, **When** this is first seen, **Then** the leader and the
   organizer are told, with what would help: another court, shorter matches, or a part on the next day.
5. **Given** nobody reported a place for a while, **When** its times are shown, **Then** they say "not sure", because nobody knows whether the
   match has ended.

### Edge Cases

- No internet at one place: it works through the matches it already knows. If two places took the same match, the first by time keeps it, and
  the other is told.
- One game on one place: works as today.
- One person in two games: the match waits as in story 2. Both lines show why.
- Lunch: no match starts that would usually end more than 10 minutes after its beginning.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A line MUST belong to a game or to chosen groups of it, and have one or more places.
- **FR-002**: The site MUST offer the next match. A person MUST start it.
- **FR-003**: A match MUST be offered only if both sides are known and all their people are free and rested.
- **FR-004**: Rest and minutes for a match MUST be settings of the game, with sensible values filled in.
- **FR-005**: Expected times MUST count breaks, closed places and the real length of finished matches.
- **FR-006**: The end of a day MUST be shown with a reserve, one hour at first.
- **FR-007**: A match MUST be on one place at a time, also when phones were without internet.
- **FR-008**: The printed day plan MUST show the order and "about" times, so that the line also works on paper.
- **FR-009**: The plan as it was shown to people MUST be kept. The forecast MUST be calculated from what happened and never stored as a fact.
- **FR-010**: Before the event the site MUST say "possible time", on the day "about". It MUST NOT promise a time.
- **FR-011**: A forecast MUST NOT move, start or end anything by itself.

### Key Entities

- **Line**: game or groups, places, order, rest, minutes.
- **Fixed match**: a match or program with a time that does not move.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The organizer has the first plan of both days in 10 minutes, once the draws exist.
- **SC-002**: In the practice day, no place stands empty for more than 5 minutes while a match in its line could be played.
- **SC-003**: No match is played twice or lost when two of eight phones are without internet for 15 minutes.
- **SC-004**: The plan of both days is shown to everyone by 31 December.
- **SC-005**: On the practice day, 8 of 10 matches start within 15 minutes of the forecast made one hour before.

## Why a line and not fixed times

A small simulation (4,000 made-up days, 2 courts, 40 matches, 25 minutes planned, lengths that vary, 8% missing players, a court that sometimes stops
for 20 minutes) compared three ways. Real days will differ, but the order of the three is clear.

| Way | Ends, against the plan | On a bad day (1 in 10) | Courts empty, both together |
|---|---|---|---|
| Fixed printed times | 27 min late | 67 min late | 129 min |
| Own line for each court | on time | 52 min late | 63 min |
| One line for both courts | 20 min early | 22 min late | 25 min |

## Assumptions

- Entries and draws are on the site by 29 December. Without them there is only the estimate of story 1.

## Out of scope

- A proposal for the whole event that finds the best order by itself (spec 041).
