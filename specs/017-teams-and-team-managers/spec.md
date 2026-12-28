# Feature Specification: Teams and team managers

**Feature Branch**: `017-teams-and-team-managers`

**Created**: 2026-12-19

**Status**: Draft (waits for the owner's yes)

**Input**: owner, 2026-12-19: "we also have cricket in tournament do we have proper record and team manager for it?"

## Why

Today a team exists only inside one event group: it is typed in the entry form with its players and a captain, and is
gone for the next event. There is no squad that lasts, no team manager, no playing XI for a match, no vice-captain or
wicket-keeper, no team page. Cricket needs all of this; other team games (doubles, kabaddi, tug of war, volleyball,
relay) benefit too, so teams are built for every game, not only cricket.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A team that lasts (Priority: P1)

An Organizer (or a member who wants to start a team) creates a team: name, short name, logo or colour, the game
(Cricket), home area or mohalla (optional), and its **team manager**. The team keeps its squad across events and
seasons.

**Why this priority**: the base for team entries, team pages and team records.

**Independent Test**: create "Bhatt XI" for cricket with a manager; enter it in two events: both use the same team and
squad; the team page lists both events.

---

### User Story 2 - The team manager runs the squad (Priority: P1)

The **team manager** (a role given for one team) adds players from the member register (or adds a walk-in player who
is not a member yet), removes them, and marks the **captain**, **vice-captain** and **wicket-keeper** (the roles inside
a team are a list an Admin can change per game). The manager enters the team into an event group when entries are
open, and checks that every player fits the group (age, gender).

**Why this priority**: the owner asked for a team manager; Organizers shouldn't type every squad.

**Independent Test**: a team manager adds 14 players, marks captain and wicket-keeper, and enters the team into
"Cricket — Open"; a player under the group's age shows a warning; the manager can't edit any other team.

**Acceptance Scenarios**:

1. **Given** a player is in two teams of the same game in the same event, **Then** the second entry is refused with
   the name of the first team.
2. **Given** a squad limit set by the group (for example 15), **Then** the manager can't add a 16th player to the
   entry.
3. **Given** the team manager is away, **Then** an Organizer of the event can manage the entry.

---

### User Story 3 - Playing XI for each match (Priority: P1)

Before a match, the team manager (or the match's Scorer) picks the **playing XI** (or the game's number of players)
from the entered squad, with the captain and wicket-keeper for that match and the batting order (cricket). Players
not picked are the bench. Offline: the Scorer can pick it at the ground with no internet.

**Independent Test**: pick 11 of 14; the scorecard (spec 018) offers only those 11; a 12th is refused for a game of 11.

---

### User Story 4 - Team page (Priority: P2)

The team page (`/teams/<name>`) shows the logo, manager, squad with photos and team roles, events played, results,
titles, and (for cricket, from spec 018) the team's top run-scorers and wicket-takers. Shareable.

**Independent Test**: after one event, the team page shows its matches, result and the medal; visitors see names and
photos only.

---

### User Story 5 - Player moves between teams (Priority: P3)

A player can leave one team and join another between events; their records stay with them (spec 016), and the old
team's past squads still show them for past events.

### Edge Cases

- A team without a manager: Organizers manage it; the team page shows "no manager".
- A walk-in player added by a manager: created as a card "not yet signed in" (spec 010) and can be claimed later.
- Doubles: a "pair" is a team of two made in the entry form (as today); making it a lasting team is optional.

## Requirements *(mandatory)*

- **FR-001**: Teams MUST be lasting records: name, short name, logo or colour, game (activity type), area (optional),
  active; with a squad of players (members or cards) and team roles (captain, vice-captain, wicket-keeper; the list is
  data per game).
- **FR-002**: A new role **TEAM_MANAGER**, scoped to one team, MUST let a person manage that team's squad, entries
  and playing lineups only (constitution 2.1.0). A manager who is not staff finds only members who let themself be seen in the
  directory, whoever is or was in the team, and their own family; everybody else is added by name (2026-12-28).
- **FR-003**: An event entry for a team game MUST copy the squad at entry time (the entry's squad), so later squad
  changes don't change past events; limits per group (squad size, eligibility) MUST be checked.
- **FR-004**: Matches MUST record each side's lineup (playing players, captain, wicket-keeper, order) and bench;
  lineups MUST be editable offline by the Scorer and synced as other match data.
- **FR-005**: Today's per-event `Team` / `TeamMember` records MUST map onto lasting teams and entry squads without
  losing data (the live site has none yet).
- **FR-006**: Team pages MUST show only names, photos and team roles publicly (constitution II).

### Key Entities

- **Team** (reworked): lasting; game, name, short name, logo, colour, area, active.
- **TeamPlayer** (new): team, person, team roles, joined, left.
- **EntrySquad** (new): the event entry (`EventRegistration`), its players and roles at entry time.
- **MatchLineup** (new): match, side, players in order, captain, wicket-keeper, bench.
- **RoleAssignment**: role `TEAM_MANAGER` with a team scope (new scope field).

## Success Criteria *(mandatory)*

- **SC-001**: A team manager builds a 15-player squad and enters the team on a phone in under 5 minutes.
- **SC-002**: A team manager can't change anything outside their team (permission tests).
- **SC-003**: Picking a playing XI offline and syncing later keeps it exactly (sync tests).

## Assumptions

- Spec 010 (member register, roles screen) and 011 (activity library, groups, entries) come first.
- The team roles' list (captain, vice-captain, wicket-keeper, …) is data per game, with cricket's as a starter.
