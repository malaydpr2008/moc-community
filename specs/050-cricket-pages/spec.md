# Feature Specification: Cricket pages with every number

**Feature Branch**: `feat/spec-050-cricket-pages`

**Created**: 2026-12-22

**Status**: Draft, waits for the owner's yes. Pictures: row "Cricket" on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Input**: Owner, 2026-12-22: "we need a dedicated cricket page for sure with all stats and feature tracks. we'll assign helpers
there too."

**Related**: [The idea](../../docs/13-running-an-event-alone.md). Uses the balls of
[spec 031](../031-cricket-ball-by-ball/spec.md) and helpers of [spec 047](../047-helpers/spec.md). Builds stories 1 and 3 of
[spec 043](../043-game-statistics-and-chances/spec.md) for cricket.

## What exists today

- A good screen for the scorer: one tap for each ball, undo, wides, wickets, super over, without internet, and one phone at a time
  with takeover.
- A public match page that updates every 12 seconds with score, batters, bowler and this over, and a full scorecard.
- Figures for each player and best lists, on a separate statistics page. A table with run rate for group matches.
- No graphs, no pairs, no page that brings all of this together.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Follow a match (Priority: P1)

**Why this priority**: Most people who open the site during cricket want exactly this.

**Independent Test**: Score a made-up match and compare every number with a scoresheet filled in by hand.

**Acceptance Scenarios**:

1. **Given** a live match, **When** it is opened, **Then** the top says both scores, the overs, and in one sentence what is needed.
   Below are Live, Card, Graphs and Balls.
2. **Given** Live, **When** a ball is scored, **Then** batters, bowler, this over, runs per over now and needed, this pair and the last
   wicket follow within 15 seconds, without moving the page.
3. **Given** the first innings, **When** nothing is needed yet, **Then** the page shows the expected total instead, marked as an
   estimate "at this speed".
4. **Given** Balls, **When** it is opened, **Then** each over stands with its balls, runs, bowler and wickets, the newest first.
5. **Given** a corrected ball, **When** the page updates, **Then** all numbers and graphs fit the correction.

---

### User Story 2 - The story in graphs (Priority: P2)

**Why this priority**: It makes the page special, but the score comes first.

**Independent Test**: Compare both graphs of a match with the numbers of the list below them.

**Acceptance Scenarios**:

1. **Given** Graphs, **When** it is opened, **Then** it shows the runs after each over for both teams with the target, the runs in each
   over, the wickets, and the runs of each pair.
2. **Given** a graph, **When** an over is tapped, **Then** its numbers appear in words. "Show the numbers as a list" gives them all.
3. **Given** a match with only one innings so far, **When** Graphs is opened, **Then** only one team is drawn.

---

### User Story 3 - The cricket page (Priority: P1)

**Why this priority**: It is the one place to which every cricket link leads.

**Independent Test**: Open it before, during and after the matches of a made-up tournament.

**Acceptance Scenarios**:

1. **Given** the event, **When** cricket is opened, **Then** the page shows the live match first, then next matches, results, the table if
   there are groups, and the best players.
2. **Given** the best players, **When** the list is shown, **Then** it has most runs, most wickets, fastest runs, best bowling, most sixes
   and most catches, each with name and team. A list needs at least one match, and "fastest" at least 15 balls.
3. **Given** a player, **When** the name is tapped, **Then** all their cricket numbers of this event are shown.
4. **Given** no match has been played, **When** the page opens, **Then** empty lists are left out.

---

### User Story 4 - Get the match ready (Priority: P1)

**Why this priority**: A match that starts without a scorer cannot be scored later.

**Independent Test**: Get a match ready on a phone, with a scorer who has just scanned the code.

**Acceptance Scenarios**:

1. **Given** the next match, **When** the organizer opens "Get the match ready", **Then** they see scorer, second scorer, both playing
   teams and the toss, each done or open, with one button each.
