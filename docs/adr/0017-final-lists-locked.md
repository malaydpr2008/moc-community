# 0017: Final lists are imported and locked

**Status**: Accepted 2026-12-23, by the owner's message of that day.

## Context

The event organizer gives the final lists of players around 26 and 27 December. The site was built for people to digitize
their own entries, change them and withdraw. For this event the lists on paper decide. A name that disappears from the site while
it is still on the paper list would only cause confusion on the ground.

## Decision

1. Each event has a switch "Final lists". Only a site admin can turn it on or off, and it asks once before locking.
2. While the lists are locked, only a site admin can add, change or remove an entry, also through a sheet, an undo of an import,
   a team, a phone that was offline, or a late player on the match day. Organizers and event admins cannot.
3. Nobody can withdraw. The page says why and leads to "Ask for a correction".
4. People can still send requests. Every request waits for a site admin; nothing is approved automatically.
5. The work of the day goes on: check-in, draws, matches, results, and "This is me".
6. "Start fresh" also unlocks the lists, because there are no lists afterwards.

The API refuses with `409 lists_locked`. The rule lives in one place, `events/services/final_lists.py`.

## Consequences

- Late players on the match day need the owner. If that takes too long, the owner unlocks the lists with one tap.
- A change made offline by an organizer is refused when it arrives. It stays on the phone with the reason until it is dismissed.
- The order matters: Start fresh, make the event, import the lists, compare the numbers, lock, make the draws.
- An event that wants open entries leaves the switch off, and nothing changes for it.
