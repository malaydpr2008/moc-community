# 069: The schedule is the place for a match, and a monitor for phones

**Status**: Built 2026-12-25.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 16 to 22.
**Replaces**: [049](../049-monitor/spec.md) and the old TV page.

**Input**: owner, 2026-12-25: "you can add schedule page for public view and people should also be able to view match from there. our admins
can assign controls from there, people can volunteer from there. first design our schedule pages and then put all necessary controls there.
also design our monitor for games and other events and implement. keep in mind that most of people are watching on mobile".

## Requirements

### Schedule

- **FR-001** The way to the schedule shows as soon as the event has a match or a planned item. Before, it waited for "Plan the days".
- **FR-002** Matches that are on now come first, as cards with their points. A tap on a match opens its page.
- **FR-003** On a phone there is one search box, and the filters open with one button.
- **FR-004** An event admin has a black button on every match. It opens the controls over the page: starts soon, start, finish, not live, who
  scores. After a tap they stay open and the page behind them is renewed.
- **FR-005** An event admin also has: needs approval with the number, no scorer yet, start a match early, message to everybody, and Control.
- **FR-006** Everybody else has "I want to help with scoring". It leaves the matches that can still be scored, and one tap asks for one of
  them. Without an account the person signs in first. An admin approves, as before ([058](../058-scoring-by-match/spec.md)).
- **FR-007** The browser's Back button closes the controls and leaves the page where it was.
- **FR-008** The page of a match has the same controls in the same place.
- **FR-009** Rights do not change. The server refuses what a person may not do.

### Monitor

- **FR-010** `/events/<event>/monitor` is public and renews itself. It shows for each place what is on now, with points, and what is next.
- **FR-011** Games and programmes stand on the same page. One game can be chosen.
- **FR-012** One column on a phone, more on a wide screen. A wide screen can show it over the full screen.
- **FR-013** Admins have the same button on it as on the schedule.
- **FR-014** It never says that something is late.
- **FR-015** The old address `/tv` leads to the monitor.

## Edge cases

- Nothing is on: the page says so and shows what comes next.
- A practice event has no public schedule. Its admins use the list in Control.
- Two admins tap the same match: the second one is told what already happened.
