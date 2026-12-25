# 074: A score that anybody can read

**Status**: Built 2026-12-25.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 41 to 43.

**Input**: owner, 2026-12-25, with pictures of the schedule and of the page of a match: "its working but the scoring output in schedule page is
not understable easily. same for next screen when we click it."

The schedule wrote "2–0 (25-0, 25-0)" below both names, and the match page wrote "Set 1, 25–0". Nothing said whose numbers these are.

## Requirements

- **FR-001** In the schedule, in "On now" and on the page of the event every number of a live match stands beside the side it belongs to.
- **FR-002** For sets there are two columns, "Sets won" and the set being played, and one sentence: who leads, and which set is on.
- **FR-003** For innings each side has runs, wickets and overs, or "not batted yet". For plain points each side has its points.
- **FR-004** The page of a match has one row for each set and one column for each side, and the sets won below.
- **FR-005** The page of a live match renews typed scores by itself, as it does for scores counted point by point.
- **FR-006** A finished match in sets says who won by how many sets, with the points of the winner first.

## Edge cases

- Long names in Hindi break into lines and never push the numbers off a 360 px screen.
- Without an answer the match page keeps the last score and says how old it is.
- Games without points, such as win, draw or loss, keep their words.
