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

## Get ready, and the alert for one match

- Migration 0054: `Match.ready_at`, the table `MatchFollow` for members, and `PushSubscription.matches` for phones of visitors.
- "Get ready" is an action of Control (`READY`), so it works offline, can be undone and is in the list of last actions.
  `scoring_jobs.tell_ready` decides whom to alert. The lines in the bell are still computed: `ready_at`, no scorer, not live yet.
- `push.py` sends the live alert first to who follows the match, then to who follows its players and has not had it.
- Web: `components/domain/live/match-bell.tsx`, rules in `lib/match-alerts.ts`; `ReadyPart` in `control/bits.tsx`.

## The code of a match

- The code is the address `/score/<id of the match>`. `GET /scoring/<id>/` opens for visitors, `POST` needs a sign-in: it adds scoring to what
  the person offers and asks for the match. No new table and no new right.
- The page asks the server every 3 seconds while somebody waits, and so does the admin's screen with the code.
- The QR picture is drawn on the phone with the small library `uqr` (MIT, no dependencies), so it also shows without internet.
- Web: `volunteers/match-code-page.tsx`, `control/match-code.tsx`, `control/match-codes-print.tsx`, rules in `lib/match-code.ts`.
