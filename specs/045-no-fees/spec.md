# Feature Specification: No fees anywhere

**Feature Branch**: `feat/spec-045-no-fees`

**Created**: 2026-12-22

**Status**: Approved by the owner on 2026-12-22

**Input**: Owner, 2026-12-22: "can we stop mentioning fee at all every place ? its not our job."

**Related**: Decision [0013](../../docs/adr/0013-no-fees.md). Follows decision 0012 (no invoices). Replaces what is left of
specs 028 (fees), 032 (payment), 034, 035 and 036.

## What exists today

- The form shows the fee of each game, and a sum after sending an entry.
- Staff set a fee for each game and how it is counted, write fee instructions, mark people who pay nothing, see sums in the
  people list and its Excel sheet, and print a cash sheet with a day total.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Visitors never read about money (Priority: P1)

**Why this priority**: The owner's request, and the reason for the change.

**Independent Test**: Open every public page and send one entry for oneself, one for another person and one as a guest, in
both languages. Search each page for the forbidden words.

**Acceptance Scenarios**:

1. **Given** a game that had a fee, **When** a visitor opens it or chooses it in the form, **Then** there is no amount and no
   word about paying, and also not the word "free".
2. **Given** a sent entry, **When** the last page shows, **Then** it tells what happens next, without a sum.
3. **Given** an old shared link or a saved offline copy, **When** it is opened, **Then** no amount appears.

---

### User Story 2 - Staff have nothing to fill in about money (Priority: P1)

**Why this priority**: A leftover field would bring the topic back.

**Independent Test**: Set up a new event with two games, print the full set of papers, and save the people list as Excel.

**Acceptance Scenarios**:

1. **Given** the setup of a game or event, **When** staff open it, **Then** there is no fee, no counting method and no fee text.
2. **Given** the papers for an event, **When** all are printed, **Then** there is no cash sheet, no day total and no fee line.
3. **Given** the people list, **When** it is seen or saved, **Then** it has no money column and no "pays no fee" mark.
4. **Given** an older Excel sheet with fee columns, **When** it is brought in, **Then** it works, and those columns are ignored.

### Edge Cases

- A phone that was offline since before the change sends its waiting entries: they are taken, and any amount is ignored.
- An organizer writes a fee in a notice: that is their own text and stays untouched.
- An event is copied or started fresh: no fee appears again.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: No page, message, alert, printed paper, Excel sheet or server reply MAY contain a fee, an amount of money, a
  payment, or cash, in English or Hindi.
- **FR-002**: Stored fee amounts, counting methods, fee instructions and "pays no fee" marks with reasons MUST be deleted.
- **FR-003**: The cash sheet and the day total MUST be removed from the papers and from the printed set.
- **FR-004**: An older Excel sheet with fee columns MUST still be accepted, ignoring them.
- **FR-005**: Changes waiting on phones MUST NOT be refused because they carry an old fee value.
- **FR-006**: An automatic check MUST fail when a forbidden word appears again in the texts of the site.
- **FR-007**: Everything else in the form, the limits on games, the lists and the other papers MUST work as before.
- **FR-008**: History entries that mention old fee changes MUST NOT show amounts or reasons to anyone.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 forbidden words in both language files and in all pages, papers and sheets of a full test event.
- **SC-002**: Sending an entry takes no more steps than before.
- **SC-003**: All tests that do not concern fees pass without a change to what they check.

## Assumptions

- Deleting the stored amounts and marks is approved: the owner was told that they cannot be brought back.
- Older specs and decisions stay as they are. They are the history.

## Out of scope

- A setting to turn fees on again.
