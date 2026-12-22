# 0009: Calculations live apart from the data they use

**Status**: Accepted 2026-12-22 (the owner left the choice to the developer)

## Context

The owner wants match percentages for repeats, planning without clashes, and win probabilities and statistics for
cricket, and wants to use them later in other parts of the site.

## Decision

Three layers, each knowing only the one below it:

| Layer | Job | May not |
|---|---|---|
| **Engine**: `apps/api/engine/` | Pure calculations: text and record similarity, groups, clashes, planning, probabilities | Touch the database, Django, the clock or any name of a game |
| **Collectors**: `<app>/services/*_facts.py` | Read the database and hand plain facts to the engine | Calculate |
| **Users**: services and views | Check permissions, save and show results | Repeat a calculation |

- The engine takes plain values and returns plain values with an **explanation** of each result, because staff must see
  why two people are 90% alike.
- Random calculations take a fixed seed, so the same facts give the same answer and can be tested.
- Python's standard library first. A new package needs a reason in the plan of the spec that wants it.
- A test fails if the engine imports Django or an app.
- Numbers that can change, such as weights and limits, are data with a version, not fixed in the code.

## Alternatives considered

- **A separate service.** One more thing to run on a home server, for calculations that take less than a second.
- **Calculating in the browser.** Private facts would have to be sent to phones. Only live cricket figures that must work
  offline may be calculated there, from the same test cases.

## Consequences

- `accounts/services/name_match.py`, the schedule projection and the cricket figures move into the engine step by step.
- More files for small calculations. In return each can be tested without a database.
