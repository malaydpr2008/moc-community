# Feature Specification: Cricket scorecards and cricket stats

**Feature Branch**: `018-cricket-scorecards`

**Created**: 2026-12-19

**Status**: Approved (owner, 2026-12-20: "go ahead with spec 018")

**Input**: owner, 2026-12-19: "we also have cricket in tournament do we have proper record and team manager for it?"

## Why

Cricket matches today record only each innings' total (runs, wickets, overs), the toss, a result line, the player of
the match and a free-text "top performers" note. There is no batting or bowling card per player, so no cricket stats
(runs, wickets, averages) and no proper record of a tournament.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Full scorecard after each innings (Priority: P1)

The match's Scorer enters, for each innings, on a phone or a computer, at the ground or later:
- **Batting**: for each batter in order: runs, balls, 4s, 6s, and how out (bowled, caught — by whom, LBW, run out —
  by whom, stumped, hit wicket, retired, not out), with the bowler where it applies.
- **Bowling**: for each bowler: overs (with balls, for example 3.4), maidens, runs, wickets, wides, no-balls.
- **Extras**: byes, leg-byes, wides, no-balls, penalties.
- **Fall of wickets** (optional): score and over at each wicket.

The site adds up the totals, checks them (batting runs + extras = innings total; bowlers' wickets ≤ wickets that
count for bowlers; overs within the match's limit) and shows any mismatch in plain words before saving. Players come
from the playing XI (spec 017).

**Why this priority**: the record itself; everything else is computed from it.

**Independent Test**: enter a 10-over innings with 11 batters, 5 bowlers and extras: totals match; a mismatch of 3 runs
is shown as "Batting runs and extras add to 109, the total says 112".

**Acceptance Scenarios**:

1. **Given** no internet at the ground, **When** the Scorer enters the scorecard, **Then** it is saved on the phone and
   synced later (constitution I).
2. **Given** the old totals-only entry, **Then** it stays possible as "Quick result" for friendly or very small
   matches; such matches count for results but not for player cricket stats.
3. **Given** a rain-shortened match, **Then** the Scorer can set the reduced overs and a target, and the result line
   follows.

---

### User Story 2 - Result, points table and net run rate (Priority: P1)

The result is worked out from the scorecard ("Bhatt XI won by 14 runs", "… by 4 wickets", tie, no result). In league
and group stages, the points table shows played, won, lost, tied, no result, points and **net run rate**, sorted by
the group's tie rules.

**Independent Test**: a group of 4 teams, 6 matches: the table's points and net run rates match a hand calculation;
two teams level on points are ordered by net run rate.

---

### User Story 3 - The public scorecard (Priority: P1)

Visitors see the match page: both innings' batting and bowling cards, extras, fall of wickets, the result, player of
the match, and Share. On a phone the cards stack; on a computer they sit side by side.

**Independent Test**: open a finished match on a phone: both innings readable without sideways scrolling; share link
preview shows the teams and the result.

---

### User Story 4 - Cricket stats (Priority: P2)

From the scorecards, the site keeps each player's cricket figures (spec 016 player page): matches, innings, runs,
highest score, average, strike rate, 50s and 100s, 4s and 6s; overs, wickets, best bowling, economy, average;
catches, stumpings, run-outs. The cricket stats page lists tournament and season leaders: most runs, most wickets,
highest score, best bowling, most catches, best strike rate (with a minimum of balls).

**Independent Test**: after 3 matches, a player's figures equal a hand count; the tournament's top run-scorer and top
wicket-taker are right.

---

### User Story 5 - Awards (Priority: P2)

At the end of a tournament the Organizer publishes awards: Player of the tournament, best batter, best bowler, best
fielder — suggested from the stats, chosen by the Organizer — shown on the event's Winners page.

### Edge Cases

- A batter who did not bat: shown as "did not bat", not counted as an innings.
- Retired hurt: not out for averages.
- A team with fewer than the full number of players: allowed; all out at players − 1 wickets.
- Super over: entered as an extra pair of short innings that decides a tie; not counted in player averages (a group
  setting can change that).
- Ball-by-ball live scoring stays out of scope (vision: out of scope for v1).

## Requirements *(mandatory)*

- **FR-001**: The cricket result style MUST accept a full scorecard per innings (batting, bowling, extras, optional fall
  of wickets) in addition to today's quick totals, validated as in US1.
- **FR-002**: Batters, bowlers and fielders MUST be players from the match lineup (spec 017).
- **FR-003**: Results MUST be derived from the scorecard (runs or wickets margin, tie, no result, reduced overs and
  target).
- **FR-004**: League and group tables MUST include net run rate and use the group's tie rules.
- **FR-005**: Player and team cricket figures MUST be computed from scorecards and feed spec 016's player pages and game
  stats.
- **FR-006**: Scorecard entry MUST work offline and sync with the existing field-level rules; one Scorer per match edits
  at a time (lock with take-over).
- **FR-007**: Tournament awards MUST be suggested from the stats and published by the Organizer.

### Key Entities

- **Match.score_payload** (exists): the cricket shape gains `batting`, `bowling`, `extras`, `fall_of_wickets` per
  innings, `reduced_overs`, `target`.
- **CricketPlayerStats** (new, computed): person, season, event, figures (batting, bowling, fielding).
- **EventAward** (new): event, award name, person or team, published.

## Success Criteria *(mandatory)*

- **SC-001**: A Scorer enters a full 10-over innings scorecard on a phone in under 10 minutes.
- **SC-002**: Points tables, net run rates and player figures equal hand calculations in tests over a full sample
  tournament.
- **SC-003**: Offline entry and later sync keep every number (sync tests).

## Assumptions

- Spec 017 (teams, squads, playing XI) comes first; spec 016 shows the figures.
- Scorecards are entered after each innings (or after the match), not ball by ball.
