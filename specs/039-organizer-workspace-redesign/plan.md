# Implementation Plan: A clear workspace for organizers

The owner approved the pictures on 2026-12-23. The event page is built first (by 29 December); Print papers, the small repairs and the
change history follow from 4 January.

- **Frame.** `app/[locale]/work/events/[slug]/layout.tsx` puts every page of the event into one frame: the name of the event, the menu at the
  left on a computer, five places at the bottom on a phone. Control, the big delete question and the print pages stand alone, without it.
  Inside the frame the site's own phone bar and the floating Control button are hidden. `lib/event-desk.ts` holds the places and addresses.
- **Addresses.** One page with `?tab=`, as before, so that it opens without internet: `today`, `entries` (`part=requests|people|lists`), `games`,
  `game` (`game=`, `group=`, `part=entries|draw|matches|winners|settings`), `schedule` (`part=edit`), `settings` (`open=`), `more`.
  The old values `details`, `lists`, `requests`, `brackets`, `winners`, `?excel=1`, `#category-<id>` lead to the new places.
- **Data.** `use-event-desk.ts` loads the event once for all its pages, and keeps the copy for offline work as `event-manager.tsx` did.
  A change that still waits on the phone is never overwritten.
- **Today.** `GET festivals/<slug>/dashboard/` (existed, was not used) now also gives the number of people, matches without a time and the
  last changes of this event. The order of the tasks is worked out in `lib/event-desk.ts`. On event days Control's own list is shown.
- **Matches of a game.** The same taps as Control (`use-control`, `match-buttons`), so they work offline, can be undone and are recorded.
  Whoever may not use Control's list gets the matches of the group with the result form.
- **Draw.** The editor of `/work/draw/<group>` is a component now; that page and the game page both use it.
- **Requests.** One choice of kind and one of state. The four panels keep their cards and their rules.
- **Schedule.** A day view to read, by court. Starting and finishing is in Control. The old editor stays at `part=edit` for courts, breaks and
  single items.

No migration. No change of permissions.
