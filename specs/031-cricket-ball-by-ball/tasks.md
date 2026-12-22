# Tasks: Cricket ready for the event, with ball-by-ball live scoring and printable cricket sheets

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Each part goes live only after its PR is merged on the owner's yes. Build order since 2026-12-22: Part 0, then the
first cut of Part B (both for the trial on 23 December), then Part E, then the rest (plan, "Changes on
2026-12-22").

Checked against the code on 2026-12-22. The code is on `feat/spec-031-cricket-pipeline` (PR #57), not on `main` until
that PR is merged. A tick means built and its automated checks pass.

## Part 0 — register the teams, add players later · branch `feat/spec-031-cricket-pipeline` · for 23 Dec

- [x] T028 Import: team rows go into the game's only group of that kind when no group matches the building blocks
  (`matched_only_group` warning) — `services/registration_excel.py`; FR-014
- [x] T029 Import warnings: `player_in_two_teams` (both rows) and `team_short` (first row of the team, from the
  group's `playing` or the game's `players_per_team`); en + hi under `registrationExcel.warning`; FR-007, FR-014
- [x] T030 `link_imported_teams` and `add_entry_player` in `services/team_entries.py`; endpoints
  `POST categories/<id>/team-entry/link/` and `POST registrations/<id>/squad/add/`; `unlinked_entries` and
  `suggested_game_id` on the team-entry state; client types regenerated; FR-005, FR-015, FR-016
- [x] T031 Web team-entry page: "N teams have no team page" card with the team game picker; "Add player" by name on
  each entered team; en + hi
- [x] T032 Tests `tests/test_cricket_team_pipeline.py`: link (cards for names, captain role, same-name team page
  reused, twice changes nothing), Organizers only, added player is in the XI's squad, clash and duplicate refused,
  the import's group fallback and both warnings (made-up names)
- [x] T033 Tried on the owner's sheet on a throwaway copy (nothing kept, no names shown): 14 teams and 62 players into
  a plain "Team Event" group; 2 rows flagged as one name in two teams; 10 captain-only teams flagged as short

## Part B, first cut — ball by ball for the trial · same branch · for 23 Dec

- [x] T034 `services/balls.py`: clean the ball list (`balls`, `ball_setup` in `score_payload`), replay it into the
  spec 018 card and a `live` block (striker, non-striker, bowler, this over, target, need, balls left); legal balls,
  overs and maidens, strike change, wide / no-ball / bye / leg bye with runs, bowled, caught, lbw, run out (either
  batter), stumped, hit wicket, retired hurt who comes back, retired out, all out with a short side, chase end,
  innings ended by the Scorer; `services/innings.py` works the innings out from the balls before its checks
- [x] T035 Shared scripted matches `tests/fixtures/cricket_scripts.json` (counted by hand); `tests/test_balls.py`
  (scripts, refused balls, saved through the match: card, result, outsider refused, undo)
- [x] T036 Web `lib/balls.ts` (same rules) and `lib/balls.test.ts` (same scripts); `enqueueMatchBallsMutation`
  replaces a waiting ball save for the same match (`coalesce_key`, no Dexie version change)
- [x] T037 Scoring screen `/work/score/[matchId]/balls`: who bats first, openers and bowler, run pad 0-6, extras,
  wicket sheet (who is out, fielder, runs before a run out), retire, swap strike, change bowler, next batter and next
  bowler pickers, undo, end innings, innings break, finish match, one-Scorer hold and take over, works offline;
  en + hi; linked from the scorecard page, whose hand card is read-only once balls exist
- [ ] T038 Owner check on 23 Dec: a trial match on a phone (network off for an over), then the public match page
  and the scorecard show the same numbers
- [x] T039 Add a player by name from the XI page at the ground (today: on the team-entry page); show "players left
  to bat" when a side is short. Built 2026-12-22; works offline too since T003
- [x] T040 Slim match lists: leave `balls` out of match list replies (keep them in the match detail and the sync pull)

## Part E — one fee per team · built, now an option that is off

The owner changed the rule on 2026-12-22: 100 rupees per player, cash at the venue. Follow-up work is in
[spec 032's tasks](../032-registration-payment-readiness/tasks.md).

- [x] T041 `Festival.FeeBillingBasis.PER_TEAM` ("One fee per team entry") with migration (next free number); event
  default and activity override offer it; `ENUM_NAME_OVERRIDES` keeps the enum name
- [x] T042 Payable unit per team entry, owed by the payer (entry captain, else first player with a card):
  `_payable_unit_key`, `resolve_entry_payment_display` ("paid with the team" for the others, 0 due),
  `compute_member_fee_summary`, `compute_expected_receipt_fee`, `_shares_of_entry`
- [x] T043 One line per team in the fee register, reconciliation, check-in sheet and receipt picker (028/029), and in
  `participant_sheet.py`, `draws.py`, `entry_moves.py`; FR-013, FR-018
- [x] T044 Tests: a team of 11 owes one fee; one receipt from the captain verifies the whole team; a player added
  later owes nothing; moving the entry and voiding the receipt; private fields don't leak; `just ci`; PR

## Part A — the event can run · branch `031-cricket-ball-by-ball` · ready by 24 Dec

- [x] T001 Knockout: `decided_by` / `decided_reason` in the cricket payload; `templates.py` lets an Organizer finish a
  tied or unfinished knockout match with a winner; result line says why; the winner moves on
- [x] T002 Names become cards: Organizer "add player by name" on any team entry (`views.py` registration edit,
  `intake.py`) makes a guest card (spec 010), never a bare `guest_name`; data migration for any existing name-only
  team players
- [x] T003 Playing XI: may start with fewer players and grow; limit from the group's `playing`, else the module's
  `players_per_team`; add a player by name from the XI screen (card made, added to the entry squad, offline).
  Offline adding built 2026-12-22: outbox item `TeamEntryPlayer`, the phone gives the card its id
  (`lib/entry-players.ts`, `TeamEntryPlayerSyncHandler`); Organizers and the team's manager only (FR-016)
- [x] T004 Import preview: warn about one person in two teams of the same group; info line for teams with fewer than the
  players per side; plain message for a team row with no player name
- [x] T005 Tests: tied semi-final decided by the Organizer reaches the final; name added at the ground is pickable and
  synced; XI of 7 then 11; 12th refused; the two import warnings
  `test_a_tied_semi_final_decided_by_an_organizer_puts_the_winner_in_the_final`
- [x] T006 Web: decision sheet on the Scorer panel (Organizers only); "Add player" on the XI page and the entry editor;
  en + hi; `just ci`; PR

## Part B — ball by ball · branch `031-cricket-ball-by-ball-b` · ready by 28 Dec

- T007 **Replaced by T034, nothing left to build** (plan, 2026-12-22: balls stay a list in `score_payload`, no new
  model). Was: `CricketBall` model + migration (next free number); `services/balls.py`: legal balls, overs, strike change,
  extras, every way out, retired hurt coming back, a bowler finishing another's over, all out with a short side,
  target and chase end, super over (innings 3 and 4), replay into the spec 018 card and the `live` block
- T008 **Replaced by T036, nothing left to build**: the match save carries the whole list, refused while another Scorer
  holds the match (`scoring_taken_over`) or when a short copy is sent (`balls_left_out`). Was: `CricketBallSyncHandler`: only the current Scorer; same UUID ignored; gaps refused; void and change by
  sequence; refused balls to the conflict log; `Match.score_payload` rebuilt and `version` bumped after each batch
- [x] T009 Shared scripted matches `tests/fixtures/cricket_scripts.json`; `tests/test_balls.py` (SC-002) and
  `tests/test_balls_sync.py` (offline, out of order, undo after a gap, taken over; SC-003)
- [x] T010 Web `lib/balls.ts` (same rules, same scripts in `lib/balls.test.ts`); Dexie table + outbox entity (next free
  store version). The balls ride in the match record and its outbox entry, so no new table
- [x] T011 Scoring screen `/work/score/[matchId]/balls`: toss, openers and bowler, run buttons, extras with runs,
  wicket sheet, new batter and next bowler pickers (with "add by name"), swap strike, Undo, ball list with change,
  innings break with target, super over; works offline; en + hi; one thumb at 360 px. "Add by name" is on the XI
  page, not inside the pickers
  Toss winner and choice are asked before the first ball and shown on the match page
- [x] T012 Scorer panel links "Score ball by ball"; hand-filled card read-only once balls exist, unless "finish on
  paper"; `just ci`; PR

## Part C — printable cricket sheets (spec 030 Paperwork Pack) · branch `031-cricket-ball-by-ball-c` · ready by 29 Dec

Needs spec 030's hub and shared A4 print layout (030 T006 and the `paperwork-pack` endpoint). If they are not in
`main` yet, build the shared print layout and a cricket-only print page first, and move the sheets into the hub when
it lands.

- [x] T013 API: `cricket` documents in `services/paperwork.py` / `serializers_paperwork.py`: fixtures (match no.,
  round, sides or BYE, ground, planned time, overs), per-side squads (names EN/HI and village only), overs per side,
  squad maximum, blank counts; same scoped print rights as 030. Built as doc type `innings` (the no-fixed-names rule
  keeps game names out of code)
- [x] T014 Web sheets in `components/domain/events/paperwork/`: `cricket-fixtures-sheet.tsx`,
  `cricket-team-sheet.tsx` (XI ticks, batting order, captain and keeper marks, blank lines, toss, signature),
  `cricket-innings-sheet.tsx` (over grid sized to the overs, bowler per over, running totals, batting and bowling
  cards, extras, fall of wickets, target and needs, signatures; super over mode), `cricket-squad-form.tsx`; A4
  portrait, EN / HI / EN + HI, clean page breaks; filled or blank in any number. Built as one file,
  `innings-game-sheets.tsx`, with sizes in `lib/events/innings-sheet.ts`
- [x] T015 Hub: a Cricket section in `paperwork-pack-hub.tsx` (choose match or "all matches", sheets, language, blank
  counts); spec 030's summary cricket card replaced by these
  One match can be chosen on the "innings" document type
- [x] T016 Tests: zero private fields in the cricket documents (phone, birth date, age, father's or husband's name,
  notes, fees); print rights (Scorer of another game refused); sheet sizes for 6, 8 and 10 overs; `just ci`; PR

## Part D — live view, runbook and rehearsal · branch `031-cricket-ball-by-ball-d` · ready by 30 Dec

- [x] T017 `GET /matches/<id>/live/?v=` (public: score, overs, run rate, target, need, batters, bowler, this over,
  recent balls) with an "unchanged" reply; live feed and banner read the `live` block
- [x] T018 Match page live panel: polls every 12 s while live and visible, "last updated N minutes ago" when it can't
  reach the server, full card at the end
- [x] T019 Runbook `docs/runbooks/cricket-scoring.md` (before the event, at the toss, during play, server down, typing
  in from paper); `docs/00-vision.md` and `docs/03-...` updated; pointer in spec 030
- [x] T020 Tests (unchanged reply size, privacy of the live endpoint); `just ci`; PR

## With specs 028 and 029 (whichever is built second)

- [x] T021 FR-012: players added to a cricket squad get spec 028 fee lines per the owner's choice (decision 7:
  per team, so this is Part E)
- [x] T022 FR-013: 028's verification list and check-in sheet and 029's receipt picker list a team's players under
  the team name; tests

## Owner checks

- [ ] T023 Owner decisions 1-8 in [plan.md](plan.md) answered (7 answered on 2026-12-22: per player)
- [ ] T024 Sheet fixed (Category "Team Event", a name for the phone-only team), imported, preview warnings decided
- [ ] T025 Cricket paper set printed and checked on A4 (SC-006)
- [ ] T026 SC-005 rehearsal: a full match on two phones, network off for 3 overs, nothing lost; one innings also on
  paper and typed in (30 or 31 Dec)
- [ ] T027 SC-001 on a cheap phone, in Hindi
