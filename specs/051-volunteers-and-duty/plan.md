# Implementation Plan: Volunteers (stories 1 and 2)

**Spec**: [spec.md](spec.md) | **Decision**: [ADR 0014](../../docs/adr/0014-helpers-are-roles-with-a-place-and-an-end.md)

Stories 3 to 6 are planned together with [spec 047](../047-helpers/spec.md), because they need places.

## How it works

- `events.VolunteerRequest`: one row for each person and event, with the tasks, the approved tasks and the half days
  ("1M" is the morning of day 1). `Festival.volunteer_tasks_off` holds the tasks nobody is needed for.
- Approval writes no `RoleAssignment`. Rights come with a place and a time (spec 047).
- A task added after the approval waits again; the earlier yes stays. The last decision is kept for Undo.
- A tap before signing in is remembered in the tab for one hour and sent after the sign-in, never through the address.
- "Under 18" is worked out on the server. The age and the birth date are not sent.
- Alerts use the existing phone alerts. New requests are bundled for 15 minutes; the live page sends what is left over.
  The alert "approved" waits 10 seconds, so that Undo can stop it.
- Offering needs the server. Without internet the page says so and changes nothing.
- "Start fresh" and deleting an event also delete the requests.

## Addresses

| Address | Who |
|---|---|
| `GET /festivals/<slug>/volunteer/` | everyone who may see the event |
| `PUT /festivals/<slug>/volunteer/` | signed-in people, for themselves |
| `GET /festivals/<slug>/volunteers/`, `POST …/decide/`, `PUT …/tasks/` | organizers of the event and admins |
