# Tasks: online only

## Step one, before the event

- [x] T001 Constitution 3.0.0, ADR 0022, decision log, `AGENTS.md`, notes in the older documents
- [x] T002 Every save gets an answer; older waiting changes stay (tests)
- [x] T003 Scoring pages, judge sheet, scorecard, playing side, winners, stage list, Control
- [x] T004 People, guests, profile, walk-ins, casual matches; no double card
- [x] T005 Second ways without internet removed: requests, schedule, entries open or closed
- [x] T006 News goes straight to the server
- [x] T007 No kept events, pages or answers; older copies removed (tests)
- [x] T008 Texts in both languages, with a test
- [x] T009 Browser walk at 360 px: connection lost, answer lost, changes of an older app
- [x] T014 A save says what the person saw; the server refuses it if somebody changed that (tests, also two saves in the same moment on PostgreSQL)
- [x] T015 Browser walk at 360 px with two phones: score form, point by point, profile in Hindi
- [ ] T010 Test on real phones at the places of play: signal, Wi-Fi, and a scorer who walks out of reach

## Step two, after the event

- [ ] T011 Own addresses for the saves that use `sync/push`, with the same checks and tests
- [ ] T012 Pages read from the server instead of the phone's database
- [ ] T016 The rule of T014 for forms with their own address: event settings, notices, plan of the days and others
- [ ] T013 Remove the queue, the phone database and the page for comparing changes, once no phone holds an old change
