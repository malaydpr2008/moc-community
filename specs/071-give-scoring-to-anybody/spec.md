# 071: Give a match to anybody, and event admins who can do it from the start

**Status**: Built 2026-12-25.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 26 to 29.
Changes point 4 of [ADR 0016](../../docs/adr/0016-event-admins.md). The rules of
[ADR 0021](../../docs/adr/0021-scoring-is-a-right-for-one-match.md) stay.

**Input**: owner, 2026-12-25: "I should have quick search for "give it to" so i can give anyone scoring job quickly who ever is available" and
"also my event admin can not assign scorers and every job allocation rely on me that way."

"Give it to" showed only people who had offered to score. For anybody else the admin had to leave the match and use "Give a role". The rights of
event admins began five days before the event, so until then everything came to the owner.

## Requirements

- **FR-001** "Who scores this match?" has a search by name or village, on every page where it opens. One tap gives the match.
- **FR-002** The person need not have offered to score, but must have signed in once. If nobody is found, the page says so and names the code of
  the match as the other way.
- **FR-003** Whoever scores another match now is shown with that match and has no button. One person scores one match at a time.
- **FR-004** If the person asked for this match, the search shows it and keeps the request.
- **FR-005** Event admins begin at the moment the owner chooses them, also those chosen before this change. They approve volunteers, choose
  scorers and post notices.
- **FR-006** They start games and enter results only on the event days, as before. The schedule names the day, and shows no early start until then.
- **FR-007** Their rights still end by themselves, and "Stop all event admins" still holds at once.
- **FR-008** "What they did" begins for each event admin when they were chosen.

## Edge cases

- The person plays at that time: the page asks once more, as before.
- Two admins give the same match, or the same person, at the same moment: one of them is told what happened.
