# Tasks: Cricket ready for the event, with ball-by-ball live scoring and printable cricket sheets

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Nothing here is built yet. Each part starts on the owner's yes and goes live only after its PR is merged on the
owner's yes. Build order: plan, "Build order".

## Part A — the event can run · branch `031-cricket-ball-by-ball` · ready by 24 Dec

- [ ] T001 Knockout: `decided_by` / `decided_reason` in the cricket payload; `templates.py` lets an Organizer finish a
  tied or unfinished knockout match with a winner; result line says why; the winner moves on
- [ ] T002 Names become cards: Organizer "add player by name" on any team entry (`views.py` registration edit,
  `intake.py`) makes a guest card (spec 010), never a bare `guest_name`; data migration for any existing name-only
  team players
- [ ] T003 Playing XI: may start with fewer players and grow; limit from the group's `playing`, else the module's
  `players_per_team`; add a player by name from the XI screen (card made, added to the entry squad, offline)
- [ ] T004 Import preview: warn about one person in two teams of the same group; info line for teams with fewer than the
  players per side; plain message for a team row with no player name
- [ ] T005 Tests: tied semi-final decided by the Organizer reaches the final; name added at the ground is pickable and
  synced; XI of 7 then 11; 12th refused; the two import warnings
- [ ] T006 Web: decision sheet on the Scorer panel (Organizers only); "Add player" on the XI page and the entry editor;
  en + hi; `just ci`; PR

## Part B — ball by ball · branch `031-cricket-ball-by-ball-b` · ready by 28 Dec

- [ ] T007 `CricketBall` model + migration (next free number); `services/balls.py`: legal balls, overs, strike change,
  extras, every way out, retired hurt coming back, a bowler finishing another's over, all out with a short side,
  target and chase end, super over (innings 3 and 4), replay into the spec 018 card and the `live` block
- [ ] T008 `CricketBallSyncHandler`: only the current Scorer; same UUID ignored; gaps refused; void and change by
  sequence; refused balls to the conflict log; `Match.score_payload` rebuilt and `version` bumped after each batch
- [ ] T009 Shared scripted matches `tests/fixtures/cricket_scripts.json`; `tests/test_balls.py` (SC-002) and
  `tests/test_balls_sync.py` (offline, out of order, undo after a gap, taken over; SC-003)
- [ ] T010 Web `lib/balls.ts` (same rules, same scripts in `lib/balls.test.ts`); Dexie table + outbox entity (next free
  store version)
- [ ] T011 Scoring screen `/work/score/[matchId]/balls`: toss, openers and bowler, run buttons, extras with runs,
  wicket sheet, new batter and next bowler pickers (with "add by name"), swap strike, Undo, ball list with change,
  innings break with target, super over; works offline; en + hi; one thumb at 360 px
- [ ] T012 Scorer panel links "Score ball by ball"; hand-filled card read-only once balls exist, unless "finish on
  paper"; `just ci`; PR

## Part C — printable cricket sheets (spec 030 Paperwork Pack) · branch `031-cricket-ball-by-ball-c` · ready by 29 Dec

Needs spec 030's hub and shared A4 print layout (030 T006 and the `paperwork-pack` endpoint). If they are not in
`main` yet, build the shared print layout and a cricket-only print page first, and move the sheets into the hub when
it lands.

- [ ] T013 API: `cricket` documents in `services/paperwork.py` / `serializers_paperwork.py`: fixtures (match no.,
  round, sides or BYE, ground, planned time, overs), per-side squads (names EN/HI and village only), overs per side,
  squad maximum, blank counts; same scoped print rights as 030
- [ ] T014 Web sheets in `components/domain/events/paperwork/`: `cricket-fixtures-sheet.tsx`,
  `cricket-team-sheet.tsx` (XI ticks, batting order, captain and keeper marks, blank lines, toss, signature),
  `cricket-innings-sheet.tsx` (over grid sized to the overs, bowler per over, running totals, batting and bowling
  cards, extras, fall of wickets, target and needs, signatures; super over mode), `cricket-squad-form.tsx`; A4
  portrait, EN / HI / EN + HI, clean page breaks; filled or blank in any number
- [ ] T015 Hub: a Cricket section in `paperwork-pack-hub.tsx` (choose match or "all matches", sheets, language, blank
  counts); spec 030's summary cricket card replaced by these
- [ ] T016 Tests: zero private fields in the cricket documents (phone, birth date, age, father's or husband's name,
  notes, fees); print rights (Scorer of another game refused); sheet sizes for 6, 8 and 10 overs; `just ci`; PR

## Part D — live view, runbook and rehearsal · branch `031-cricket-ball-by-ball-d` · ready by 30 Dec

- [ ] T017 `GET /matches/<id>/live/?v=` (public: score, overs, run rate, target, need, batters, bowler, this over,
  recent balls) with an "unchanged" reply; live feed and banner read the `live` block
- [ ] T018 Match page live panel: polls every 12 s while live and visible, "last updated N minutes ago" when it can't
  reach the server, full card at the end
- [ ] T019 Runbook `docs/runbooks/cricket-scoring.md` (before the event, at the toss, during play, server down, typing
  in from paper); `docs/00-vision.md` and `docs/03-...` updated; pointer in spec 030
- [ ] T020 Tests (unchanged reply size, privacy of the live endpoint); `just ci`; PR

## With specs 028 and 029 (whichever is built second)

- [ ] T021 FR-012: players added to a cricket squad get spec 028 fee lines per the owner's choice (decision 7)
- [ ] T022 FR-013: 028's verification list and check-in sheet and 029's receipt picker list a team's players under
  the team name; tests

## Owner checks

- [ ] T023 Owner decisions 1-8 in [plan.md](plan.md) answered
- [ ] T024 Sheet fixed (Category "Team Event", a name for the phone-only team), imported, preview warnings decided
- [ ] T025 Cricket paper set printed and checked on A4 (SC-006)
- [ ] T026 SC-005 rehearsal: a full match on two phones, network off for 3 overs, nothing lost; one innings also on
  paper and typed in (30 or 31 Dec)
- [ ] T027 SC-001 on a cheap phone, in Hindi
