# Tasks: Teams and team managers

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

## Part A — teams and squads (US1, US2 squad) · branch `017-teams-and-team-managers`

- [x] T001 Models: `TeamGame` (+ Cricket starter), `LastingTeam`, `LastingTeamPlayer`; `RoleAssignment.scope_team_id`
  and `TEAM_MANAGER`; `Team.lasting_team`, `TeamMember.roles`; migrations
- [x] T002 Service `events/services/teams.py`: make / change team, add player (member or new card), roles (one
  holder for `one` roles), remove + undo, set manager; rights (`can_manage_team`); history
- [x] T003 API: team games (Admin), teams list / mine / create / detail / change / logo, players, manager; schema +
  client types
- [x] T004 Tests: a manager changes only their team (SC-002); a member who starts a team manages it; captain moves;
  removed player keeps the past; walk-in card made; privacy of the list
- [x] T005 Web: Workspace card and a My teams card on /me; `/work/teams`, `/work/teams/[id]` (details, squad cards, add player, roles, remove +
  Undo, manager); Settings → Team games; messages en + hi
- [x] T006 `just ci`; local run (phone, en + hi); PR, merge, deploy check

## Part B — entering a team (US2 entries) · branch `017-teams-and-team-managers-b`

- [x] T007 `EventCategory.squad_min`, `squad_max`, `playing`; entry from a lasting team copies the squad
- [x] T008 Checks: rights, squad size, age / gender warnings, one team per player per game per event (with the
  team's name); change the entry squad while entries are open
- [x] T009 Tests: two events use one team; 16th player refused at 15; second team refused; Organizer can manage the
  entry; past squad unchanged after a squad change
- [x] T010 Web: Enter my team / Enter a team; the entry's squad and warnings; group settings for squad limits
- [x] T011 `just ci`; local run; PR, merge, deploy check

## Part C — playing XI (US3) · branch `017-teams-and-team-managers-c`

- [x] T012 `MatchLineup`; API get / put; sync entity `lineup`; checks (from the entry squad, at most `playing`,
  captain and keeper among them)
- [x] T013 Tests: 11 of 14; 12th refused; offline edit synced exactly (SC-003); rights
- [x] T014 Web: Playing XI page `/work/lineup/[matchId]` (offline, Dexie), linked from the scorer screen and the
  team's entry; the public view comes with the scorecard (spec 018)
- [x] T015 `just ci`; local run; PR, merge, deploy check

## Part D — team page and moves (US4, US5) · branch `017-teams-and-team-managers-d`

- [x] T016 API public team: squad (names, photos, roles), events, results, medals
- [x] T017 Web `/teams/[slug]` with share; player leaves / joins; past squads shown for past events
- [x] T018 Tests: privacy (no phone, email, address, birth date); a moved player shows in the old team's past event
- [ ] T019 `just ci`; local run; PR, merge, deploy check

## Validation

- [ ] T020 `validation.md` (written, 2026-12-20); owner's checks: SC-001 (15-player squad and entry on a phone in under 5 minutes)
