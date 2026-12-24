# 067: Make somebody a scorer in "Give a role"

**Status**: Built 2026-12-25.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 6 to 9.
Adds one more way to the rules of [ADR 0021](../../docs/adr/0021-scoring-is-a-right-for-one-match.md) and changes none of them.

**Input**: owner, 2026-12-25: "I think you should also allow admins to add scorer from this window of roles . this seems useful too sometimes."

Until now an admin started from a match and chose among the people who had offered to score. Sometimes the admin has the person in front of them
and wants to start from there.

## Requirements

- **FR-001** "Give a role" shows "Scorer" for each person, to event admins and site admins, under the jobs for volunteers.
- **FR-002** It is no switch that stays on. The admin chooses one match, race or stage programme that has no scorer, and the right ends with it.
- **FR-003** The person need not have offered to score, but must have signed in once. They are in the team of volunteers from then on.
- **FR-004** Whoever scores a match now gets no second one. The window shows which match it is, and "Take it back".
- **FR-005** Matches are found by game, group, player, team or place. What the person asked for comes first, then what is live, then by time.
- **FR-006** If the person plays at that time, the page says so and asks once more.
- **FR-007** Giving and taking back use the addresses and the service of spec 055, so alerts, history and refusals are the same everywhere.

## Edge cases

- Two admins choose the same person, or the same match, at the same moment: one of them is told what happened.
- The person was told no before: the admin's choice counts for scoring only, not for the other tasks they offered then.
- A refused match leaves the person as they were, not in the team.
