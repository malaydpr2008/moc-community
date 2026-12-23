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
   and Results inside) and Finished.
3. **A missed match can be finished directly**, without the steps between, with a result or without one. A missing result can be added at
   any time later.
4. **A finished match is opened again only with the owner's yes.** The same button asks "are you sure" and sends the owner a request with
   the reason. *Our choice*: whoever finished a match by mistake can take it back alone for 2 minutes. After that, choosing another
   winner needs the owner too, because it has the same effect.
5. **Every event admin sees who did it.** The name and time of the last step stand in small letters on each match, and one tap shows
   all steps. Members, volunteers and visitors do not see it.
6. **"Starts soon" is sent by an event admin**, 30 or 15 minutes before. It stands in the bell of every member. *Our choice*: the phone
   itself rings only for the players, for people who turned on the alert of this match or follow a player, and for its scorer.
7. **What the clock did until now goes away**: the alert 10 minutes before the planned time, and the alerts to phones about late and
   long matches.

## Why this way

- What the site shows is true, because a person who stands there has said it.
- Trust with names: everybody may do a lot, and everybody can see who did it.
- Opening a finished match can turn a whole draw around. This is rare, so one person can look at each case.

## What it costs

- If no event admin taps, the site stands still. Several admins must share the games, and each game needs a name for each half day.
- Nobody is reminded of a forgotten live match on the phone. Control still shows quietly how long it has been live.
- If the owner does not answer, a request waits. The match stays finished, and the event goes on.
- Without a winner, the next round of a knockout stays open until somebody adds the result.

## What it changes in older decisions

- [0016](0016-event-admins.md): event admins may still enter and correct scores, but opening a finished match and changing its winner after 2 minutes go to the
  owner. The alerts that go from one admin to the next stay for volunteers and news, not for late or long matches.
- [0019](0019-volunteer-jobs-levels-and-record.md) stays: activity points and the record of volunteers are seen only by the owner. The names in point
  5 are about matches, not about points.
- Specs 046, 048, 051, 052 and 056 say at the top what this decision replaces in them.

## Still open for the owner

1. May the person who finished a match take it back alone for 2 minutes, or does every case go to the owner?
2. Who stands in when the owner does not answer a request, for example while taking photos? Until this is answered: nobody.
3. May a "starts soon" of a large match, such as a final, ring on all phones? Until this is answered: no.
