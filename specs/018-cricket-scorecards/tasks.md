# Tasks: Cricket scorecards and cricket stats

## Part A — scorecard entry (US1, FR-001/002/003/006) · branch `018-cricket-scorecards`

- [x] T001 `services/innings.py`: clean and check a scorecard; result from the scorecard (reduced overs, target,
  no result); used by the cricket score check
- [x] T002 One Scorer at a time: `Match.scoring_by/at`, take and take-over API
- [x] T003 Web `lib/innings.ts` (same checks, tested) and `/work/scorecard/<matchId>` (offline through the queue);
  link from the Scorer panel
- [x] T004 Tests (US1 independent test, the 3-run mismatch message, quick result, reduced overs); `just ci`; PR

## Part B — points table (US2) · branch `018-cricket-scorecards-b`

- [ ] T005 Cricket standings: tied, no result, net run rate, order
- [ ] T006 Web tables show NRR; tests (4 teams, 6 matches, hand-checked); PR

## Part C — public scorecard (US3) · branch `018-cricket-scorecards-c`

- [ ] T007 Public match scorecard (phone stacked, computer side by side), Share preview
- [ ] T008 Tests; PR

## Part D — stats and awards (US4, US5) · branch `018-cricket-scorecards-d`

- [ ] T009 Player figures and leaders from full scorecards
- [ ] T010 `EventAward`: suggest, edit, publish; on the Winners page
- [ ] T011 Web: figures on the member page, `/stats/cricket` leaders, awards screen; tests (3 matches by hand); PR

## Owner checks

- [ ] T012 SC-001: a Scorer enters a full 10-over innings on a phone in under 10 minutes
