# The schedule: how a match goes through the day

Draft of 2026-12-23. For the owner and the event admins. Why it works this way: [decision 0020](adr/0020-people-run-the-schedule.md).
What will be built: [spec 057](../specs/057-schedule-run-by-people/spec.md). Until it is built, the site works as before.

**In one sentence**: the plan gives the order, people move the matches, and everybody sees who moved them.

## The way of a match

```mermaid
flowchart LR
  U[Upcoming] -->|Start| L[Live]
  L -->|first point| S[Scoring]
  S -->|play is over| R[Results]
  R -->|Finish| F[Finished]
  L -->|Finish| F
  U -->|missed: Finish| F
  F -.->|Open again, owner says yes| L
```

| Step | It means | Who moves it on | Members see |
|---|---|---|---|
| Upcoming | In the order, with an "about" time | Event admin: "Starts soon", then "Start" | Upcoming |
| Live | They play. Nobody counts points | Event admin: "Finish" | Live |
| Scoring | The scorer counts points | Scorer | Live, with points |
| Results | The points say it is over. Somebody checks the result | Scorer or event admin: "Finish" | Live, "result is being checked" |
| Finished | Over | Nobody, or the owner opens it again | Finished, with the result or "Result will follow" |

Scoring and Results come by themselves from the points. A match without a scorer goes from Live to Finished.

## Before the event

1. The owner enters courts, minutes and hours in "Plan the days" and accepts a plan. It is an order, not a promise.
2. The owner names the event admins and decides who looks after which games in which half day.
3. Scorers are approved for their matches.

## A normal match

1. **30 or 15 minutes before**: the event admin taps "Starts soon" and chooses 30 or 15. Members see it in the bell. The phones of the
   players, the followers and the scorer ring.
2. **They are there**: "Start". The match is live for everyone.
3. **They play**: the scorer counts, or nobody does.
4. **It is over**: "Finish". The winner goes on to the next round.

If it starts later than announced, tap "Starts soon" again with the new time. The old line is replaced.

## Something went differently

| What happened | What the event admin does |
|---|---|
| The match was played and nobody started it on the site | "Finish", then choose the winner, with or without a score |
| It was played, and nobody knows the result yet | "Finish", then "Result later". It stands under "Result missing" until somebody adds it |
| One side did not come | "Not here", as today |
| Nobody came | Put it aside, as today, and bring it back later |
| Another match goes first | Start that one. The order is only a help |
| The whole day runs late | "Running late" moves the times, by hand |
| Finished by mistake, a moment ago | "Undo" within 2 minutes |
| Finished by mistake, noticed later | The same button, now "Open again": the site warns, asks for a reason and sends it to the owner |
| Wrong score, right winner | Correct the score. This needs no yes, and stands in the list with the name |
| Wrong winner | Within 2 minutes "Undo". Later the owner decides |

## What the owner does with a request

1. The phone rings: "Open again? Match, finished by A at 11:20, asked by B at 11:45: reason".
2. The page shows all steps of this match with names and times.
3. "Yes, open it": the match is live again with its old points, or upcoming if it was never started. Or "No, it stays finished".
4. Both people see the answer in their bell.

If the next match of the winner has already begun, the site says so first. That match has to be settled before this one can be opened.

## Who did what

On each match in Control, in small letters: "Started by A, 10:05. Finished by B, 10:41". One tap shows every step, also what was
undone or refused. All event admins and the owner see it. Volunteers, members and visitors do not.

If somebody misuses the schedule, the owner opens "Event admins" and takes the person out. Their rights end at once. What they did stays in
the list, and the owner can put it right.

## Ask of every event admin

- Move only matches of your own games, unless another admin asks you.
- Tap when it happens, not from memory in the evening.
- Better "Result later" than a guessed result.
