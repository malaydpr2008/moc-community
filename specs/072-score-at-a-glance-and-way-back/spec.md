# 072: The score at a glance, and the way back

**Status**: Built 2026-12-25.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 30 to 33.

**Input**: owner, 2026-12-25: "we need to know in brief at least, whats going on. should not open each game to see whats going on" and "i have
to go through many clicks again to reach last page from where i came."

A live match without points showed nothing at all, so nobody could tell a missing score from a broken page. The button "Score now" stood at the
far edge of a wide screen. The match page always led back to the page of its game, and the schedule lost its place in the list.

## Requirements

- **FR-001** Schedule, "On now" and the match page show the score of a live match in brief. Without points they say "No points entered yet".
- **FR-002** Whoever scores a live match gets "Enter points" on its card in the schedule and in "On now".
- **FR-003** The bar "Your match is live" is as wide as the page below it.
- **FR-004** The page of a finished match says who won, for every kind of score.
- **FR-005** Back on the page of a match, a game, a person or one piece of news leads to the page somebody came from, with the same filters and
  the same place in the list.
- **FR-006** Whoever opened a match from a link comes to the schedule with Back.

## Edge cases

- A sheet was opened and closed on the match page: Back still takes one tap.
- The list is still loading: the page waits up to four seconds for its old length, and stops as soon as the person scrolls.
