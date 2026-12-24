# 061: Fewer roles

**Status**: Built 2026-12-24, not deployed.
**Decisions**: [ADR 0023](../../docs/adr/0023-fewer-roles.md), [decision log](../../docs/14-decision-log.md) of 2026-12-24, 55 to 62.
Builds on [060](../060-roles-first-control/spec.md).

## Stories

1. **Few roles to choose from.** The site admin sees Event admin, four jobs for volunteers, and Admin.
2. **Marks from paper.** An event admin opens "Write the marks" in Control and copies what the judges wrote.
3. **Nobody loses more than the old role.** Accounts, entries, scores and other roles stay, and the history says who had what.

## Requirements

- **FR-001** The roles are: Admin, Event admin, Match starter, Stage list, Journalist, Trusted journalist, Scorer of one match, Team manager, Member.
- **FR-002** The update writes each removed role into the change history before it takes it away.
- **FR-003** The server refuses to give a removed role. A row that still names one opens nothing.
- **FR-004** Only site admins set up events, make draws, change entries, see private details and print papers.
- **FR-005** Site admins, and event admins from the first event day until their corrections are over, type in marks. The server refuses
  everybody else, also those who keep the stage list.
- **FR-006** Marks for a game that is not live need a confirmation, which is written into the history.
- **FR-006a** Marks may have two decimals, because an average is seldom a half. The buttons still step by a half.
- **FR-007** The first three places are filled in once everybody who performed has marks. Publishing stays a tap of its own.
- **FR-008** "People and roles" makes site admins and shows the other roles somebody has. Roles of an event are given on its own page.
- **FR-009** Giving a volunteer a task by half day is removed: the only task left there was Judge.
