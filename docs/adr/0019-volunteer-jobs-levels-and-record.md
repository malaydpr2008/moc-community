# 0019: One job for one person, levels of trust, and a record that stays

**Status**: Accepted 2026-12-23 (owner). The numbers of points and the rights of each level are proposed in
[spec 055](../../specs/055-volunteer-jobs-and-record/spec.md) and wait for the owner's yes.

**Changes**: point 6 (leaders) of [0014](0014-helpers-are-roles-with-a-place-and-an-end.md), and FR-013 "volunteers must not be rated"
with "rewards" out of scope in [spec 051](../../specs/051-volunteers-and-duty/spec.md).

## Context

The owner wants one name, volunteers. A job given to one person must not be given to another. Volunteers who do well get more
responsibility, and their work is counted and kept, so that they can be rewarded. Today a task is only a role: two people can have the same
one, and nothing is left of it when it ends or the event is deleted.

## Decision

1. **One name.** People see "volunteer" and "job". "Helper" is not used on screen. A journalist writes news.
2. **A job is a thing of its own**, with one person at most. More people for the same work are more numbered places, added on purpose. The server
   guarantees it, not the page.
3. **A job can move, never double.** Moving it ends one right and begins the other in one step. People who asked for a taken job stay in reserve.
4. **Rights still come only from a role with a place and an end.** A level makes the rights of a job wider. Without a job it opens nothing.
5. **Three levels** below event admin: volunteer, senior volunteer, team leader. The site suggests, a person decides. Only the owner makes
   team leaders and event admins.
6. **Points come from recorded work** and from an admin's "Thank you". Undone work does not count. There are no minus points.
7. **The record belongs to the person, not to the event.** It stays when an event is deleted and with "Start fresh"
   ([0018](0018-signed-up-members-are-never-deleted.md)). It names no other people.
8. **Not public.** The person and the admins see it. A public ranking would need a new decision, also because some volunteers are children.

## Consequences

- Giving a job needs internet, because only the server knows whether it is free.
- Points reward what the site can see. Help for people beside the site needs a "Thank you" by an admin, or it stays unseen.
- Work must be counted in the services that do it. A new kind of work needs a line in the table of points.

## Alternatives considered

- **Points typed by admins.** Quick, but unfair and open to favours.
- **Levels given automatically from points.** Many small results do not show that somebody can lead others.
- **Counting from the history when needed.** The history is emptied by "Start fresh", and it does not know which job it was.
