# Implementation Plan: Teams and team managers

**Branch**: `017-teams-and-team-managers` (parts: `-b`, `-c`, `-d`) | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

## Summary

Teams that last across events, run by a **team manager**: squad, team roles, entering the team into an event group
(the squad is copied at entry), the playing XI for each match (offline too), and a public team page. Four parts,
each live when ready:

| Part | Stories | What goes live |
|---|---|---|
| A | US1, US2 (squad) | Team games with their team roles, lasting teams, squads, the team manager role, Workspace → Teams |
| B | US2 (entries) | Enter a team into a group: squad copied, squad size and age / gender checks, one team per player per game |
| C | US3 | Playing XI per match (players, captain, wicket-keeper, batting order, bench), offline for the Scorer |
| D | US4, US5 | Team page `/teams/<slug>`, players leaving and joining, past squads kept |

A and B before the event on 2–3 January 2027; C should too (cricket); D may follow.

## Decisions taken (owner may change)

- **Game before spec 011.** The activity library (011) comes after this spec, so a team's game is a small data
  record, **Team game** (name en/hi, its team roles, how many play, usual squad size), with Cricket as a starter
  (data migration, editable and deletable; no game names in code). When 011 lands, team games become the team
  settings of an activity.
- **Who makes teams.** Admins and Organizers make any team and choose its manager. A signed-in member may start a
  team and becomes its manager. Admins can hide a team.
- **Today's per-event teams** (`Team`, `TeamMember`) become the **entry squad**: they gain a link to the lasting
  team and team-role codes. Nothing is lost (FR-005); old entries simply have no lasting team.

## Technical Context

- Django + DRF (`apps/api`), Next.js + next-intl (`apps/web`), Dexie + the sync engine for offline lineups. No new
  dependencies.
- Roles: `RoleAssignment` gains `scope_team_id`; `TEAM_MANAGER` (constitution 2.1.0). A manager sees Workspace →
  My teams only.
- People: members and walk-in cards (spec 010 `create_guest_profile`); search through `members/`.
- History: `core/history.record()` for team, squad, manager, entry and lineup changes.
- Privacy: public team data is names, photos and team roles only (FR-006).

## Data

- **TeamGame** (new): `name`, `name_hi`, `roles` JSON (`[{code, en, hi, one}]`, `one` = only one player may hold
  it, e.g. captain), `playing` (11), `squad_max` (15), `active`, `display_order`.
  Starter: Cricket — Captain / कप्तान, Vice-captain / उप-कप्तान, Wicket-keeper / विकेटकीपर; 11; 15.
- **LastingTeam** (new): `game` (FK TeamGame), `name`, `name_hi`, `short_name`, `slug` (unique), `logo` (image),
  `colour`, `area`, `active`, `created_by`, timestamps, `version`.
- **LastingTeamPlayer** (new): `team`, `member` (MemberProfile: member or card), `roles` (codes), `joined_at`,
  `left_at` (null = in the squad). One open row per person per team.
- **RoleAssignment**: `scope_team_id` (UUID, null); role `TEAM_MANAGER`.
- **Team** (exists, = entry squad): gains `lasting_team` (FK, null, set null).
  **TeamMember** gains `roles` (codes). `role_label` stays for old rows.
