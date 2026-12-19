# Tasks: Member register and helpers

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

## Part A (P1): add and edit

- [x] T001 Role `MEMBER_MANAGER` (workspace access, member staff permission); migration; Editors still see no private details
- [x] T002 `MemberProfile.added_by`, `deleted_at`; deleted cards leave lists, directory and pickers
- [x] T003 `core.HistoryEntry` + `record()` helper; private fields recorded as "changed"; `GET /admin/history/` (Admin)
- [x] T004 Sync: staff create cards with name, phone, email, gender, date of birth, address, occupation; Member managers edit like Organizers; email editable on unlinked cards; history on create and edit
- [x] T005 Duplicate check endpoint; delete (unlinked cards only) and restore (Admin, 30 days) endpoints; tests
- [x] T006 Web: Add member / Edit member form (offline-first, Save and add next, duplicate warning); Delete with ask + Undo; Recently deleted (Admin); messages en + hi
- [x] T007 `just ci`; local screenshots; PR, merge, deploy check

## Part B (P1): import

- [x] T008 `openpyxl`; parser (headers en/hi, phone and date normalising, gender words); sample sheet endpoint
- [x] T009 Import endpoint (preview / import, update or skip, one transaction, history); tests with bad rows and repeats
- [x] T010 Web: step-by-step import helper; messages; `just ci`; PR, merge, deploy check

## Part C (P1): role cards

- [x] T011 Role changes write history; Organizers and Member managers can read roles
- [x] T012 Web: People and roles screen with role cards, plain sentences, "Which events", last-Admin guard message
- [x] T013 `just ci`; PR, merge, deploy check

## Finish

- [ ] T014 `validation.md`; the owner's checks (SC-001, SC-002, SC-004)

## Build notes (Parts A and B, one PR)

- Parts A and B ship together so the members page's "Import from Excel" button never points at a missing page.
- Migrations `accounts/0004_member_register` (role, `added_by`, `deleted_at`) and `core/0003_member_register` (`HistoryEntry`).
- Adding and editing go through the existing sync outbox, so they work offline. Staff-made cards are still guest cards with a claim code; the web calls them "Not yet signed in". A Member manager edits a signed-in member's details too, but never their email (it comes from the account).
- Delete: only cards never signed in. The list hides the card at once and sends the delete after 6 s unless Undo is tapped; leaving the page sends it at once. An Admin restores from "Recently deleted" (30 days). Phones drop deleted cards on their next sync.
- The quick walk-in form stays for Scorers; member staff use the full form.
- Import matches headers in English or Hindi (`Name / नाम`, `Mobile No.`, `फोन*` …). Empty cells never wipe saved details. Problem rows are left out and the good rows are imported (as the spec's 48-of-50 example).
- Found while checking locally: the sign-in status waited for the phone's offline copy to be written; it is now written in the background (also faster on real phones).
- Tests: `accounts/tests/test_member_register.py` (6), `accounts/tests/test_member_import.py` (4), `src/lib/members.test.ts`. Checked locally (412 px): members list with Add member / Import, the Hindi add form, the import helper, and a Hindi-header CSV preview with new, existing and problem rows.

## Build notes (Part C)

- Role changes already wrote history in Parts A/B (`role.add`, `role.remove`), and Member managers and Organizers can read roles through the member list.
- `/work/people` ("People and roles"): search signed-in people, open one, and see six role cards (Member manager, Editor, Organizer, Scorer, Judge, Admin), each with one plain sentence. Admins give a role (with "Which events" for Organizer, Scorer and Judge) or remove it. Others see the cards read-only. The last-Admin refusal shows a plain message.
- The members page no longer has the role picker: role badges show plain names and the event, with a "Change roles" link to People and roles. Workspace home has a People and roles card for member staff.
- Checked locally (412 px): an Admin viewing a person with Member manager, an event-only Organizer and Admin.

## Wording (owner decision, 2026-12-19)

- Staff screens say participants for staff-added people and members for signed-in people: "Participants and members", "Add participant", "Import participants from Excel", filters "Signed-in members" / "Participants (not signed in)", role "Participant manager". Texts only; no code or data change.
