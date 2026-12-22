# Implementation Plan: Cricket ready for the event, with ball-by-ball live scoring and printable cricket sheets

**Branch**: `031-cricket-ball-by-ball` (parts: `-b`, `-c`, `-d`) | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

## Summary

Cricket becomes ball by ball. Each ball is a small record saved on the Scorer's phone and synced on its own; the
server and the phone work out the same innings, scorecard and result from the balls and write them into today's
`Match.score_payload`, so everything spec 018 built (public scorecard, points table, player figures, awards) keeps
working. Around it: the knockout can always move on (super over, or an Organizer's decision), names added to a squad
always become playable, the import warns about the sheet's known problems, the match page updates by itself, and the
cricket paper set prints from spec 030's Paperwork Pack.

| Part | Stories | What goes live | Ready by |
|---|---|---|---|
| A | US2, US4 (decision), problems 1, 3, 5-9 | Knockout always moves on; names become cards; XI may start short; import warnings | 24 Dec |
| B | US1, US4 (super over) | Ball-by-ball scoring screen, undo, change a ball, card from balls, super over | 28 Dec |
| C | US5 | Cricket sheets in the Paperwork Pack: fixtures, team sheets, innings scoresheets, super over, squad form | 29 Dec |
| D | US3, SC-005 | Live match page, banner and hub from balls; runbook; rehearsal match | 30 Dec |

Each part is its own pull request and goes live only on the owner's yes. The dates assume a yes on 22 December, the
build order below, and the home server up for each deploy.

## Changes on 2026-12-22 (team registration first, a trial on 23 December, per-team fee)

| Part | What | State |
|---|---|---|
| 0 | Import into the game's only team group; two-team and short-team warnings; "make team pages" for imported teams; "add player" on an entered team | Built |
| B (first cut) | Ball-by-ball screen, balls saved in the match's score, card and result worked out on phone and server | Built |
| E | One fee per team entry, one receipt from the team | Built, now an option that is off (fee is per player, spec 032) |
| A rest, C, D | Knockout decision and super over, cricket sheets, live view | As before |

Decisions changed:

- **Where the balls live (changes "One record per ball")**: for the trial the balls are a list in the match's
  `score_payload` (`balls`, `ball_setup`), saved through the existing match outbox. Reason: no new model, sync
  handler or offline store in one day, and the one-Scorer hold already stops two phones writing at once. A new ball
  save replaces a save still waiting for the same match (`coalesce_key` on the outbox item), so a long offline spell
  sends one save, not one per ball, and logs no conflicts. The server cleans the list (`services/balls.py`), works out
  the innings from it and checks them with the spec 018 checks, so a wrong phone can't save a card that doesn't add
  up. Cost: a 10-over match is about 30 KB in the match's score, sent with match lists; Part D's live endpoint and a
  slimmer list reply fix that. Moving to one `CricketBall` row per ball stays possible later: the ball shape is
  the same.
- **Undo** removes the last ball from the list; the match's history keeps every saved version.
- **Shared scripted matches**: `apps/api/events/tests/fixtures/cricket_scripts.json`, counted by hand, replayed by
  `tests/test_balls.py` and web `lib/balls.test.ts`.
- **Imported teams become team pages** (was "waits until after the event", problem 4): one Organizer action per
  group, `link_imported_teams` in `services/team_entries.py`; it reuses a team page of the same name in the chosen team
  game, turns name-only players into guest cards, and gives the entry's captain the game's captain role. Adding a
  player later is `add_entry_player`: the same squad, clash and cap checks as entering a team.
- **Decision 7 changed later the same day: the fee is per player** (spec 032). What follows describes the option that
  was built and is now off by default. **One fee per team (Part E)**: a new billing basis `PER_TEAM` next to `PER_ACTIVITY` and `PER_ENTRY`
  (activity override or event default). One payable unit per team entry, owed by the team's payer (the entry's captain,
  else its first player with a card); the `EntryPaymentStatus` row is the payer's with `registration` set, so the
  model needs no new field, only the new choice (migration: next free number). Other team members show "paid with the
  team" and owe 0 for that game. Touch points: `_payable_unit_key`, `resolve_entry_payment_display`,
  `compute_member_fee_summary`, `compute_expected_receipt_fee`, `_shares_of_entry` (a team receipt covers the
  team), the fee register and reconciliation (one line per team), `participant_sheet.py`, `draws.py` and
  `entry_moves.py` where they test for `PER_ENTRY`. Volleyball and any team game use the same basis.
