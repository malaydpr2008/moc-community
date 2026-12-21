# Implementation Plan: Cricket ready for the event, with ball-by-ball live scoring

**Branch**: `028-cricket-ball-by-ball` (parts: `-b`, `-c`) | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

## Summary

Cricket becomes ball by ball. Each ball is a small record saved on the Scorer's phone and synced on its own; the
server and the phone work out the same innings, scorecard and result from the balls and write them into today's
`Match.score_payload`, so everything spec 018 built (public scorecard, points table, player figures, awards) keeps
working. Around it: the knockout can always move on (super over, or an Organizer's decision), names added to a squad
always become playable, the import warns about the sheet's known problems, and the match page updates by itself.

| Part | Stories | What goes live | Ready by |
|---|---|---|---|
| A | US2, US4 (decision), problems 1, 3, 5-9 | Knockout always moves on; names become cards; XI may be incomplete; import warnings | 24 Dec |
| B | US1, US4 (super over) | Ball-by-ball scoring screen, undo, change a ball, card from balls, super over | 28 Dec |
| C | US3, US5 | Live match page, banner and hub from balls; printable scoresheet; rehearsal | 30 Dec |

Each part is its own pull request and goes live only on the owner's yes. The dates assume a yes on 22 December and
the home server up for each deploy.

## What can be built and tested before 1 January, and what waits

**Before the event (Parts A, B, C)**: everything in the spec. It reuses what exists: the outbox and sync engine
(constitution I), the one-Scorer lock, the playing XI, the scorecard checks, the live feed's version string, guest
cards. The new part is the ball record, the scoring screen and the live panel.

**Tested before the event**: unit tests for the ball rules on both sides with one shared list of scripted matches;
sync tests (offline, reorder, undo after a gap, taken over); `just ci`; a phone check at 360 px in English and Hindi;
and one full rehearsal match on two phones with the network off for three overs (SC-005).

**Waits until after the event**:

- Making imported teams lasting teams (team pages, team managers) — problem 4.
- Ball-based figures beyond the scorecard: partnerships, dot balls, wagon wheel, over-by-over graph.
- Push alerts for wickets and milestones; written commentary.
- DLS or other automatic target revision (reduced overs and a typed target already work).
- Free hit, and any per-ball video or photo.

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
- **Who can score**: the existing Scorer role per game or event; no new role.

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
6. **Two-sports limit**: does cricket count toward it? [Already open as decision 5 in the readiness plan; until then the
   import will show the warning and staff can go past it.]

The sheet itself: put "Team Event" in the Category column, and get a contact name for the team that has only a phone
number, before importing.

## Constitution Check

| Principle | Status | How |
|---|---|---|
| I. Offline-first, audited sync | PASS | `CricketBall` is a synced entity with `version` and `field_updated_at`; balls save on the phone first; refused balls go to the conflict log with the reason. |
| II. Privacy, scoped roles | PASS | Live endpoint and pages show names, photos and cricket numbers only; only the match's Scorer or the event's Organizers write balls. |
| III. Template-driven | PASS | Overs, players per side, wide and no-ball runs, free hit are group or module settings; no fixed team or place names. |
| IV. Web + phone | PASS | Scoring screen made for one thumb at 360 px; the live page stacks on phones and sits side by side on computers. |
| V. Bilingual, inclusive | PASS | All labels en + hi; plain cricket words in Hindi (रन, विकेट, ओवर, वाइड, नो-बॉल, बाई, लेग-बाई). |
| VI. Typed API | PASS | New endpoints in the OpenAPI schema, client types regenerated. |

## Files

**API** (`apps/api/events`)

- `models.py`: `CricketBall`; migration `0028_cricket_balls`
- `services/balls.py` (new): rules, replay into the scorecard and `live` block, sequence checks
- `services/balls_sync.py` (new): `CricketBallSyncHandler`; registered in `sync_engine/handlers.py`
- `services/innings.py`: up to 4 innings (super over); `decided_by` / `decided_reason`
- `services/templates.py`: a knockout match may finish with an Organizer's decision
- `services/lineups.py`: XI may grow during the match; limit from `playing` or players per team
- `views.py`, `services/intake.py`, `services/registration_excel.py`: names become cards; import warnings
- `views.py` / `urls.py`: `GET matches/<id>/live/`; `services/live.py`: banner and hub from the `live` block
- `tests/test_balls.py`, `tests/test_balls_sync.py`, `tests/fixtures/cricket_scripts.json` (shared with the web)

**Web** (`apps/web/src`)

- `lib/balls.ts` + `lib/balls.test.ts` (same scripted matches)
- `lib/offline/db.ts`, `lib/offline/sync-client.ts`: `CricketBall` table and outbox entity
- `app/[locale]/work/score/[matchId]/balls/page.tsx` (new): the scoring screen; linked from the Scorer panel
- `app/[locale]/work/lineup/[matchId]/page.tsx`: add a player by name; XI may be incomplete
- `app/[locale]/events/[slug]/matches/[matchId]/`: live panel with polling
- `components/domain/event-site/live-cricket-banner.tsx`: score from the `live` block
- `app/[locale]/work/scoresheet/[matchId]/page.tsx` (new): printable paper scoresheet
- `messages/en.json`, `messages/hi.json`

**Docs**: `docs/00-vision.md` and `docs/03-games-and-events-modules.md` (ball-by-ball now in scope for cricket),
`docs/runbooks/cricket-scoring.md` (new: before the event, at the toss, during play, if the server is down).

## Risks

- **Time**: ten days, with deploys on the owner's yes and a home server that drops offline. Part A is small and goes
  first; if Part B slips, the fallback is today's quick totals plus the paper sheet, and the event still runs.
- **The scoring screen is new**: the rehearsal match (SC-005) is the test that matters; it needs two people and an hour
  on 30 or 31 December.
- **Sheet quality**: spellings and namesakes; the import preview shows them, but someone has to decide each one.
