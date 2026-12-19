# Feature Specification: Stats, rankings and player records

**Feature Branch**: `016-stats-and-rankings`

**Created**: 2026-12-19 (first draft "Year-round rankings"; widened the same day)

**Status**: Draft (waits for the owner's yes)

**Input**: owner, 2026-12-19: "Year-round rankings" for casual games; then: "we can use casual as stats and ranking
page. we can also manage player records on our website so we can expose them to rankings and stats gamewise."

## Why

Results are kept per match and per event, but nobody can see a player's whole record: how many games they played,
won and lost in each game, their medals, their best performances, their place in a ranking. Spec 015 turns "Casual"
into a **Stats & rankings** page; this spec fills it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A player's record (Priority: P1)

Every person who has played (member or guest) has a **player page** (`/stats/players/<id>`): photo, name, and per game
(Carrom, Chess, …): matches played, won, drawn, lost, win %, medals (gold, silver, bronze with the event), current
ranking position, and the last 10 results. Game-specific numbers come from the result style: sets and points won and
lost (sets and points), score for and against (any score), judges' average (judges' marks), and for cricket the batting
and bowling figures from spec 018. A member's profile links to it.

**Why this priority**: the owner's "player records"; everything else builds on it.

**Independent Test**: a player with 3 carrom matches (2 won), 1 event gold and 2 chess draws shows Carrom 3 / 2 / 0 / 1,
67 %, one gold, and Chess 2 / 0 / 2 / 0; numbers match the matches one by one.

**Acceptance Scenarios**:

1. **Given** a guest player later claims their card, **Then** the record stays the same and now shows on their profile.
2. **Given** a visitor, **Then** the player page shows only the name, photo, group context and results (constitution
   II), never contact details.
3. **Given** a member who chose "Hide my stats", **Then** their player page shows to signed-in members only; their
   results in public brackets stay (published results are public).

---

### User Story 2 - Rankings per game (Priority: P1)

**Stats & rankings** (`/stats`) shows, per game, who leads this season: position, photo, name, played, points,
movement since last week. An Admin sets, per game in the activity library, how points count: points per result (for
example win 3, draw 1, loss 0), whether **event matches** count and with what weight (for example ×2), a **minimum
number of games** to appear, and when the season **starts again** (every year on a set date, or never).

**Independent Test**: with win 3 / draw 1 and event matches ×2, a player with 2 friendly wins and 1 event win has 12
points and is above a player with 3 friendly wins (9 points).

---

### User Story 3 - Friendly games, confirmed (Priority: P1)

A signed-in member taps **Log a friendly game** (opponent, game, score). The opponent sees "Confirm this result?" on
their next visit; until confirmed, or entered by a Scorer, it doesn't count. A declined result goes to Organizers.

**Independent Test**: a logged game counts only after the opponent confirms; a declined one never counts and shows to
Organizers.

---

### User Story 4 - Game stats and records (Priority: P2)

Each game's stats page (`/stats/<game>`) shows leaders and records: most wins, best win %, most titles, longest
winning run, and the game's own numbers (for carrom: most boards won; for cricket from spec 018: most runs, most
wickets, highest score, best bowling). Filter by season, by event and by group (age or gender).

**Independent Test**: after one event with 10 carrom matches, the carrom page lists the leaders for that event and for
the season; filtering by "Women" lists only players in women's groups.

---

### User Story 5 - Rankings help event draws (Priority: P2)

In a draw (spec 012), **Fill by ranking** places entries by their ranking in that game: the top players are kept apart
as seeds are.

**Independent Test**: 8 entries ranked 1–8: Fill by ranking puts 1 and 2 in opposite halves, 1–4 in different
quarters.

---

### User Story 6 - Correcting records (Priority: P3)

An Organizer can correct a result after the event (wrong winner typed), with a reason; the player records and rankings
update, and the history keeps the change.

### Edge Cases

- A guest entered twice under slightly different names: a Member manager merges the two cards (spec 010); the records
  join.
- A match marked walkover: counts as a win and a loss but not in game numbers (no sets, no runs).
- Team games: each team member gets the team's win or loss in their record for that game; team pages come from spec
  017.

## Requirements *(mandatory)*

- **FR-001**: Player records MUST be computed from matches, performances and published results (no double entry), per
  person and game, and refreshed when a counted result changes.
- **FR-002**: Game-specific numbers MUST come from each result style's data (sets and points, score for and against,
  judges' marks; cricket from spec 018).
- **FR-003**: Ranking rules MUST be data per activity (points per result, event weight, minimum games, season reset).
- **FR-004**: Friendly results MUST count only when confirmed by the opponent or entered by a Scorer.
- **FR-005**: `/stats` MUST show rankings per game; `/stats/<game>` leaders and records with filters; `/stats/players/<id>`
  the player page; `/casual` and `/rankings` (spec 015) redirect to `/stats`.
- **FR-006**: The draw (spec 012) MUST offer "Fill by ranking".
- **FR-007**: Members MAY choose "Hide my stats" (player page for signed-in members only); published brackets and
  results stay public.
- **FR-008**: Corrections MUST need a reason and be written to the history.

### Key Entities

- **RankingRule** (new, per ActivityType): points per result, event weight, minimum games, season start.
- **PlayerGameStats** (new, computed and stored for speed): person, activity type, season, played, won, drawn, lost,
  points, game numbers (JSON), medals, rank, previous rank.
- **FriendlyResult confirmation** (new fields on casual matches): logged by, confirmed by, state.

## Success Criteria *(mandatory)*

- **SC-001**: Player records match a hand count over a test event (every number, every game kind).
- **SC-002**: Rankings are correct for every rule combination in tests.
- **SC-003**: A member logs a friendly game and the opponent confirms it, each in under 30 seconds on a phone.
- **SC-004**: `/stats` and a player page load in under 2 seconds on a slow 3G profile.

## Assumptions

- Spec 015 (the Stats & rankings page and its place in the menu) and spec 011 (activity library) come first; cricket
  numbers need spec 018; Fill by ranking needs spec 012.
- No Elo or rating maths: simple points members can understand.