2. **Given** something is open, **When** "Start the match" is tapped, **Then** it starts, except that ball by ball needs a scorer,
   two players at the bat and a bowler.
3. **Given** the scorer's phone stops, **When** the second scorer takes over, **Then** they go on with the next ball after the last one
   that reached the site, and see which one that was.
4. **Given** the first phone comes back with balls that were not sent, **When** they arrive, **Then** the site shows both versions of
   these balls to the organizer. It never mixes them by itself.
5. **Given** nobody can score, **When** the match ends, **Then** both totals, or only the winner, are entered, and the page shows this
   without empty numbers.

---

### User Story 5 - Laptop and TV (Priority: P2)

**Why this priority**: Good at the ground and in the hall, but phones come first.

**Independent Test**: Read the score from 6 meters on a TV.

**Acceptance Scenarios**:

1. **Given** a wide screen, **When** a match is opened, **Then** score, batting, bowling, graphs and last balls are seen together.
2. **Given** an organizer, **When** they are on this page, **Then** "Correct a ball" and "Change scorer" are there in black.

---

### User Story 6 - Hear about it (Priority: P3)

**Why this priority**: Nice for families, but it needs the faster alerts first.

**Independent Test**: Turn it on for one match, and play one wicket and the end of the innings.

**Acceptance Scenarios**:

1. **Given** "Tell me when a wicket falls", **When** it is on, **Then** that phone hears about wickets, the end of an innings and the
   result of this match only.

### Edge Cases

- A match cut short by rain, or with fewer overs than planned: the organizer changes the overs. The runs needed are entered by the
  organizer. The site does not calculate a rain rule.
- A team with fewer than 11 players; a player who is added during the match; a batter who retires and comes back.
- A tie and a super over: shown as a part of its own, not in the player numbers.
- A match without balls between matches with balls: it counts in the table, and not in player lists that need balls.
- Two players with the same name: the village stands beside them.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: All numbers MUST come from the balls and the match settings. None is typed twice, and none is stored twice.
- **FR-002**: The scorer's phone and the server MUST work out the same numbers, proven with the same scripted matches.
- **FR-003**: No new tap for each ball MAY be added to the scorer's screen.
- **FR-004**: An estimate MUST be marked as one, with a sentence on how it is made. A chance of winning MUST NOT be shown before the
  tests of spec 043 are done.
- **FR-005**: The live page MUST ask for news at most every 10 seconds, with small replies, and stop while it is not visible. 500 people
  watching one match MUST NOT slow the scorer.
- **FR-006**: Graphs MUST be readable on a 360 px phone and for color-blind people, with words or a list for the same numbers.
- **FR-007**: Pages MUST use plain words, such as "runs per over", with "Bowled", "Caught" and "Run out" in both languages.
- **FR-008**: The code MUST recognise the game by the way it is scored, not by its name. Another game scored the same way gets the same
  pages.
- **FR-009**: The pages MUST show names, teams and villages, and no private details.
- **FR-010**: A match MUST always be possible to finish with only a winner, whatever was scored before.
- **FR-011**: The score MUST be possible to share as words with a link.

### Key Entities

- **Ball**, **innings**, **match settings**: exist (spec 031).
- **Match numbers**: pairs, runs after each over, runs in each over, balls without a run, runs in fours and sixes. Worked out, not
  stored.
- **Player numbers of the event**: exist (spec 018), used here.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For 3 scripted matches every number on the pages equals the count by hand.
- **SC-002**: A viewer sees a new ball within 15 seconds.
- **SC-003**: The match page shows the score within 2 seconds on a slow phone connection.
- **SC-004**: A second scorer continues within 30 seconds after the first phone was switched off.
- **SC-005**: 5 of 5 viewers can say who is winning after 5 seconds.

## Assumptions

- The rehearsal of spec 031 (two phones, internet off for 3 overs) is done before the event. It checks story 4 as well.

## Out of scope

- Where shots went, speed of the ball, video, and written comments for each ball.
- Chance of winning (spec 043) and rain rules.