- **One team pipeline for every team game**: registration, team page, squad, XI and team fee know nothing about
  cricket. A team game adds only a scoring screen for its result style (`CRICKET_INNINGS` now; sets and points for
  volleyball next), linked from the scorer panel by `template_type`.

## How specs 028, 029 and 030 changed this plan

- **Printable sheets moved into spec 030.** The earlier draft had one cricket print page of its own. Now the cricket
  sheets are documents in 030's Print Paperwork Pack (same hub, same A4 print layout, same EN / HI / EN + HI switch,
  same zero-private-data rule and the same who-can-print rules), and they replace 030's single summary cricket card.
  There are five sheets instead of one (spec US5), and they got their own part (C).
- **Fees**: 028 tracks fees per player per game, so players added to a squad late or at the ground need fee lines too
  (FR-012). Whether cricket is per player or per team is a new owner decision (7).
- **Two-sports limit**: 028's "Counts toward participation cap" flag turns decision 6 into a setting, once 028 is built.
- **Squad deadline**: 028's per-activity closing date lets cricket squads stay open after other games close; until 028
  is built, Organizers keep adding players (they are not bound by the closing date).
- **Lists and receipts**: 028's verification list and check-in sheet, and 029's receipt picker, must show each team's
  players under the team (FR-013). This is a small addition to those specs' screens, done in whichever spec is built
  second.
- **Numbering**: this is spec 031. Its migration and offline-store version are named when it is built (next section).
- **Event-day fallback**: 030's power-cut plan (print everything, score on paper, type in later) now covers cricket too;
  ball-by-ball on the phone still works offline, so paper is for a dead phone or no phone.

## Build order

Specs 028, 029 and 030 are not built yet (76 open tasks between them), and the event is on 2 January. Not everything
fits. The order that gets cricket ready first:

1. 031 Part A (24 Dec)
2. 031 Part B (28 Dec)
3. 030 US1, the Paperwork Pack hub and its shared print layout, with 031 Part C on top (29 Dec)
4. 031 Part D (30 Dec), then the rehearsal match (30 or 31 Dec)
5. 028 and 029 in the order the owner chooses; FR-012 and FR-013 go with whichever lands second

Migrations: specs 028-030 name `0028`-`0030`. Whichever spec is built first takes the next free number on `main`, and
the others are renamed when they are built; this changes no data. The same goes for the offline store version
(`db.ts`, today 6). If 030's hub can't be built before 29 December, the cricket sheets ship with 030's shared print
layout on a cricket-only page, and move into the hub when it lands.

## What can be built and tested before 1 January, and what waits

**Before the event (Parts A-D)**: everything in the spec except FR-012 and FR-013 if 028 and 029 aren't built by then.
It reuses what exists: the outbox and sync engine (constitution I), the one-Scorer lock, the playing XI, the scorecard
checks, the live feed's version string, guest cards, and 030's print layout.

**Tested before the event**: unit tests for the ball rules on both sides with one shared list of scripted matches;
sync tests (offline, reorder, undo after a gap, taken over); privacy tests on every cricket sheet; `just ci`; a phone
check at 360 px in English and Hindi; a print check of each sheet on A4; one full rehearsal match on two phones with
the network off for three overs (SC-005), with one innings also kept on paper and typed in (SC-006).

**Waits until after the event**:

- Making imported teams lasting teams (team pages, team managers) — problem 4.
- Ball-based figures beyond the scorecard: partnerships, dot balls, wagon wheel, over-by-over graph.
- Push alerts for wickets and milestones; written commentary.
- DLS or other automatic target revision (reduced overs and a typed target already work).
- Free hit, and any per-ball video or photo.
- A per-team fee option in spec 028, if the owner wants it later.

## Decisions (proposed)

