# Implementation Plan: Cricket scorecards and cricket stats

**Branch**: `018-cricket-scorecards` (Part A), then `-b`, `-c`, `-d` | **Spec**: [spec.md](spec.md) | **Date**: 2026-12-20

## Summary

Cricket matches keep today's quick totals and gain a full scorecard per innings (batting, bowling, extras, fall of
wickets) stored in `Match.score_payload`, so offline entry and sync work as they do today. The result, the points
table (with net run rate), the public scorecard, player figures, leaders and awards are all worked out from it.

| Part | Stories | What |
|------|---------|------|
| A | US1, US2 (result), FR-006 | Scorecard entry and checks, result from the scorecard, reduced overs and target, one Scorer at a time |
| B | US2 | Points table: tied, no result, net run rate, tie order |
| C | US3 | Public scorecard on the match page, Share |
| D | US4, US5 | Player cricket figures, leaders, tournament awards |

## Decisions

- **Where the scorecard lives**: inside `Match.score_payload` (`mode`, and per innings `batting`, `bowling`,
  `extras`, `fall_of_wickets`; plus `reduced_overs`, `target`, `no_result`). No new tables for the record; it syncs
  with today's field-level rules and works offline (FR-006).
- **Quick result** stays (`mode: "QUICK"`, the default for old matches): counts for results, not player figures.
- **Players** come from the match lineup (spec 017). A full scorecard needs both lineups; batters from the batting
  side, bowlers and fielders from the other side. A substitute fielder may be written as a name.
- **Checks before saving** (shown in plain words, the same on the phone and the server): batting runs + extras =
  innings total; batters out = innings wickets; wickets by bowlers ≤ wickets that count for bowlers (not run out,
  retired or "obstructing"); overs within the limit (reduced overs when set); a player once per card.
- **Totals**: the Scorer types the innings total as today; the card is checked against it. When the total is empty,
  the card's sum is used.
