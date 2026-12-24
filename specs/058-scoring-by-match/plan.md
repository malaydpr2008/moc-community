# Implementation Plan: Scoring by match, found on the schedule

- **Role.** `SCORER` leaves `RoleAssignment.Role`. Migration `accounts/0017` writes a history entry for each holder and deletes the rows.
  `can_score_module` is true for organizers and for event admins on their days; everybody else needs `scores_item`.
- **Start matches.** `control.gives_result` says which taps are results. The board says `may_finish` for each match, and the web hides the rest.
- **Races.** `can_enter_places` covers heats and places. "Start" of a race names its game, so `control._job` looks for the race of the person in it.
- **For the admins.** `GET festivals/<slug>/scoring/open/`: scorer and number of requests of each open match. The public data stays as it is, and the web
  puts both together (`use-scoring.ts`, `scoring.ts`, `find-match.ts`).
- **One at a time.** `scoring_jobs.ask` and `give` check it under a lock on the person. There is no database rule, because admins may have several and an
  undone result can bring one back. `may_ask` tells the web, and the page of a code gets the `other` match.
- **Pages.** The list "Scorers" is gone. The page of one match (`control#scorer/<id>`) stays. Alerts and the bell use `scoring_jobs.admin_page`.