- **EventCategory** gains `squad_min`, `squad_max`, `playing` (null = use the team game's).
- **MatchLineup** (new, Part C): `match`, `side` (A / B), `players` (ordered entry-squad member ids), `captain`,
  `keeper`, `bench`, `version`, `field_updated_at`; unique (match, side).

## Design

### Part A — teams and squads

- `GET /team-games/` (all signed in), `POST/PATCH/DELETE /team-games/{id}/` (Admin; delete refused if teams use it,
  then it is hidden).
- `GET /teams/?mine=1` (the teams I manage), `GET /teams/` (Organizers: all), `POST /teams/` (any signed-in member;
  a member becomes its manager), `GET/PATCH /teams/{id}/`, `POST /teams/{id}/logo/`.
- Squad: `POST /teams/{id}/players/` (`member_id`, or `name` for a walk-in card), `PATCH /teams/{id}/players/{pid}/`
  (roles), `DELETE` (sets `left_at`; Undo re-opens it). A role with `one` moves from the old holder.
- Manager: `PUT /teams/{id}/manager/` (Organizers; sets or clears the `TEAM_MANAGER` assignment).
- Who may change a team: its manager, global Admin / Organizer. Nobody else (SC-002).
- Web: Workspace card **Teams** (Organizers) / **My teams** (managers). `/work/teams` list + New team;
  `/work/teams/[id]` with name, short name, colour, logo, area, the squad (cards with photo and role chips), Add
  player (search members, or add a new person by name), manager. Admin: Settings → Team games.

### Part B — entering a team

- `POST /categories/{id}/registrations/` accepts `lasting_team_id`: makes the entry squad (`Team` + `TeamMember`
  rows copied from the open squad with roles) and the registration.
- Checks: entries open; the caller manages the team or the event; squad size between `squad_min` and `squad_max`;
  each player against the group's age and gender (warnings, not a stop); a player already in another team's entry
  of the same game in the same event → refused with that team's name.
- The entry squad can be changed while entries are open (add / remove from the lasting squad's players, roles), by
  the manager or the event's Organizers; the lasting squad is untouched.
- Web: the team group page offers **Enter my team** (managers) and **Enter a team** (Organizers, choose from
  teams of that game); the entry shows its squad and warnings.

### Part C — playing XI

- `GET/PUT /matches/{id}/lineups/{side}/` and a sync entity `lineup` (create/update, last-writer per field as for
  matches). Checks: players from that side's entry squad, at most `playing`, captain and keeper among them.
- Scorer screen: before the first ball, **Playing XI** for each side: tick players (counter "9 of 11"), captain,
  wicket-keeper, drag or up/down for batting order; offline in Dexie, synced later (SC-003).
- Public bracket / match: the XI under each side once the match starts.

### Part D — team page and moves

- `GET /teams/{slug}/public/`: logo, name, manager name, open squad (names, photos, roles), events played
  (entries), match results, medals (from `winners.py`). Page `/teams/[slug]`, share link.
- A player leaving gets `left_at`; joining another team is a new row. Past entry squads are copies, so past events
  still show them.

## Ease rules

- Plain words ("Team manager", "Squad", "Playing XI"), 48 px targets, cards (no tables on phones), ask before
  removing a player (with Undo), English and Hindi everywhere.

## Risks

- **Two teams for one player in one event** — checked when entering and when the entry squad changes.
- **Manager rights** — every team endpoint checks the team scope; permission tests for each (SC-002).
- **Offline lineups clashing** — one lineup row per side, versioned like matches; the newest edit per field wins,
  conflicts shown in Workspace → Conflicts as today.

## Part A notes (as built)

- Team managers do **not** get Workspace access (it would show buttons the API refuses); they reach
  `/work/teams` from the **My teams** card on their profile page. Organizers also have a Workspace card.
- `GET /teams/{id}/people/?q=` finds members **and** cards by name for people who run that team (names and
  photos only); the member directory leaves cards out.
- The roles screen refuses `TEAM_MANAGER`; managers are chosen on the team's page.

## Part B notes (as built)

- Own endpoints instead of the old entry form: `GET/POST /categories/{id}/team-entry/` (teams I can enter, each
  player with `misfit`, `other_team`, `in_entry`, `in_squad`) and `PUT /registrations/{id}/squad/`.
- "Same game in the same event" = another team entry in the same activity (module) of the event.
- Before spec 011 a group has no link to a team game, so every team I run is offered; teams whose game name
  matches the activity's name come first.
- Page `/work/teams/enter/[categoryId]`, linked from the organizer's group (Team / Doubles) and the public
  group's team form. Organizers set squad limits there.

## Part C notes (as built)

- Lineups travel only through the sync engine (entity `MatchLineup`), like scores; no separate REST write.
  `resolve_instance` finds the row by match and side, so two phones that both start an XI offline edit one row;
  each field (players, captain, keeper) is newest-edit-wins. Every payload carries `match_id` and `side`.
- Phones keep lineups in Dexie table `lineups` keyed `matchId:side` (db version 4).
- Registrations now carry `team_roles`, `lineup_size` and `lasting_team_id`; team members carry `roles`, so the
  page works with no internet.
- Who sees an XI in the pull: Scorers and above always; a team manager their own side; everyone once the match
  has started. There is no public match page yet, so the public XI comes with the cricket scorecard (spec 018).

## Part D notes (as built)

- `GET /teams/public/{slug}/` (anyone; hidden teams 404; only published events). Medals come from
  `category_podium` of each entry's group; each event lists the squad as it was then (the entry's copy).
- The manager's team page lists **Former players** with **Bring back**, and links to the public page.

