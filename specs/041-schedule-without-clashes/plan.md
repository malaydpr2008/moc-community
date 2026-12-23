# Plan: Plan the days

**Date**: 2026-12-23 | **Spec**: [spec.md](spec.md) | Also covers [spec 052](../052-one-line-for-each-game/spec.md) stories 1 and 5.1 to 5.2

## Parts (decision [0009](../../docs/adr/0009-calculations-apart-from-data.md))

| Part | File | Does |
|---|---|---|
| Calculation | `apps/api/engine/planning.py` | Plain facts in, plan and clashes out. No database, no clock |
| Facts | `apps/api/events/services/plan_facts.py` | Reads matches, races, stage groups and all members of pairs and teams |
| Service | `apps/api/events/services/day_plan.py` | Settings, answer for the page, saving |
| API | `/api/v1/festivals/<slug>/plan/` | GET last settings, POST try, PUT make it the schedule. Only whoever manages the event |
| Page | `/work/events/<slug>/plan` | Hours and lunch, a card for each game, the plan, then accept |

## Rules

- Whatever can start first gets the next free place. When several can, the earlier round goes first, then whoever plays the most.
- A match waits for the matches its players come from, and for their rest.
- Without a draw the number of matches is an estimate. It counts for "does it fit", and is never saved.
- A match that does not fit is still placed, after the hours of its last day, and is named with the minutes.
- Trying keeps the settings (`Festival.plan_settings`), not the plan.
- Saving replaces the lines of the last plan (`ScheduleTrack.from_plan`) and moves the planned matches out of lines made by hand. Other
  items in those lines stay. Once a match was played, there is no new plan.
- A wait of up to 15 minutes belongs to the match before it; a longer one is a line of its own ("Lunch" or "Break").
- The saved schedule is checked again each time the page opens, also after moves by hand.
- The answer holds names and villages for organizers only, no phone, age or other private field.

## Not covered yet

Matches fixed by hand that a new plan leaves in place (story 2, scenario 3); the warning in the moment of a move (story 1, scenario 3);
judges and scorers who also play; the check without internet (FR-008); ends corrected during the day (FR-007, with spec 052 story 6);
"possible times" that are hidden until the organizer shows them (spec 052, story 5.3).
