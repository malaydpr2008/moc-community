# 0014: A helper is a role with a place and an end

**Status**: Proposed 2026-12-22, together with [spec 047](../../specs/047-helpers/spec.md).
Since 2026-12-23 a helper is called a volunteer with a job, and point 6 is replaced by
[0019](0019-volunteer-jobs-levels-and-record.md).

## Context

Today a role can be limited to an event, a game or a team. It has no place and no end. A helper for one court gets the
whole game, forever. The constitution (principle II) allows only one source of permissions, `RoleAssignment`.

## Decision

1. Helpers use `RoleAssignment`. There is no second table of rights. It gains: a place, an end time, who gave it, and
   whether photos and news wait for an OK.
2. Existing roles are used: Scorer for results and live scores, Judge for marks, Editor limited to an event or place for
   photos and news. No new role is added.
3. An ended role counts nowhere. The normal way to read roles leaves ended ones out, so that the many places which check
   roles cannot forget it. Reading ended roles, for the history, needs its own name.
4. A place becomes a record of its own (name in both languages), used by the schedule of every day. Today each day has its
   own lane, and matches carry the court as free text. Matching by text would break with the first spelling mistake.
5. The server checks place and end for each change, by the time at which the change was made on the phone, within limits
   (spec 047, FR-013 and FR-014).
6. A leader of an area is an Organizer role limited to that area and to the event days. It opens matches, times and places there,
   not the approval of volunteers, draws or private details ([spec 051](../../specs/051-volunteers-and-duty/spec.md)).
7. A volunteer who was approved has no role until a place and a time are given. The request itself is not a permission.
8. What players say about their own match, and what anyone reports as "being played now", is a message. Only somebody with a
   role turns it into a result or makes the match live.
9. "May make matches live" is a Scorer role with a limit: only starting. The limit is a field of the assignment, and the server checks
   it for every other scoring action.

## Alternatives considered

- **A separate "helper pass" that works without signing in.** Faster by a few seconds, but nobody would know who entered a
  result, and a copied link would be a key to the event.
- **One shared account for all helpers.** Cannot be stopped for one person, and the history would be worthless.
- **A new role "Helper".** It would repeat what Scorer, Judge and Editor already allow.

## Consequences

- Roles given before stay as they are: no place, no end.
- Each query about roles has to be looked at once, with a test that an ended role opens nothing.
- The last Admin can never have an end time.
