# 066: One way to make the lists of a game

**Status**: Built 2026-12-25.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-25, 1 to 5.
Changes FR-015 of [064](../064-photos-of-participants/spec.md), FR-011 of 032 (first group of a fun game) and part D of 011 (groups from the library).

**Input**: owner, 2026-12-25: "there are definately two modules working. we either use preexisting or use manual list" and "i cant see
preexisting lists . they must be in code instead of on site. find them all and remove".

Lists came from two sides. The site made "Open to all" by itself when a stage programme or fun game was added, and the admin made others with the
list builder. The settings of a game showed only the second kind, so the first could be neither seen nor removed there.

## Requirements

- **FR-001** The settings of a game show every list of it with its number of entries, however the list was made.
- **FR-002** An admin ticks empty lists and removes them, after one question that names them. A list with entries, matches or waiting requests
  stays, also when somebody asks the API.
- **FR-003** The site never makes a list by itself. A new game is empty, and adding it leads to its settings.
- **FR-004** For a game without lists, one tap makes one common list, "Open to all", for the kind of entry of that game.
- **FR-005** If a common list stands beside special lists of the same kind (one person, pair, team), the page says so.
- **FR-006** Making lists from the groups of the library is gone, with its address in the API. No page used it.
- **FR-007** The list builder offers nothing until a play format or a group is chosen.
- **FR-008** Nothing in the database changes by itself. Lists that exist stay until an admin removes them.

## Edge cases

- Somebody enters a person while the admin removes the list: the server refuses, and the page says why.
- A list was removed on another phone meanwhile: it counts as removed.
