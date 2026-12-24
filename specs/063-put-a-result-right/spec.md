# 063: Winners go on at once, and an admin can put any result right

**Status**: Built 2026-12-24, see [tasks](tasks.md). Not tried on a real phone.
**Decisions**: [ADR 0025](../../docs/adr/0025-admin-overrides-any-result.md), [decision log](../../docs/14-decision-log.md) of 2026-12-24, 72 to 81.
Changes [057](../057-schedule-run-by-people/spec.md), story 4.

## How it was

- The winner goes into the next match at once when a scorer finishes, and the loser of a semi-final into the match for third place. This stays.
- Admins can correct a result or open a match again, but only until the next match begins. After that the server refuses everybody, also the
  site admin.
- The places of a race can be changed by an admin at any time.
- Locking a draw makes the matches of all rounds, and the schedule page lists each of them, also without a time. Unknown sides say "To be decided".

## Stories

1. **Trust.** A scorer finishes a knockout match. The winner stands in the next match of the schedule at once.
2. **A mistake is seen early.** The next match has not begun. The site admin taps "Change result" and chooses the other side. The names change.
3. **A mistake is seen late.** The next match runs or is over. The site admin reads which matches are affected and chooses what really happened.
4. **The whole way to the final.** Once the draw is locked, anybody finds all rounds: "Winner of Quarter-final 1 – Winner of Quarter-final 2".

## Requirements

- **FR-001** "Change result" stands on each finished match and race for site admins: in Control and on the page of the match. They choose the winner, and can
  type the right score. A reason is asked, is optional, and only admins read it.
- **FR-002** Only site admins may change a result after the next match has begun. The server refuses everybody else and says to ask a site admin.
- **FR-003** If no later match has begun, the right side takes the place of the wrong one, in the next match and in the match for third place.
- **FR-004** If a later match has begun, the page names each affected match and offers two answers:
  - **"Only the name was wrong"**: the right side really played. The two entries change places in all later matches of this draw. Scores stay.
  - **"It has to be played again"**: the wrong side really played. The next match is Upcoming again with the right side, without a result, and
    everything that came from its old result is taken back too.
- **FR-005** The page shows the state after the change before anything is saved. All of it is saved in one step or not at all.
- **FR-006** If somebody changed one of these matches meanwhile, nothing is saved, and the page shows the new state.
- **FR-007** Winners that were already posted for this group are worked out anew. Awards that people see follow the new result.
- **FR-008** The history and the steps of each touched match say who changed it, when, the reason, and the old result. Visitors do not see this.
- **FR-009** Players, followers and scorers get one alert about the right result, not one for each touched match.
- **FR-010** Points that volunteers earned stay with them.
- **FR-011** Correcting only the score, with the same winner, touches no other match.
- **FR-012** A side that is not known says which match it comes from, in both languages.

## Edge cases

- A later match is live at this moment: the page says so in clear words. "Played again" stops it, and its scorer reads why.
- A later match was a free place or "did not come": it follows the same two answers.
- A group match decides who went on: if the knockout has begun, the page shows whether the table changes who goes on. If it does, the site admin gets
  the same two answers, one answer for all changed places.
- "Result later" on a later match: there is no score to keep, only the name changes.
- A draw is locked after the plan was made: its matches are in the list with "time not known yet", in the order of the rounds, and can be started.

## Not part of this

- Approval by an event admin. The owner decided against it on 2026-12-24.
