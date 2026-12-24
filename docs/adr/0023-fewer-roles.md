# 0023: Site admins and event admins replace four older roles

**Status**: Accepted 2026-12-24 (owner). Details: [spec 061](../../specs/061-fewer-roles/spec.md).

**Changes**: the roles Organizer, Member manager and Judge of the constitution (3.1.0) and [docs/05](../05-roles-permissions-privacy.md);
"Organizers" in [0016](0016-event-admins.md) and [0021](0021-scoring-is-a-right-for-one-match.md) now means site admins. Editor went away
with [spec 060](../../specs/060-roles-first-control/spec.md).

## Context

The site had two generations of roles. Organizer, Editor, Judge and Member manager came first, had no end, and overlapped with each other and
with Admin. Event admin, journalist, match starter, stage list and scorer of one match came later, belong to one event and end with it. The
owner: "We had only one assigned role. I think we can remove these [...] If these roles wil be required if future then we'll create them again."

## Decision

1. **Organizer, Member manager and Judge are removed.** Nobody can be given them, and the update takes them from those who have them. The
   change history keeps who had which role. Accounts and all other data stay.
2. **Site admins do what Organizers and Member managers did**: events, games, draws, entries, people with private details, papers, awards.
3. **Judges write on paper.** Site admins and event admins of the event type in the marks. Event admins can do it from the first event day until
   their time for corrections is over. After a game is over they confirm it once, and it goes into the history.
4. **Whoever types has one set of marks for each performer.** With several judges they type the average. If two people type marks for the same
   performer, the website takes the average of both.
5. **Team manager stays.** It is limited to one team and nothing replaces it.

## Consequences

- Fewer people see private details: only site admins.
- Whoever prepares an event has to be a site admin, who can do everything. A limited role for preparing can be made again if it is needed.
- Judges need no account and no phone. Somebody has to carry the paper to an event admin.
- The site no longer knows how many judges there are. It fills in the winners once everybody who performed has marks.
- After going back to the version before, these roles exist again, but nobody has them.

## Alternatives considered

- **Hide the roles and keep the code.** Every new page would still have to think about them.
- **Keep Judge for marks on the judge's own phone.** One more person to sign in, name and explain for each programme, a week before the event.
