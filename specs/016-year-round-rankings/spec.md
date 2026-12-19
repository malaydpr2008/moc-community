# Feature Specification: Year-round rankings

**Feature Branch**: `016-year-round-rankings`

**Created**: 2026-12-19

**Status**: Draft (after spec 015; waits for the owner's yes)

**Input**: owner, 2026-12-19, on what "Casual games" should become: "Year-round rankings" — friendly games between
events count toward a ranking per game; the top of the ranking is shown on the site and can be used to seed event
draws.

## Why

Spec 015 turns "Casual" into a Rankings page that shows a simple friendly leaderboard per game and year. This spec
gives the ranking its rules, so it means something all year and helps events.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ranking rules per game (Priority: P1)

An Admin chooses, per activity in the library, how the ranking counts: **points per result** (for example win 3, draw
1, loss 0), whether **event matches** count too (and with what weight, for example ×2), a **minimum number of games**
to appear, and when the ranking **starts again** (every year on 1 January, or never).

**Independent Test**: with win 3 / draw 1 and event matches ×2, a player with 2 friendly wins and 1 event win has 12
points and is above a player with 3 friendly wins (9 points).

### User Story 2 - Friendly games confirmed by both players (Priority: P1)

A member logs a friendly game (opponent, score). The opponent gets "Confirm this result?" on their next visit; until
confirmed (or confirmed by a Scorer present), it doesn't count. Disputed results go to Organizers.

**Independent Test**: a logged game counts only after the opponent confirms; a declined one never counts and shows to
Organizers.

### User Story 3 - Rankings seed event draws (Priority: P2)

In the draw (spec 012), "Fill by ranking" places entries by their current ranking in that game: the top players are
kept apart, as seeds are.

**Independent Test**: 8 entries with rankings 1–8: "Fill by ranking" puts 1 and 2 in opposite halves.

### User Story 4 - A member's ranking (Priority: P2)

A member's profile shows their position and points per game this year, and their past years.

## Requirements *(mandatory)*

- **FR-001**: Ranking rules MUST be data per activity (points per result, event weight, minimum games, reset rule).
- **FR-002**: Friendly results MUST count only when confirmed by the opponent or entered by a Scorer.
- **FR-003**: Rankings MUST be computed per activity and season, cached, and recomputed when a counted result changes.
- **FR-004**: The draw MUST offer "Fill by ranking" (spec 012).
- **FR-005**: Guests (not signed in) MAY appear in rankings when a Scorer entered their games.

## Success Criteria *(mandatory)*

- **SC-001**: Rankings are correct for every rule combination in tests (points, weights, minimum, reset).
- **SC-002**: A member logs a friendly game and the opponent confirms it, each in under 30 seconds on a phone.

## Assumptions

- Spec 015 (Rankings page) and spec 012 (draws) are done first.
- No Elo or rating maths in this version: points are simple and easy to explain to members.
