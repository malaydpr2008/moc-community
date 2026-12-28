# 0034: A game that nobody counts ends with three taps

**Status**: Accepted 2026-12-28. The owner asked on that day for "simple win loose, 1st second third system for other games" without "a lot of resources". This record
says how it is done. Points marked "Our choice" can still change. Details: [spec 081](../../specs/081-solid-scoring-and-clear-papers/spec.md).

**Changes**: the consequence "The site does not say who won a stage programme" of [0024](0024-volunteers-score-admins-start.md). Its point 6 stays, and this record says how
the places are entered.

## Context

Four games are counted point by point or ball by ball. All the others end with a winner or with three places. There were several ways to enter them: a pop-up on the page of the event, a panel
with heats, the form of a match, and for stage programmes none at all. Some worked only after somebody had pressed Start. On a day with fifteen games, a helper at the finish
line has to know one way.

## Decision

1. **One list for every game with places.** All names stand in it. A tap beside a name gives 1, 2 or 3. It is the same for races, fun games and stage programmes.
2. **The first place alone is enough, and it ends the game.** Whoever is first has won. Nobody has to press Start before. *Our choice.*
3. **A game without points in which two play has two buttons: who won.**
4. **A stage programme may have places, if its organizers want them.** Without them it ends with "The programme is over". *Our choice*: nothing asks for places there, because the
   owner said on 24 December that three of these programmes get none.
5. **Winners show at once, everywhere.** Event admins and the scorer of that game can correct them, and Control can undo them.
6. **One page lists all games that nobody counts**, so that at the end of a day nobody has to search for the one that is missing.

## Consequences

- A helper learns one list. A game can be finished in a few seconds.
- The site can now say who won a stage programme. It still knows no marks.
- Heats, times and remarks can no longer be entered on the phone. What is there already stays and is shown.
- Places are the word of one person. Whoever wants proof keeps the paper with the signatures.
- A new kind of game needs no work, as long as it ends with places or a winner.

## Alternatives considered

- **Marks by judges.** Removed in [0024](0024-volunteers-score-admins-start.md), because nobody has the marks in time.
- **Heats with times and qualifiers.** It was there, and it made the page long. A list on paper does it at the track.
- **Counting points for every game.** Each needs its own rules, tests and people who know them.
