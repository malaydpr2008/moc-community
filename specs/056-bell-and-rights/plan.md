# Implementation Plan: The bell, and rights in the owner's panel

- `GET /me/alerts/` (`events/services/my_alerts.py`) reads roles, matches and answers and stores nothing. There is no new table. Times and
  names of matches come from the short-lived copy Control uses. The answer says when to ask again: 20 seconds for who has or waits for
  work, 90 for the others.
- The `id` of a line contains its kind, so a match counts as new when it goes live. What was seen is kept on the phone, for each member.
- `scoring_jobs.tell_live` sends the alert to the scorer when a match goes live, after the ten seconds for Undo. It hangs on the "live" alert of
  the players, so every way to start a match sets it off.
- An alert that arrives while the site is open makes the open page ask at once (`app/sw.ts`).
- `GET /festivals/<slug>/access/` and `POST …/access/<member>/` (`events/services/access.py`) call the services of the event admins, the
  controls and the roles. The card of the person is locked, so two taps wait for each other.
- Web: `components/domain/alerts/`, rules in `lib/my-alerts.ts` and `lib/events/access.ts`.
- On phones the language button moves into the menu for people who also have the sync dot; there is no room for four signs.
