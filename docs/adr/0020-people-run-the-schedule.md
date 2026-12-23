# 0020: People run the schedule, not the clock

**Status**: Accepted 2026-12-23 for points 1 to 7, which are the owner's words. The details marked "Our choice" can still change. Built in
[spec 057](../../specs/057-schedule-run-by-people/spec.md). The day step by step: [docs/15](../15-schedule-workflow.md).

## Context

Earlier plans let the site do more and more by the clock: an alert ten minutes before the planned time, questions when a match is late or
silent, a line that calls the next players, a forecast for every match. At a community event matches start early, late or
not at all. Then such automation tells people things that are not true, and somebody has to correct the site during the busiest hours.

The owner decided: no rigid schedule. The event admins and the owner move the event forward by hand.

## Decision

1. **Only a person changes a match.** The site never starts, finishes, moves or announces a match because of the time. The plan gives an
   order and "about" times, and can be changed at any moment.
2. **The way of a match**: Upcoming, Live, Scoring, Results, Finished. Everyone sees three of them as filters: Upcoming, Live (with Scoring
   and Results inside) and Finished. A match that nobody has touched is Upcoming, however late it is. *Added by the owner on 2026-12-23*:
   **the scorer finishes the match, and nobody has to check it first.** Finish works only with a final score, which the site works out from
   the rules of the game. So Results is only the moment between the last point and this tap.
3. **A missed match can be finished directly**, without the steps between, with a result or without one. A missing result can be added at
   any time later.
4. **Every event admin may finish a match and open it again.** The same button asks "are you sure" and says what is taken back. Nobody has to
   say yes, because the names stand on the match (point 5). *Changed by the owner on 2026-12-23*: before, opening again needed the owner's
   yes, with 2 minutes to undo alone. *Our choice*: when the winner's next match has begun, that match has to be settled first.
5. **Every event admin sees who did it.** The name and time of the last step, such as who finished or reopened it, stand in one tiny line on each
   match, and one tap shows all steps. Members, volunteers and visitors do not see it.
6. **"Starts soon" is sent by an event admin**, 30 or 15 minutes before. It stands in the bell of every member. *Our choice*: the phone
   itself rings only for the players, for people who turned on the alert of this match or follow a player, and for its scorer.
7. **What the clock did until now goes away**: the alert 10 minutes before the planned time, and the alerts to phones about late and
   long matches.

## Why this way

- What the site shows is true, because a person who stands there has said it.
- Trust with names: everybody may do a lot, and everybody can see who did it.
- A wrong tap is put right at once by whoever stands there. The owner sees every reopened match afterwards and can take a person out.

## What it costs

- If no event admin taps, the site stands still. Several admins must share the games, and each game needs a name for each half day.
- Nobody is reminded of a forgotten live match on the phone. Control still shows quietly how long it has been live.
- A match that ends early, through rain or an injury, cannot be finished by its scorer with the points it has. The scorer says that one side stopped or
  did not come, or an event admin ends it.
- An event admin can open a match for no good reason. The site does not prevent this; it shows who did it.
- Without a winner, the next round of a knockout stays open until somebody adds the result.

## What it changes in older decisions

- [0016](0016-event-admins.md): event admins may enter and correct scores, change a winner and open a finished match, always with their name.
  The alerts that go from one admin to the next stay for volunteers and news, not for late or long matches.
- [0019](0019-volunteer-jobs-levels-and-record.md) stays: activity points and the record of volunteers are seen only by the owner. The names in point
  5 are about matches, not about points.
- Specs 046, 048, 051, 052 and 056 say at the top what this decision replaces in them.

## Still open for the owner

- May a "starts soon" of a large match, such as a final, ring on all phones? Until this is answered: no.
