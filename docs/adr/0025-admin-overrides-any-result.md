# 0025: Winners go on at once, and a site admin can change any result

**Status**: Accepted 2026-12-24 (owner). Points marked "Our choice" can still change. Built 2026-12-24. Details:
[spec 063](../../specs/063-put-a-result-right/spec.md).

**Keeps**: point 2 of [0020](0020-people-run-the-schedule.md): the scorer finishes the match, and nobody has to check it first.
**Changes**: "when the winner's next match has begun, that match has to be settled first" (point 4 of 0020), for site admins only.

## Context

On the same day the owner first wanted event admins to approve each knockout winner, and then decided against it: "lets trust scorers and winner
moves to next round. give me (super admin) control to manually override results in case of any mistake happen by scorers."

Today everybody, also the site admin, is refused as soon as the next match has begun. Then a wrong name can stay until the final.

## Decision

1. **A scorer's result counts at once**, and the winner stands in the next match. No approval.
2. **A site admin can change the result of any match at any time**, also when later matches have begun or are over.
3. *Our choice*: when later matches are affected, the site shows them first and asks what really happened: only the name was wrong, or the
   match has to be played again.
4. *Our choice*: event admins keep what they have. They correct a result until the next match begins, and then ask a site admin.
5. **A locked draw fills the schedule with all its rounds.** Sides that are not known yet say where they come from.

## Consequences

- No waiting between rounds.
- A wrong name can be seen for a while, and phones may have had an alert about it.
- Changing an old result can touch several matches, so all of it happens in one step or not at all, and the history keeps the state before.

## Alternatives considered

- **An event admin approves each winner.** Decided first and withdrawn by the owner the same day.
- **Take back every later match one by one, from the last to the first.** Possible today, but slow and easy to get wrong during the event.
