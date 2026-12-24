# 059: The site works online only

**Status**: Step one built 2026-12-24, not deployed. Step two (deleting unused parts) comes after the event.
**Decision**: [ADR 0022](../../docs/adr/0022-online-only.md)

## Stories

1. **A save is a save.** A scorer, judge, organizer or member who reads "saved" knows that the server has it.
2. **A failed save is told at once.** Without internet or without an answer the page says that it is not saved, and what was typed stays where
   possible, so that it can be saved again with one tap.
3. **No surprise later.** A change never goes out by itself minutes or hours later.
4. **Nothing is lost from before.** Changes that an older app left on a phone are still sent, or shown with the reason if they are refused.

5. **Nobody overwrites what they have not seen.** Two organizers with the same match open cannot replace each other's change without knowing it.

## Requirements

- **FR-001** Every save is sent at once. A lost answer is asked for again up to twice, with the same id.
- **FR-002** Without an answer the change is taken back on the screen and the reason is shown in both languages.
- **FR-003** A save left behind by a page that was closed is not sent after 90 seconds. It is listed as not saved.
- **FR-004** Changes from before this version have no such limit. They wait until the server answers.
- **FR-005** Point by point: points that were not saved stay on the open page behind "Save the last points". Scoring stops until then.
- **FR-006** The score form, the judge sheet, the scorecard, the playing side and news keep what was typed after a failed save.
- **FR-007** A new person or guest keeps the same id when saving is tried again, so that no double card is made.
- **FR-008** "Keep on this phone", kept pages and kept answers are gone. Copies from before are removed from the phone.
- **FR-009** The connection sign shows only without internet, or when something is left on the phone.
- **FR-010** No text promises that something is sent later (test).
- **FR-011** Every save through `sync/push` carries the values the person saw (`seen`). If the server has another value by then, nothing is saved, the
  page says so in both languages and shows the value that counts.
- **FR-012** Changes to different things both count. A value that the person did not touch never replaces a newer one.
- **FR-013** Points added to those the server already has are taken, also after a lost answer.
- **FR-014** The clock of the phone decides nothing. Two saves in the same moment go one after the other.
- **FR-015** Changes without `seen` come from an older app and keep the old rule and the list for the admins.

## Not changed

- Rights and rules of the server.
- Forms with their own address, such as event settings. They get FR-011 in step two.
- The form for entries keeps its draft in the browser until it is sent. It never sends by itself.
- A page that is already open keeps showing what it showed last when the connection breaks, and says so.
