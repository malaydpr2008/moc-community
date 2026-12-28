# Plan: 081 Solid scoring, simple results, clear papers and codes

For whoever checks, repairs or extends it. The [spec](spec.md) says what it does and why, [0034](../../docs/adr/0034-simple-results.md) why games that nobody counts end
with three taps.

## Scoring

The rules of the counted games exist twice: on the server, which decides, and on the web, so that the phone can show the next score at once. Both replay the same scripted
matches in `apps/api/events/tests/fixtures/`.

| Server (`events/services/`) | Web (`src/lib/`) | What |
|---|---|---|
| `rally.py` | `rally.ts` | Points one by one: sets, who serves, change of sides, breaks |
| `balls.py`, `innings.py` | `balls.ts`, `innings.ts` | Ball by ball, typed totals, the result line, net run rate |
| `final_score.py` | `final-score.ts` | Whether a typed score ends the match |
| `templates.py` | `events/templates.ts` | The gate for every score that is saved, and its summary |
| `standings.py` | | The table. Only the server works it out |

The pages for scorers are `work/score/[matchId]/points`, `…/balls`, `…/page.tsx` (typed) and `work/scorecard/[matchId]`. What they share is in `components/domain/scoring/`.

Who is ahead when sides are level on everything stands in `Draw.structure["lots"]`, one list for each group. `level_sides` in `draws.py` says whom to ask about, and
`put_ahead` takes the answer (`POST /categories/<id>/draw/ahead/`). `scoring/level-sides.tsx` asks, in Control and on the page of the draw.

### Decisions that are easy to break

- **A rule changes in both languages and in the fixtures**, in the same change.
- **`validate_and_normalize_score_payload` is the only gate.** Whatever is broken gets a `ValidationError` with a code that the phone can translate, never an error 500.
- **Whoever is ahead has not won.** While a match goes on, `winner_side` is empty until its rules say that it is decided. The draw marks the winner by this field.
- **A match keeps the serve rule that it began with** (`rally_setup`). The setting of the game counts only for the next matches.
- **A result line of the site is worked out again, words of a person stay.** `OWN_LINE` knows the lines that the site writes.
- **The order in a table is `ORDER` in `standings.py`.** `tie_break` names what decided. The web shows it and works nothing out.
- **`tie_break` "name" means: still level.** The rows need some order, so they stand by name, but nothing may be decided by it. `tablePlaces` in `lib/places.ts` gives them the
  same number, and `_league_spots` in `winners.py` the same place.
- **A choice of the organizers is bound to exactly those who were level** (`level` and `ahead` in `lots`). When a corrected result changes who is level, it no longer counts. It can
  be made again until the first match of the knockout begins.
- **Who plays comes from another phone.** The pages for balls, for the card and for the playing side wait up to three seconds for the newest state (`pullBriefly(NEWEST_MS)`),
  and `hooks/use-until-picked.ts` looks again while it is missing. After somebody took over a match, the match itself comes first, without this wait.
- **A late answer is an old answer.** The pages of the scorer ask for a match only through `newestMatch` (`offline/sync-client.ts`): if it was changed on this phone while the answer was
  on its way, the copy on the phone counts. A page sets the sides, the players and the match in one step. If the match came first, the page would take the players for missing, load
  a second time, and put the saved players back over what somebody has picked by then.
- **The first screen of a scorer.** `scoring/score-head.tsx` puts what is played beside "Back", and the names stand only on the buttons. The edge of the bottom menu is at 575 of
  640 pixels: before a line is added above the buttons, measure with names of two lines. A hint that appears after a tap stands below the buttons, so that they never move away
  under a finger.
- **The hold of a scorer is renewed** by each save and every ten minutes while the page is open. It ends 30 minutes after the last one.
- **One download at a time, and a save waits for it no longer than six seconds.** Scores are sent beside a running download (`offline/sync-client.ts`).

## Simple results

`events/services/places.py` is the one way to first, second and third place: `refusal` (who may, when), `enter`, `clear`, and `settle`, which ends or opens the game. The API is
`PUT` and `DELETE /categories/<id>/podium/`. `shown` holds the places that somebody saw when they began; the answer is `changed_meanwhile` if they are others now.