- **One record per ball, not one big list.** A new `CricketBall` row per delivery, synced as its own entity. On a poor
  network each ball is a few hundred bytes, the outbox can send many at once, and two balls never overwrite each other
  the way one big JSON field would (field-level last-write-wins).
- **The phone's id and sequence are the truth.** The phone gives each ball a UUID and a per-innings sequence number;
  the server orders by sequence, ignores a ball it already has (same UUID), and refuses a ball that would leave a gap
  or comes from a phone that is no longer the Scorer.
- **Undo and change don't delete.** Undo marks the ball void; changing a ball voids it and adds the corrected one with
  the same sequence. History stays for the conflict log.
- **Striker and non-striker are stored on every ball.** The site suggests them (odd runs, end of over), but what the
  Scorer saw is recorded, so a manual swap or a retirement never confuses the card.
- **The card is made from the balls.** `services/balls.py` (server) and `lib/balls.ts` (phone) replay the balls into the
  spec 018 shape (`mode: "FULL"`, batting, bowling, extras, fall of wickets, totals) plus a `live` block. Both run the
  same scripted test matches from one JSON file in the repo, so they can't drift. Once a match has balls, the
  hand-filled card is read-only for it, unless the Organizer switches the match to "finish on paper" (US5).
- **Super over**: innings 3 and 4, one over each, two wickets end it; not counted in player figures (spec 018 edge case).
- **Organizer's decision**: `decided_by` (`SUPER_OVER`, `BOWL_OUT`, `TOSS`, `ORGANIZER`) and `decided_reason` on the
  payload let an Organizer finish a tied or unfinished knockout match with a winner; the result line says why.
- **Names become cards.** Every "add a player by name" (Organizer edit of an entry, the XI screen at the ground) makes a
  guest card through the existing guest path (spec 010), offline too. Existing name-only team players get cards by a
  data migration (the live site has none in cricket yet).
- **Players per side.** The group's `playing` (or the game's players per team, 11) is the upper limit; the XI may be
  smaller at the start and grow.
- **Live view**: a small public endpoint `GET /matches/<id>/live/?v=<version>` returns the score and `live` block, or
  "unchanged". The match page polls it every 12 seconds while live and the page is visible; the event banner and hub
  read the same data from the existing live feed.
- **Cricket sheets are spec 030 documents.** A `cricket` document group in 030's `PaperworkDocTypeEnum` with five
  kinds (`fixtures`, `team_sheet`, `innings`, `super_over`, `squad_form`); data comes from 030's
  `paperwork-pack` endpoint (names and village only, overs from the match or module setting); components sit in
  030's `components/domain/events/paperwork/` folder. The over grid has 6 boxes per over plus 3 spare for extras, and
  as many over rows as the match's overs.
- **Who can score and print**: the existing Scorer role per game or event; Organizers; no new role.

## Owner decisions needed (short; suggested answer in brackets)

1. **Ties**: super over, then if still level the Organizer decides? [Yes: one super over, then a bowl-out or toss
   recorded by the Organizer.]
2. **Overs and grounds**: how many grounds, and how many overs per side? [With one ground: 6 overs a side until the
   semi-finals, 10 for semi-finals and final. That is about 14 hours of cricket, 7 a day. Two grounds would allow
   10 overs throughout.]
3. **Squads**: up to 15 per team, 11 play, and new players may be added until the team's first match starts? [Yes.]
4. **Short teams**: may a team play with fewer than 11 (say at least 8)? [Yes, all out when one batter is left.]
5. **Scorers**: who scores? [Two people with the Scorer role for cricket who take turns, plus one person keeping a
   paper sheet as backup.]
6. **Two-sports limit**: does cricket count toward it? [Untick "Counts toward participation cap" for cricket once 028
   is built; until then staff can go past the limit at import.]
7. **Cricket fee**: per player, like other games, or once per team? **Answered 2026-12-22: per player, 100 rupees,
   cash at the venue** (first answered per team; changed the same day, spec 032).
8. **Build order**: cricket first, then the Paperwork Pack, then fees and receipts? [Yes, as in "Build order".]

