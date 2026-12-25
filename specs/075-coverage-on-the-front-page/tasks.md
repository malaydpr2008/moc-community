# Tasks: 075 The coverage comes to the phone

Only step 1 of the [spec](spec.md). Steps 2 ("links go on") and 3 ("Watch") get their own tasks.

## Server

- [x] T001 Decision record 0027, constitution 3.5.0 and the privacy pages say who may see which photo
- [x] T002 A photo of a participant can be chosen for the front page: new fields, additive migration (FR-007)
- [x] T003 Addresses for choosing, taking off and the number of new photos; two admins at once, history, 403 for everybody else (FR-007)
- [x] T004 `GET /festivals/<slug>/coverage/`: photos, winners, results, news and notices of the day as cards, newest first (FR-003, FR-004)
- [x] T005 No result twice, photos of one programme together, days that end at 4 in the morning (FR-003)
- [x] T006 Photos of new news are for everybody, unless the writer or an admin says no (FR-008)
- [x] T007 Names in Hindi for the board
- [x] T008 The switch of the site admin (FR-012)
- [x] T009 Tests: private fields, reported, hidden and deleted photos, hidden events, number of queries (FR-009, FR-010)

## Web

- [x] T010 The board: order that stays, own and followed first, a finished match stays in its place for a while, tests (FR-001, FR-002)
- [x] T011 The list with its cards, and "1 new photo" (FR-003 to FR-005)
- [x] T012 The end of the list, and everything else of today's front page below it (FR-006, FR-011)
- [x] T013 The page for choosing, and the ways to it (FR-007)
- [x] T014 News writer and news desk follow the new rule (FR-008)
- [x] T015 The switch in the settings of the site (FR-012)
- [x] T016 Both languages

## Checks

- [x] T017 All parts of `just ci`, one by one, and both production images
- [x] T018 A look at 360 px and on a computer, English and Hindi, as visitor, journalist and admin
- [x] T019 No answer from the server, a reported photo, a slow network
- [x] T020 Many phones at once on a copy: 1000 phones and 3 new visitors a second, no error
- [x] T023 After GitHub's check failed past midnight: one rule for "today" on the server and the web, and tests that pass at every hour (FR-014)
- [x] T024 After a look at the live site: the lists of an event with 110 groups ask the database a few times, not once for each group; tests with many groups, and the trial with 1000 phones again in the real size (FR-015)
- [x] T025 Without an answer the front page asks again by itself (FR-016)
- [ ] T021 The upload line of the home server, measured there by the owner
- [ ] T022 A look on real phones, an iPhone too
