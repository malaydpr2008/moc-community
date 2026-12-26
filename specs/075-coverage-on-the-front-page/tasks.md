# Tasks: 075 The coverage comes to the phone

Steps 1 and 2 of the [spec](spec.md). Step 3 ("Watch") gets its own tasks.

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
- [ ] T022 A look on real phones, an iPhone too, also at the pages of step 2

## Step 2: links go on

- [x] T026 Server: the card of one photo and of the winners of one group, with tests for private fields, reported photos and hidden events (FR-018)
- [x] T027 Board and list as parts that also go on below something else: nothing twice, each page with its own way back (FR-017, FR-022)
- [x] T028 The pages of a photo and of the winners of a group, and "Share" sends them (FR-018)
- [x] T029 The page of a match: score or result first, full scorecard with a tap (FR-019, FR-024)
- [x] T030 The page of a match asks by itself until the match is over, and says when there is no answer (FR-020, FR-023)
- [x] T031 News with the event below it (FR-017)
- [x] T032 Previews of links, in both languages (FR-021)
- [x] T033 The two answers of a match are made once for all phones; tests with the number of queries
- [x] T034 A look at 360 px and on a computer, English and Hindi, as visitor, member, journalist and admin: start, end and undo of a match, cricket ball by
  ball, no answer from the server, after the event
- [x] T035 Many phones on a copy with 110 groups: 1000 on pages of matches, no error
- [x] T036 All parts of `just ci`, one by one
- [x] T037 Step 2 goes live, after the owner's yes

## The three choices of the owner

- [x] T038 Server: the second field with an additive migration, every day in the list until the event begins, tests for who may change it (FR-012, FR-027, FR-028)
- [x] T039 One rule for the front page and for what goes on below, with tests (FR-012, FR-022)
- [x] T040 "Show now" before the event: dates, "Digitize entry", what comes, and nothing where there is nothing (FR-028)
- [x] T041 The page with the choices, the ways to it, both languages (FR-025, FR-027)
- [x] T042 A choice works at once (FR-026)
- [x] T046 A photo that fails while the page is still starting is asked for once more
- [x] T043 A look at 360 px and on a computer, English and Hindi: each choice before, during and after the event, much and little content, no answer from
  the server, two admins, and everybody who may not choose
- [x] T044 All parts of `just ci`, one by one
- [x] T045 The choices go live, after the owner's yes
