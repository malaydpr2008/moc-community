# Validation: bracket templates and the draw

**Releases**: Part A v2026.12.20-4 (PR #26), Part B v2026.12.20-5 (PR #27), Part C (PR #28, commit 5dcdc0c),
Part D (PR #29). Each part was merged only after its GitHub CI passed and deploys from green main.

## Checks

| Check | Result |
|---|---|
| `just ci` on each part (API tests, web unit tests, i18n parity, lint, types, build) | Pass (123 API tests after Part D) |
| GitHub CI on PRs #26–#29 (API, Web, Contract, Images) | Pass |
| Local run, Part A: 13 entries → 16 places with 3 BYEs, lots revealed one by one, lock → 15 matches, BYE winners moved on | Pass, English and Hindi |
| Local run, Part B: public bracket page on a phone and a computer; share preview image; print view | Pass; a 16-place print is one A4 page |
| Local run, Part C: 8 players in 2 groups by lots; group tables with the tie-break shown; **Move to the knockout** fills A1 v B2, B1 v A2 | Pass, English and Hindi |
| Local run, Part D: copy "Knockout", rename it "Knockout 8" with 8 places and "Grand Final / ग्रैंड फ़ाइनल" | Pass; saved as 5–8 entries, 8 places |
| Live, Part B: bracket page and preview image | 200; the image is a PNG |

## Success criteria

- **SC-001** (an Organizer places 16 players and locks the draw on a phone in under 3 minutes): waiting for the
  owner.
- **SC-002** (every starter template makes correct brackets for 2 to 64 entries): met by
  `test_every_starter_knockout_makes_a_correct_bracket_for_2_to_64_entries`. Both knockout starters are checked for
  every number of entries, including BYEs, links and round names. Group starters are covered by
  `test_draw_groups.py`.
- **SC-003** (a 32-place bracket prints on one A3 page; a 16-place bracket on one A4 page): A4 is checked locally.
  The A3 check on a real printer is waiting for the owner.

## User stories

- **US1–US3** (choose a shape, place by hand, seeding or lots, lock, swap later): Part A, tests in `test_draws.py`.
- **US4** (own templates): Part D. `test_renamed_final_shows_in_both_languages_and_running_draws_keep_theirs`.
- **US5** (public bracket, share, print): Part B.
- **Groups, then knockout**: Part C. 8 players in 2 groups make 12 group matches; the semi-finals get the right
  players; a tie on points is broken and shown.

## Owner's checks still to do

1. SC-001 on a phone, with a stopwatch.
2. SC-003: print a 32-place bracket on A3.
3. Draw lots in front of people and check that the reveal reads well on a projector or TV.

## Not covered

- Double elimination: not in this spec.
- The preview image shows only Latin text, because the image library cannot shape Hindi. Hindi names are left
  out of the image; the page itself shows them.
- Tie rules are those of today's league table: points, then score difference, then wins, then name. Head-to-head
  is not used.