On the web `lib/places.ts` holds the rules for the taps and `scoring/places-list.tsx` the list. It stands on the page of the scorer, in Control, on the page of the game and on
"Winners" (`event-desk/winners.tsx`).

- The winners are kept for five seconds (`kept_winners`), because a crowd asks for them in the same moment. **Whatever changes a result calls `control_board.forget`.**
- Places entered before the first one is known are refused (`podium_no_first`). At most four share a place.
- Old remarks such as times stay. They are sent along and never shown for editing.
- The web no longer shows heats. The API still has them.

## Papers

```text
src/lib/events/
  papers.ts         which paper fits which game, which matches, what a code opens
  innings-sheet.ts, paper-kit.ts
                    the size of the sheets for scorers, the days of the schedule
  paper-words.ts    the words of a sheet in one language or in both
src/components/domain/events/papers/
  papers-page.tsx   the page: papers of the event, or of one game
  event-papers.tsx  entry form, late request, schedule, codes, winners
  game-papers.tsx   the ticks for one game, and its sheets in order
  print-frame.tsx   options, number of pages, preview, button
  paper-frame.tsx   one A4 sheet: head, box of the match, signatures, last line
  score-cards.tsx, point-sheet.tsx, innings-sheet.tsx, draw-sheet.tsx, schedule-sheet.tsx,
  list-sheets.tsx, winners-sheet.tsx, entry-form.tsx, code-sheets.tsx
```

One request brings all data: `GET /festivals/<slug>/paperwork-pack/` (`events/services/paperwork.py`). It asks the database once for all groups, also for the winners. The address
of the page holds what is ticked, so Back and a link work.

### Decisions that are easy to break

- **Only site admins** (`can_print_paperwork`). Links to the papers stand only where `manage` is allowed.
- **The browser prints.** Every sheet is A4 with an edge of 10 mm, and has the same width on screen and on paper.
- **The number on the button is counted by the browser.** It cuts columns by the same rules as pages, so `paper-preview.tsx` puts a long sheet into columns as high as a page
  for a moment. Do not work it out from the height: lines that stay together and repeated heads make it wrong.
- **One innings, and one match point by point with three sets, stay on one page**, in both languages too. `inningsLines` chooses the height of the lines. After a change of such a sheet,
  print it in both languages with long names.
- **A sheet that goes over one page repeats its head** by `thead`. `break-before-avoid` keeps signatures and the last line with the rest.
- **Printing waits** for the name and logo of the organization (`useHeadReady`) and for the pictures.
- **"Winner of match 3" comes from the server** (`side_a_from`), and the numbers of the matches are those in Control.
- **Codes are coarse.** The address is short, and a group has only the first eight signs of its id (`?group=`). `groupOfCode` reads it. Do not make it longer.
- **An address without a language gives every phone its own one.** Only a Hindi paper has `/hi/`.

## The page that a code opens

`event-site/game-now.tsx` stands right under the name of the game: what is on now with its score, and what is next today. It uses the live list and the board of the front page (`ofGame` in
`lib/events/board.ts`). The names of the draw, the table, the stage and the winners are in the language of the reader (`side_a_name_hi` and the like in the API, `sideIn` in `lib/draw.ts`).

## Tests

| File | What it holds |
|---|---|
| `test_solid_scoring.py` | Broken scores, winners only when somebody has won, typed totals, tables, the hold |
| `test_rally.py`, `rally.test.ts`, `balls.test.ts`, `innings.test.ts` | Scripted matches, the same for phone and server |
| `test_points_table.py` | The order of a table |
| `test_draw_groups.py` | Level on everything: who may say who is ahead, until when, and what a correction does |
| `test_places.py`, `places.test.ts` | Three taps, two people at once, who may and when, a crowd, private details, the same number for level sides |
| `test_paper_kit.py`, `papers.test.ts`, `paper-words.test.ts` | What a sheet says, which paper fits, codes, no question for each group |
| `test_names_in_both_languages.py`, `board.test.ts`, `draw.test.ts` | The page behind a code |
