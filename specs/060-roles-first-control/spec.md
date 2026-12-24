# 060: Control begins with roles

**Status**: Built 2026-12-24, not deployed.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-24, 44 to 54. Changes parts of specs 046, 054, 055 and 056.

## Stories

1. **Give a role in seconds.** The site admin opens Control, types a name, and turns a role on or off with one tap.
2. **Event admins help with that.** They answer volunteers and give the jobs of volunteers, but cannot make anybody an admin.
3. **Tell everybody.** Dinner, rain, "we go on" or own words go to all phones as a message. The schedule stays as it is.
4. **Nothing twice.** Each job has one place. Old pages and buttons for the same job are gone.

## Requirements

- **FR-001** Before the event, Control begins with "Give a role": search, people waiting for an answer, everybody with a role.
- **FR-002** On event days matches come first, then what needs an answer, then the buttons for a message, roles and the schedule.
- **FR-003** The server says which roles a person may give. It refuses all others with `only_owner`, also without the page.
- **FR-004** Nobody gives a volunteer job to themselves. The last site admin cannot be removed.
- **FR-005** A judge gets exactly the games that are tapped, until the event ends.
- **FR-006** A role that has not begun shows when it begins.
- **FR-007** Event admins do not see who has a role for the whole site.
- **FR-008** The site admin can stop all event admins at once and sees what they did, on the same page.
- **FR-009** A message never changes a time, a break or a match. Sent twice with the same id, it appears once. It can be taken back.
- **FR-010** Removed: running late, match length, breaks and "start the day" by hand, the pages "Volunteers" and "Event admins" (their
  addresses lead to the new page), the role Editor.
- **FR-011** Old steps of these kinds stay readable in the list of steps, and cannot be undone any more.

## Not part of this

Unused columns and break states stay until after the event, so that going back to the version before works.
