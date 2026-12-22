# Tasks: Registration ready for the public, invoices, fun games, paper kit, live volleyball

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md) · **Gaps**: [gaps.md](gaps.md)

`[P]` can run beside the others. A tick means built and its checks pass. "Closes" names a rule from an earlier spec that
the code does not follow since the change of 2026-12-22.

Every task with a screen or an address also needs: Hindi and English texts (FR-038), a test that no private detail leaks
(FR-039), and a history record for changes to entries, payments, fees and limits (FR-040). T030, T043 and T050 check this.

## Phase 0: Specs and live settings

- [x] T001 Change specs 027 to 031, `docs/03` and the cricket runbook to 100 rupees per player and cash at the venue
- [ ] T002 Owner, on the live site: last date 23 December, fees, fee note, missing games and groups, limits, contacts
  (gaps A1 to A10). Tug of war and the fun games: untick "counts toward the limit" until T009 is live
- [ ] T003 Owner: groups to be played, volleyball rules, people who already paid

## Release A: registration

### Phase 1: Foundation

- [x] T004 Migration `0034`: `organizer_name`, `organizer_name_hi`, `payment_mode`, `Kind.FUN`, `EntryInvoice`, `is_late`;
  names in `ENUM_NAME_OVERRIDES` and `PRIVATE_FIELDS`
- [x] T005 Event settings: organizer name and payment setting, in the API and `event-manager.tsx`; FR-008, FR-016
- [x] T006 `DocumentHeader` component, used by every print screen and sheet, in Hindi, English and both; FR-016, FR-017
- [x] T007 Cash mode: refuse new payment photos in the API, hide the upload in `my-sheet-status-strip.tsx` and
  `participant-sheet.tsx`, keep staff access to old photos; FR-008. Closes 027 photo upload and 029 cash rule

### Phase 2: Games and rules (Story 2)

- [x] T008 [P] Starter library: the ten kinds of game in FR-010, with kind, style and entry type
- [x] T009 Fun game kind in `caps.py`, `library.py`, `setup.py`, the event pages and the form; FR-011, FR-012.
  Closes 028 FR-009
- [x] T010 One screen for kind, fee, last date, groups and places of every game; hide empty groups in one step; FR-011, FR-015
- [x] T011 Tests: two main games plus every fun game accepted, third main game refused, in the public form, member
  joining, staff entry, import and sync; a fun game is never cultural; no limit on cultural events; FR-012, FR-013

### Phase 3: Invoice (Story 1)

- [x] T012 `services/invoices.py`: one invoice per person, one per team entry, lines and state from entries and fees,
  waiting requests, move on approve or join; FR-002 to FR-004
- [x] T013 Invoice address by token (`private, no-store`, own request limit) and staff list for printing; FR-005, FR-006
- [x] T014 Sign-up shows fees and total, then the invoice with save, print and share; free entries show an entry slip;
  FR-001, FR-007
- [x] T015 Invoice page and print layout with the counter part; link in My Entries; FR-002, FR-003
- [x] T016 Tests: 200 rupees for two games; team of 11 is 1,100; pair is 200; singles plus doubles is 100; games added
  later keep the number; no double charge between team and own invoice; no private field leaks; guessed links refused
- [x] T017 Staff find a person and give the invoice again, with history; print invoices for existing entries; FR-025, FR-027

### Phase 4: Nobody lost or doubled (Story 4)

- [x] T018 Lock and repeat handling in `submit_intake`; places and limits hold for people sending together; FR-018, FR-019
- [x] T019 Robot trap saves a waiting request, never a false success; FR-021
- [x] T020 New request limits, tested with 40 people on one address; FR-020
- [x] T021 Required details with reasons, in the API and the form; FR-022
- [x] T022 Signed-in member linked to their own profile; FR-023
- [x] T023 Keep answers on the phone, clear them after success, and say when internet is needed; FR-026
- [x] T024 Waiting list: oldest first, reason in plain words, likely match beside it, one-step actions; FR-024
- [x] T025 Team sign-up: "I have a team" and "Find me a team", and staff building teams from the list; FR-014

### Phase 5: Open and close (Story 5)

- [x] T026 Ready-to-open check with links; missing groups block opening; FR-028
- [x] T027 Opening time, whole last day and late requests; warning when the draw is made; FR-029

### Phase 6: Checks for Release A

- [x] T028 Load test on PostgreSQL: 300 sign-ups in 10 minutes with repeats and dropped connections; compare the lists; SC-002
- [x] T029 Whole sign-up in a real browser at 360 px, Hindi and English, slow network; SC-001
- [x] T030 `just ci`, pull request, owner's yes, deploy, then one test sign-up on the live site, removed afterwards

## Release B: paper kit and paid marks (Story 6)

- [x] T031 Migration `0035`: `paid_by`, `paper_receipt_number`
- [x] T032 Mark one or more invoices paid, and undo with a reason; permission and history tests; FR-032
- [x] T033 Totals from paid lines: expected, cash, online earlier, due; FR-033. Closes 029 FR-005
- [x] T034 Players known only by name on the paid and unpaid list and in all totals, with a test for a pair and a team;
  FR-030, FR-033. Closes 029 FR-008
- [x] T035 [P] Blank sign-up form and late request form; FR-030
- [x] T036 [P] Cash sheet with page totals, and day total sheet; FR-030
- [x] T037 [P] Team sheet for every team game, from the cricket squad form; FR-030
- [x] T038 [P] Day schedule by ground and time; FR-030
- [x] T039 [P] Volleyball score sheet; FR-030
- [x] T040 [P] Winners sheet, blank or filled; FR-030
- [x] T041 All papers on one print page, grouped as in FR-030, with "print everything"; privacy test for each paper; FR-031
- [x] T042 Runbook "run the event on paper": what to print, how many, who holds it, how to type it in later
- [ ] T043 `just ci`, pull request, owner's yes, deploy; print the full set on A4 and check it

## Release C: live volleyball (Story 7)

- [x] T044 Shared scripted matches, counted by hand: 25-24 goes on, side-out, last set to 15, undo a set point, walkover
- [x] T045 `services/rally.py` and `lib/rally.ts`: the same rules, tested on the same scripts; FR-034
- [x] T046 Scoring screen: tap the winning side, serve, sets, undo, take over, offline; FR-034, FR-035
- [x] T047 Live block, public match page and TV view; private field test; FR-036
- [x] T048 Setting per game, link from the Scorer page, old set scoring unchanged; FR-037
- [x] T049 Browser test: ten points offline arrive once and in order; two phones; SC-009
- [ ] T050 `just ci`, pull request, owner's yes, deploy

## Owner checks

- [ ] T051 A family member signs up alone on their own phone, in Hindi, in under 3 minutes
- [ ] T052 Paper rehearsal: one game of each kind and the cash counter with the phones off; SC-007
- [ ] T053 Volleyball practice match on a phone, beside a paper sheet
