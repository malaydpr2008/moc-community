# Tasks: Bracket templates and placing players

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

## Part A — templates, the draw, lock (US1, US2, 3rd place) · branch `012-bracket-templates`

- [x] T001 Models: `BracketTemplate`, `Draw`; `Match.draw`, `stage`, `group_label`, `round_label_hi`; migration with
  the five starter templates
- [x] T002 Service `events/services/draws.py`: templates that fit (places, BYEs, matches, reason), slot checks, fill
  by seeding / lots (BYE positions, recorded order), lock (knockout tree, 3rd place, league, round names en/hi, BYE
  advance), unlock, swap after lock with history, quick
- [x] T003 3rd place: semi-final loser goes to the `THIRD` match; `winners.py` reads 3rd place from it; the final is
  the last-round match that is not `THIRD`
- [x] T004 API: draw templates, draw get / start / save (version) / fill / lock / unlock / swap / quick; serializers;
  schema + client types
- [x] T005 Tests: every starter template for 2–64 entries (SC-002); hand placements kept by fill; lots recorded; two
  BYEs never meet; lock / unlock rules; swap only unplayed; 3rd place and winners; rights; draft not public
- [x] T006 Web: `/work/draw/[categoryId]` (templates, slots, entry sheet, swap, clear, fill, lots animation, autosave,
  Undo, lock, unlock, locked swaps); slot helpers + tests
- [x] T007 Web: group page buttons "Make the draw" and "Fill all by seeding and lock"; messages en + hi
- [x] T008 `just ci`; local run (phone size, en + hi); PR, merge, deploy check

## Part B — show and share (US5) · branch `012-bracket-templates-b`

- [x] T009 Public trees: round names in the reader's language, the 3rd-place match
- [x] T010 `/events/[slug]/bracket/[categoryId]` with a preview image (`opengraph-image.tsx`) and Share
- [x] T011 Print view: 16 places on A4, 32 on A3 (SC-003)
- [x] T012 `just ci`; local run; PR, merge, deploy check

## Part C — groups, then knockout (US3) · branch `012-bracket-templates-c`

- [x] T013 `Format.GROUPS_KNOCKOUT`; group placement (hand, snake seeding, lots); lock: group leagues + knockout
  skeleton with labels
- [x] T014 Group tables (activity tie rules); **Move to the knockout** with confirm, by crossover; tests (8 players in
  2 groups: 12 matches, right semi-finals, tie broken and shown)
- [x] T015 Web: groups in the draw editor; group tables on the public page and in Workspace; messages
- [x] T016 `just ci`; local run; PR, merge, deploy check

## Part D — own templates (US4) · branch `012-bracket-templates-d`

- [x] T017 API: template list / copy / edit / hide (Admin); starters only copyable; tests (renamed final shows in both
  languages)
- [x] T018 Web: `/work/brackets` (list, copy, edit form with round names en/hi); messages
- [x] T019 `just ci`; local run; PR, merge, deploy check

## Part E — owner's changes · branch `012-bracket-templates-e`

- [x] T021 Knockout places waiting for group results show the group and place in words ("Group A · 1st place" /
  "समूह A · पहला स्थान") instead of codes like A1, everywhere a match is shown; test

## Validation

- [ ] T020 `validation.md` (written, 2026-12-20); owner's checks: SC-001 (16 players placed and locked on a phone in under 3 minutes),
  SC-003 (print), a draw by lots shown to people
