# Validation: teams and team managers

**Releases**: Part A v2026.12.20-9 (PR #31), Part B v2026.12.20-10 (PR #32), Part C (PR #33, commit 5ac1eed),
Part D (PR #34). Each part was merged only after GitHub CI passed; the server deploys from green main.

## Checks

| Check | Result |
|---|---|
| `just ci` on each part (API tests, web unit tests, i18n parity, lint, types, build) | Pass (138 API tests, 45 web tests after Part D) |
| GitHub CI on PRs #31–#34 (API, Web, Contract, Images) | Pass |
| Local run, Part A: team list and a 13-player team page on a phone (roles, manager, details) | Pass, English and Hindi |
| Local run, Part B: Team entries page with 12 of 12 ticked, a player already in another team greyed out with that team's name, gender warnings, the other team marked Entered | Pass |
| Local run, Part C: Playing XI page on a phone, prefilled 11 of 11 with C and WK; moved a player down and saved in the browser; the server has the new order | Pass |
| Local run, Part D: public team page with medal, squad, event result and that event's own squad | Pass, English and Hindi |

## Success criteria

- **SC-001** (a team manager builds a 15-player squad and enters the team on a phone in under 5 minutes): waiting
  for the owner's check on a real phone.
- **SC-002** (a team manager can't change anything outside their team): permission tests in
  `test_teams.py`, `test_team_entries.py` and `test_lineups.py` (other teams, other sides, managers, hiding,
  the roles screen). Pass.
- **SC-003** (an XI picked offline and synced later is kept exactly): `test_lineups.py` (two phones on one row,
  batting order kept, newest edit wins per field). Pass.

## Not done here (by design)

- The public view of a match's XI comes with the cricket scorecard (spec 018); there is no public match page yet.
- A group isn't linked to a team game until spec 011 (activity library); teams whose game name matches the
  activity's name are offered first.
