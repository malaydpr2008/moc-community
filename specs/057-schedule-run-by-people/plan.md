# Implementation Plan: A schedule that people run

- **Steps.** New table `MatchStep` (migration 0056): match, what, who, when it was made, when it arrived. Control, live scoring and the
  match form write it. Nothing changes or deletes a step. "Scored" is written once for each person who counted.
- **States.** Nothing new is stored. `control_board.state_of` reads Upcoming, Live, Scoring, Results and Finished from the match and its points.
- **Final scores.** `services/final_score.py` holds the rules for typed sets, innings and points. The server uses it for Control, live
  scoring, the form and the offline queue; `web/src/lib/final-score.ts` is the same for the screen. Both read one file of examples.
  A game to 21 with a lead of two ends at 30 at the latest (`points_cap`, can be set for each game).
- **Who may what.** `services/match_rules.py`: a scorer finishes only with a final score; event admins and the owner may also give a winner
  without a score, "Result later" and a reason for an early end. Only they open a finished match again.
- **Result later.** The match is finished with the mark `result_later` in its score. Tables, statistics and winners leave it out.
- **Open again.** `REOPEN` is an action of Control. It takes the winner (and the loser) out of the next round, keeps counted points and gives the
  match back to its scorer. It is refused once the next match has begun.
- **Starts soon.** `READY` carries 30 or 15 minutes and sets `Match.soon_at`. The bell reads it for every member. Phones ring once for each
  announced time. The alert 10 minutes before the plan and the alerts about late and long matches are removed.
- **All matches for event admins.** `GET festivals/<slug>/control/matches/` with steps and names, for event admins and the owner only.
- **Schedule page.** Built on the phone from the event data it has already, so search and filters work without internet. Rules in
  `web/src/lib/events/find-match.ts`. Filters stand in the address.

Not in this step: "Result later" for races, and a "starts soon" that rings on all phones (question 1).
