# Tasks: Enter many participants into games at once

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

- [x] T001 `can_enter_people`; bulk entry endpoint; tests
- [x] T002 Import: event field, Entries column, entry matching (en/hi, dashes, single group), preview and save; sample with entry names; tests
- [x] T003 Web: Enter many sheet on the group (search, fits filter, ticks); messages en + hi
- [x] T004 Web: import page event choice, entries in the preview; messages
- [x] T005 `just ci`; local run; PR, merge, deploy check
- [ ] T006 `validation.md`; owner's checks (SC-001, SC-002)

## Follow-up after the owner's first try (2026-12-20)

The owner entered people, closed the sheet, and "the bracket was gone". Cause: after a reload the page opened on the
first game (Badminton, no groups), and the orange "+ Carrom" pill made a second Carrom instead of opening the first.

- [x] T007 Workspace → Events remembers the event, game and group on this device; the current event is the default
- [x] T008 "+ Game" opens a game that is already in the event instead of adding it twice; "Games in this event"
  is listed above "Add a game"
- [x] T009 Remove a game (with a confirm step) unless a match was played; a drawn bracket goes with it; tests
- [x] T010 Delete a hand-added match (confirm step) while it has not started and is not part of a drawn bracket;
  tests. The owner had added the same match three times and could not remove the copies.