The sheet itself: put "Team Event" in the Category column, and get a contact name for the team that has only a phone
number, before importing.

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Offline-first, audited sync | PASS | `CricketBall` is a synced entity with `version` and `field_updated_at`; balls save on the phone first; refused balls go to the conflict log with the reason. |
| II. Privacy, scoped roles | PASS | Live endpoint, pages and every cricket sheet show names, village and cricket numbers only; only the match's Scorer or the event's Organizers write balls; printing follows 030's scoped rules. |
| III. Template-driven | PASS | Overs, players per side, squad maximum, wide and no-ball runs, free hit are group or module settings; sheets size themselves from them; no fixed team or place names. |
| IV. Web + phone | PASS | Scoring screen made for one thumb at 360 px; the live page stacks on phones and sits side by side on computers; sheets print on A4 portrait. |
| V. Bilingual, inclusive | PASS | All labels and sheets en + hi; plain cricket words in Hindi (रन, विकेट, ओवर, वाइड, नो-बॉल, बाई, लेग-बाई). |
| VI. Typed API, isolated | PASS | New endpoints in the OpenAPI schema, client types regenerated; printing is the browser's (no PDF server), as in 030. |

## Files

**API** (`apps/api/events`)

- `models.py`: `CricketBall`; migration (next free number at build time)
- `services/balls.py` (new): rules, replay into the scorecard and `live` block, sequence checks
- `services/balls_sync.py` (new): `CricketBallSyncHandler`; registered in `sync_engine/handlers.py`
- `services/innings.py`: up to 4 innings (super over); `decided_by` / `decided_reason`
- `services/templates.py`: a knockout match may finish with an Organizer's decision
- `services/lineups.py`: XI may grow during the match; limit from `playing` or players per team
- `views.py`, `services/intake.py`, `services/registration_excel.py`: names become cards; import warnings
- `views.py` / `urls.py`: `GET matches/<id>/live/`; `services/live.py`: banner and hub from the `live` block
- `services/paperwork.py` and `serializers_paperwork.py` (spec 030): the `cricket` documents' data
- `tests/test_balls.py`, `tests/test_balls_sync.py`, `tests/test_cricket_paperwork.py`,
  `tests/fixtures/cricket_scripts.json` (shared with the web)

**Web** (`apps/web/src`)

- `lib/balls.ts` + `lib/balls.test.ts` (same scripted matches)
- `lib/offline/db.ts`, `lib/offline/sync-client.ts`: `CricketBall` table and outbox entity
- `app/[locale]/work/score/[matchId]/balls/page.tsx` (new): the scoring screen; linked from the Scorer panel
- `app/[locale]/work/lineup/[matchId]/page.tsx`: add a player by name; XI may be incomplete
- `app/[locale]/events/[slug]/matches/[matchId]/`: live panel with polling
- `components/domain/event-site/live-cricket-banner.tsx`: score from the `live` block
- `components/domain/events/paperwork/` (spec 030 folder): `cricket-fixtures-sheet.tsx`, `cricket-team-sheet.tsx`,
  `cricket-innings-sheet.tsx` (also the super over), `cricket-squad-form.tsx`; `paperwork-pack-hub.tsx` lists them
- `messages/en.json`, `messages/hi.json`

**Docs**: `docs/00-vision.md` and `docs/03-games-and-events-modules.md` (ball-by-ball now in scope for cricket),
`docs/runbooks/cricket-scoring.md` (new: before the event, at the toss, during play, if the server is down, typing in
from paper); spec 030 `plan.md` / `contracts/api-and-ui.md` get a line pointing cricket sheets here.

## Risks

- **Time**: ten days for cricket plus three unbuilt specs, with deploys on the owner's yes and a home server that drops
  offline. Part A is small and goes first. If Part B slips, the fallback is today's quick totals plus the paper sheets,
  and the event still runs; that makes Part C the most important part after A.
- **The scoring screen is new**: the rehearsal match (SC-005) is the test that matters; it needs two people and an hour
  on 30 or 31 December.
- **Printing**: browsers differ on page breaks; the print check uses the browser the organisers will print from.
- **Sheet quality**: spellings and namesakes; the import preview shows them, but someone has to decide each one.
