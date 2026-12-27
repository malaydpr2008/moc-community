# 0011: Admins can delete an event for good, and start the site fresh

**Status**: Accepted 2026-12-22 (owner). Only the names of an event, a game or a group can go too: [spec 077](../../specs/077-clean-up-after-a-wrong-file/spec.md)

## Context

The live site was filled with trial entries, teams and people while it was built. The owner: "remove all kind of game
data, team data and player data + event data. we need a clean website now … may be a testing event on website which will
delete data lay under it at the time of deletion." Nothing on the site could delete an event.

## Decision

- **Delete an event** takes everything under it: games, entries, matches, schedules, invoices, requests, photos and
  history. A person goes too when their card was made after the event, has no account, role or parent, and is in no other
  event. A lasting team goes when it played only there.
- **Start fresh** keeps one event with its rules, contacts, fees and limits, and deletes everything else. Everyone with a
  staff role keeps their account and role. Two choices are off by default: also delete that event's games, and also
  delete the accounts of people without a role.
- Both are for Admins only, show first what goes, need the event's name typed by hand, and stop when something was added
  after the list was shown.
- They really delete. There is no bin on the site; the server's nightly backup is the only way back.
- Phones that synced before a deletion get everything again and drop their saved copies. Changes that were not sent yet
  stay on the phone, as the constitution asks.
- Person numbers go on counting after a fresh start: a number is never given twice (0008).
- **Digitization has no closing date** unless an organizer sets one. The dates already set are removed, and the check
  before opening no longer asks for one.
- **Made-up people** for development come from `just seed`, which refuses to run in production.

A new kind of record under an event must be added to `ADDED_TO_EVENT` in `events/services/clean_up.py`; a test fails
until it is.

## Alternatives considered

- **Deleting in a migration.** It would run without anybody seeing what goes, on data the developer cannot see.
- **A bin with 30 days to restore.** Private details of people would stay on the server after "delete".
