# Tasks: combined entry limit, people and safe import

Requirement numbers are from [spec.md](spec.md).

## Built and checked

- [x] T001 One total limit beside the two old ones, used by the form, staff entries, approvals, sync and the sheet import (FR-007 to FR-009, FR-012)
- [x] T002 The form, the event settings and the messages show the total limit (FR-011)
- [x] T003 Payment setting "Cash at the venue, or a payment screenshot" (FR-002)
- [x] T004 Send a screenshot from the invoice; the invoice shows waiting and refused, with the reason (FR-003 to FR-005)
- [x] T005 Named partners get a person record; old typed names get one from the People page (FR-013)
- [x] T006 Compare names in Hindi, English and different spellings, with village, father's name and phone (FR-014)
- [x] T007 People page: everyone once, over the limit, maybe the same, fee due, search and print (FR-015, FR-016, FR-018, FR-026)
- [x] T008 Sheet template with this event's own groups and a title column (FR-019, FR-021)
- [x] T009 Sheet import picks the only group that fits and names the choices when several fit (FR-020)
- [x] T010 Rows over the limit, of the wrong gender or with a mistake are left out by themselves; staff can include them, or download them with the reasons (FR-022, FR-023)
- [x] T011 The "to check" panel of the event names open repeat and over-limit items (part of FR-027)
- [x] T021 Undo an import: what is paid, drawn, placed or changed since stays and is listed with the reason; corrections to people already here and new groups are not undone (rest of FR-024)
- [x] T022 Invoice number in the staff sheet; on import it finds the person when the phone or a similar name also fits (FR-025)
- [x] T024 The warning on the printing page itself (rest of FR-027)
- [x] T026 Download the list by person as a sheet, staff only (Story 5, scenario 5)

## Not built

- [ ] T020 Undo a join (FR-017). The page says it cannot be undone and asks first
- [ ] T023 Preview grouped by person, and deciding about a maybe-same person inside it (rest of FR-022). Staff decide on the People page after the import
- [ ] T025 A required reason when an Organizer allows an over-limit entry (rest of FR-010)

## After the release, on the live site

- [x] T030 Set the total limit to 3
- [x] T031 Set the payment choice to "Cash at the venue, or a payment screenshot"
- [ ] T032 Bulk import, then settle the "Maybe the same" and "Over the limit" lists before printing
