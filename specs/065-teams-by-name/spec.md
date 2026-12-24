# 065: Teams by name

**Status**: Built 2026-12-24.
**Decisions**: [decision log](../../docs/14-decision-log.md) of 2026-12-24, 96 to 102.
Builds on 017 (teams and their entries) and [ADR 0017](../../docs/adr/0017-final-lists-locked.md) (locked lists).

**Input**: owner, 2026-12-24: "yes, build add a team by name only and allow [forming] team under it." Before that: "ater that we'll lock entries
and draft them . let we pick teams to draft manually."

Most team lists arrive with only the name of the team. The site asked for at least one player for each team, so such a team could not be
entered, and no draw could be made.

## Stories

1. **Enter teams by name.** An admin opens the group, taps "Enter team", and types or pastes the names, one on each line.
2. **Make the draw.** The teams stand in the draw like all others, also without players.
3. **Form the team later.** The admin opens a team, adds players a few at a time, and chooses the captain and vice-captain. This works after the
   lists are locked and after the draw.
4. **Everybody sees the teams.** The public page of the game lists the teams by name. A team opens to show its players.

## Requirements

- **FR-001** Only site admins can add teams by name and fill them. The API refuses everybody else.
- **FR-002** Works for each group whose entries are teams. No name of a game stands in the code.
- **FR-003** A name that is in the group already is left out, and the page says which. A repeated request never makes a second team.
- **FR-004** Either all new names are saved or none.
- **FR-005** The first time, the page asks how many of a team play in a match. The site then makes the team game with the roles captain and
  vice-captain. Later it does not ask again.
- **FR-006** Too few players do not stop an admin who fills an entered team. Too many do, and so does a player of another team in the group.
- **FR-007** Players are new names, one on each line, or people who are on the site already.
- **FR-008** The captain is saved at once. Choosing a new one takes the role from the old one.
- **FR-009** Today tells the admin how many teams of a game have no players.
- **FR-010** A sheet that is imported later fills the team of the same name and does not make a second one.
- **FR-011** The public pages show no private field. A test proves it.
- **FR-012** (2026-12-25) The page offers no teams that belong to another game of the event.

## Not part of this

People who enter their own team still name its players. The site does not choose players or draw places by itself.
