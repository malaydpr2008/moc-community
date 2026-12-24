# Plan: online only

**Constitution check**: needs 3.0.0, which redefines principle I (same change).

- `apps/web/src/lib/direct-save.ts` sends saves and gives every one an answer. Pure, with tests. `sync-client.ts` uses it for all saves.
- A save carries `direct_at`. Changes without it come from an older app and keep waiting.
- `saveAnswer(id)` tells a page whether the server took its save.
- Pages with a second, offline way (requests, schedule, opening and closing entries, casual match) lose that way and use only their request.
- News goes straight to its address with the id made on the phone.
- The service worker keeps files of the app and the page "No internet", and removes older copies.
- `apps/api/sync_engine/meanwhile.py` compares what the person saw with what the server has, under a lock on the row. Fields that belong together are named
  by the handler (`together`). `services.py` answers `changed_meanwhile` with the current values, and uses the clock of the server.
- `apps/web/src/lib/seen.ts` picks the values the page showed. Each page passes the copy its form was filled from (`shown`), not the newest one on the phone.

**Order of the update**: server and web together. Old open pages send no `seen` and work as before.

**Going back**: undo this change. There is no migration.