- **One Scorer at a time**: `Match.scoring_by` / `scoring_at`. Opening the scorecard takes the match; another Scorer
  sees who has it and may take it over (asked first). A hold older than 30 minutes is free. Offline saves are not
  blocked (the sync's field rules decide).
- **Stats** (Part D) are computed from full scorecards when asked (small numbers of matches); a cache can come later.

## Data

- `Match.scoring_by` (FK member, null), `Match.scoring_at` (datetime, null) — Part A.
- `EventAward` (Part D): festival, title (en/hi), member or team (registration), note, published, order.

### score_payload (cricket)

```
mode: "QUICK" | "FULL"
toss_winner, toss_decision, result_text, player_of_the_match_member_id, top_performers   (as today)
reduced_overs: int | null      target: int | null      no_result: bool
innings: [{
  side: "A"|"B", runs, wickets, overs,                                   (as today)
  batting: [{member_id | name, runs, balls, fours, sixes, how_out, fielder_id | fielder_name, bowler_id}],
  bowling: [{member_id, overs, maidens, runs, wickets, wides, no_balls}],
  extras: {byes, leg_byes, wides, no_balls, penalties},
  fall_of_wickets: [{score, over, batter_id}]
}]
```

`how_out`: `not_out`, `bowled`, `caught`, `lbw`, `run_out`, `stumped`, `hit_wicket`, `retired_hurt`, `retired_out`,
`did_not_bat`. Wickets for the bowler: bowled, caught, lbw, stumped, hit wicket.

## Design

### Part A — scorecard entry

- `events/services/innings.py` (not `cricket.py`: the spec 011 name check): `clean_innings_card()`, `check_innings()` (the problems, as codes with numbers),
  `derive_result()` (runs / wickets margin, tie, no result, target). `templates.validate_and_normalize_score_payload`
  calls it for `CRICKET_INNINGS`.
- API: the existing match PATCH saves it (400 with `problems` when a check fails); `POST matches/<id>/scoring/`
  (take or take over; `ok: false` with the holder's name when someone else has it) and `DELETE` (let go).
- Web: `/work/scorecard/<matchId>` (phone first): innings tabs; batting in lineup order (tap a batter to fill runs,
  balls, 4s, 6s, how out); bowlers added from the other side; extras; fall of wickets (optional); reduced overs and
  target; live checks in plain words (`lib/innings.ts`, same rules, tested); save online or offline through the
  existing match queue. The Scorer panel links to it for cricket.

### Part B — points table

- `standings.py` for cricket: tied and no-result columns, runs for and against with overs faced and bowled (all out
  counts the full overs), net run rate = runs for / overs faced − runs against / overs bowled; order points, net run
  rate, wins, name. Group tables (spec 012) show the reason.

### Part C — public scorecard

- The public match view shows both innings' cards (stacked on phones, side by side on computers), extras, fall of
  wickets, result, player of the match, Share with the teams and the result in the link preview.

### Part D — stats and awards

- `innings_stats` (figures, leaders) and leaders per event / season; figures on the member page
  (spec 016's player page when it comes); `/stats/innings` leaders with minimum balls for strike rate.
- `EventAward`: suggestions from the figures; the Organizer edits and publishes; shown on the event's Winners page.

## Constitution check

- I (no fixed names): the result style is the existing "Cricket innings" style; no team or person names in code.
- II (privacy): cards show names only.
- III (two languages, plain words): every screen in English and Hindi; checks in plain words.
- IV (phones): batting rows open one at a time; 48 px targets; no tables on phones (cards stack).
- V (offline): the scorecard is part of the score and syncs like it.

## Part A notes (built)

- Totals left empty are taken from the card (runs = batters + extras, wickets = outs, overs = bowlers' overs);
  a typed total is checked against the card, so it catches a scoreboard mismatch.
- Batters who did not bat and scored nothing are not saved; the page lists the lineup in batting order.
- Save is blocked while the phone shows problems; the server runs the same checks and answers 400
  `scorecard_problems` with the list.
- The quick score panel keeps a full card as it is and points to the scorecard page.
- The hold answers 200 with `ok: false` and the holder's name; the page asks before taking over.

## Part B notes (built)

- Rows gain `no_result`, `nrr` (null for other result styles or before any counted match), `overs_faced`,
  `overs_bowled`. A no-result match gives each side `points_no_result` (default 1) and does not count for NRR.
  A tie is the existing "drawn" count, shown as "T" for innings games.
- All out = the match lineup size − 1 (else players per team − 1); then the full overs (reduced overs if set)
  count. The phone mirrors this offline from its saved lineups.
- Innings tables order by points, NRR, wins, name; group tables give "ahead on net run rate" as the reason.
- The league table is cards on phones and a table from `sm` up.

## Part C notes (built)

- `GET matches/<id>/scorecard/` (public, hidden events 404): the match plus `players` (member id → name, both
  squads; names only) and the event title.
- `/events/<slug>/matches/<id>`: server-rendered, so the link preview carries "A vs B" and the result in the
  reader's language. Innings stack on phones and sit side by side from `lg`. Batting as rows (how out, runs and
  balls, 4s, 6s, strike rate), extras, did not bat, fall of wickets, bowling (wickets/runs, overs, maidens, economy).
- Linked from the activity's match list (innings games with a score) and from the scorecard entry page.

## Part D notes (built)

- `services/innings_stats.py` (not "cricket": the spec 011 name check): figures from completed matches with a
  full card in published events; a player in the lineup counts the match even without batting or bowling.
  Not out = not out or retired hurt; 50s/100s; best bowling = most wickets, then fewest runs; fielding from
  `fielder_id` on caught / stumped / run out (caught and bowled counts a catch).
- `GET innings-stats/?event=|year=` (public, names only, top 5 per board, strike rate needs 30 balls);
  `GET members/<id>/innings-figures/` (directory people or yourself, 204 when none).
- `EventAward` (migration 0019): title (en/hi), member or a written name, note (en/hi), published, order.
  `GET/POST festivals/<slug>/awards/` (everyone sees published; managers see all, suggestions and players);
  `PATCH/DELETE awards/<id>/`. Suggestions: player of the tournament (runs + 20 × wickets + 10 × dismissals),
  best batter (runs), best bowler (wickets, then economy), best fielder (dismissals).
- Web: `/stats/innings` (filters by year or event), figures on `/members/<id>` and `/me`, awards screen at
  `/work/events/<slug>/awards` (from the dashboard; remove asks first and offers Undo), published awards on the
  event's Winners page.
