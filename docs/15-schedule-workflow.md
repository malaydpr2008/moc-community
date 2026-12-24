# The schedule: how a match goes through the day

Draft of 2026-12-23. For the owner and the event admins. Why it works this way: [decision 0020](adr/0020-people-run-the-schedule.md).
Built as [spec 057](../specs/057-schedule-run-by-people/spec.md).

**In one sentence**: the plan gives the order, people move the matches, and everybody sees who moved them.

## The way of a match

```mermaid
flowchart LR
  U[Upcoming] -->|Start| L[Live]
  L -->|first point| S[Scoring]
  S -->|the score is final| R[Results]
  R -->|Finish| F[Finished]
  L -->|Finish| F
  U -->|missed: Finish| F
  F -.->|Open again| L
```

| Step | It means | Who moves it on | Members see |
|---|---|---|---|
| Upcoming | In the order, with an "about" time | Event admin: "Starts soon", then "Start" | Upcoming |
| Live | They play. Nobody counts points | Event admin: "Finish" | Live |
| Scoring | The scorer counts points | Scorer | Live, with points |
| Results | The score is final | The scorer: "Finish", at once. An event admin can do it too | Live, with the final score |
| Finished | Over | Nobody. An event admin can open it again | Finished, with the result if there is one |

Scoring and Results come by themselves from the points. A match without a scorer goes from Live to Finished. A match that nobody has touched stays
Upcoming, also when its time has passed.

**When Finish works**: only with a final score. The score screen knows the rules of the game and says what is missing, for example "21 points and 2
more than the other". Nobody checks the result again. If a game has no such rule, such as goals until the time is up, the screen shows the
score and the winner, and the scorer says "Yes, time is up".

## Before the event

1. The owner enters courts, minutes and hours in "Plan the days" and accepts a plan. It is an order, not a promise.
2. The owner names the event admins and decides who looks after which games in which half day.
3. Volunteers ask for matches on the schedule or by the code of a match. Event admins approve them there, with the filter "Needs approval".

## A normal match

1. **30 or 15 minutes before**: the event admin taps "Starts soon" and chooses 30 or 15. Members see it in the bell. The phones of the
   players, the followers and the scorer ring.
2. **They are there**: "Start". The match is live for everyone.
3. **They play**: the scorer counts, or nobody does.
4. **It is over**: the scorer taps "Finish". Without a scorer, the event admin does. The winner goes on to the next round.

If it starts later than announced, tap "Starts soon" again with the new time. The old line is replaced.

## Something went differently

| What happened | What the event admin does |
|---|---|
| The match was played and nobody started it on the site | "Finish", then choose the winner, with or without a score |
| It was played, and nobody knows the result yet | "Finish", then "Result later". Visitors see "Finished". Admins see "No score yet" until somebody adds it |
| A match ends early: rain, injury, one side stops | The scorer or event admin says who stopped. For anything else the event admin chooses the winner and writes the reason |
| One side did not come | "Not here", as today |
| Nobody came | Put it aside, as today, and bring it back later |
| Another match goes first | Start that one. The order is only a help |
| The whole day runs late | Nothing has to be moved: each match begins when somebody taps "Start". Tell people with "Message to everybody" |
| Finished by mistake | The same button, now "Open again". The site warns, and after "Yes" the match goes on |
| Wrong score, right winner | Correct the score. It stands in the list with your name |
| Wrong winner, next match not begun | "Open again", then "Finish" with the right winner. Or a site admin taps "Change result" |
| Wrong winner, next match has begun | Only a site admin: "Change result". The page says which later matches change |

## What opening again does

1. The site asks: "Open this match again?" and says that the result is taken back and the winner leaves the next round.
2. After "Yes" the match is live again with its old points, or upcoming if it was never started.
3. The tiny line says who opened it. The owner sees it in the list of steps.

If the next match of the winner has already begun, the site names that match and changes nothing. A site admin uses "Change result" then
([0025](adr/0025-admin-overrides-any-result.md)):

1. Choose the right result.
2. Say what really happened: "Only the name was wrong" (the names change places, scores stay) or "It has to be played again" (the later
   result is taken back).
3. Read which matches change, then save. All of it is saved together or not at all.

## A stage programme

1. The names come from the entries. There is no order.
2. A volunteer asks for the programme, or an event admin gives it, like a match.
3. The scorer taps "Start the programme", then "On stage" beside a name, and "Done" after it. Tapping the next name marks the one before as done.
4. "End the programme" ends the job too. It can be opened again.

## Who did what

On each match in Control, in one tiny line: "Scored and finished by B, 10:41" or "Opened again by C, 10:50". If two people did it, it
says "Scored by A, finished by B". One tap shows every step.
All event admins and the owner see it. Volunteers, members and visitors do not.

If somebody misuses the schedule, the owner opens "Event admins" and takes the person out. Their rights end at once. What they did stays in
the list, and the owner can put it right.

## Ask of every event admin

- Move only matches of your own games, unless another admin asks you.
- Tap when it happens, not from memory in the evening.
- Better "Result later" than a guessed result.
