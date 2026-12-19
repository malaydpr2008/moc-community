# Implementation Plan: Member register and helpers

**Branch**: `010-member-register` (part A), `010-member-register-b`, `010-member-register-c` | **Date**: 2026-12-19 |
**Spec**: [spec.md](spec.md)

## Summary

Let the owner and helpers enter the samaj's members before the event on 2–3 January 2027. Owner decision
(2026-12-19): build the P1 stories now, P2/P3 after the event.

- **Part A**: add and edit a member with a simple form, offline-first, with the duplicate warning (US1). Also the
  Member manager role, soft delete and restore, and the change history these need (FR-001, FR-002, FR-004, FR-008).
- **Part B**: import from Excel or CSV with a preview, plus the sample sheet (US2, FR-003).
- **Part C**: role cards in plain words, with event scope and history (US3, FR-005).
- **Later** (after the event): the samaj's own member details (US4), "Is this you?" on sign-in (US5), families (US6),
  export (FR-009).

## Technical Context

**Language/Version**: Python 3.12 (`uv`) for `apps/api`; TypeScript + Node 22 (`pnpm`) for `apps/web`.

**Primary Dependencies**: Part B adds `openpyxl` (API) to read and write `.xlsx`; `.csv` uses the standard library.

**Storage**:
- `accounts_memberprofile` gains `email` editing for staff-made cards, `added_by` and `deleted_at`.
- `accounts_roleassignment.role` gains `MEMBER_MANAGER`.
- New `core_historyentry` table.

**Testing**: pytest (permissions per role, offline create through sync with the new fields, duplicate check, delete
and restore, history, import preview and import with bad rows and repeats, role scope and history); node unit tests
for phone normalising and form helpers; i18n parity, eslint, tsc, `next build`; a local run with screenshots.

**Constraints**:
- Constitution I: adding members works offline (the existing sync outbox).
- Constitution II: phone, email, address and date of birth are never public. Only Admins, Organizers and Member
  managers see them; Editors do not.
- Constitution V: English and Hindi; the plan's ease rules (§ 5).
- No fixed names in code.

## Design

### Part A: add and edit

- **Role** `MEMBER_MANAGER` ("Member manager"): workspace access; can list, add, edit, delete and restore member
  cards and import. It cannot give roles or change settings. `IsMemberStaff` = Admin, Organizer or Member manager.
- **Add / edit through the sync outbox** (works offline, as walk-in guests do today):
  - Creating: `GUEST_CREATE_FIELDS` grows to name, phone, email, gender, date of birth, address and occupation.
  - Editing: staff may set `email` on cards not linked to an account.
  - Member managers get the same edit rights as Organizers.
  - A card made by staff stays a "guest" card with a claim code, shown as "Not yet signed in" (FR-002).
- **Duplicate check** `GET /api/v1/admin/members/check/?phone=&name=&date_of_birth=&exclude=`: returns matching cards
  (same phone, or same name and date of birth). Online, the form calls it before saving. Offline, the form checks the
  phone's own copy of the member list. The warning offers "Open the existing card" or "Save anyway".
- **Delete and restore**:
  - `DELETE /api/v1/admin/members/{id}/` sets `deleted_at`. Only cards not linked to an account can be deleted; a
    signed-in member's own data is never deleted by staff.
  - `POST /api/v1/admin/members/{id}/restore/` is Admin only, within 30 days.
  - Deleted cards leave the member lists, the directory and pickers; their event entries and results stay.
- **History** `core.HistoryEntry`: actor, action (`member.add`, `member.edit`, `member.delete`, `member.restore`,
  `member.import`, `role.add`, `role.remove`), target type / id / label, changes `{field: [old, new]}`, time.
  Private fields (phone, email, address, date of birth) are recorded as "changed" without values.
  `GET /api/v1/admin/history/` is Admin only, newest first, with filters for target and action.
- **Web**:
  - Workspace → Members gets **Add member**, which opens `/work/members/new` with one short form and **Save** /
    **Save and add next**.
  - Each card has **Edit** (`/work/members/{id}`) and **Delete** (asks first; Undo for a few seconds).
  - Admins see **Recently deleted** with Restore.

### Part B: import

- `GET /api/v1/admin/members/import/sample/`: an `.xlsx` with headers in English (Name, Phone, Email, Gender, Date of
  birth, Address, Occupation), a Hindi header row as a note, and one example row.
- `POST /api/v1/admin/members/import/` (multipart: `file`, `mode` = `preview` | `import`, `on_match` = `update` |
  `skip`):
  - Columns are matched by header, case-insensitive, in English or Hindi; unknown columns are listed and ignored.
  - Phones are normalised (`98765 43210`, `09876543210`, `919876543210` → `+919876543210`; country code from
    `COMMUNITY_PHONE_COUNTRY_CODE`, default 91).
  - Dates accept `YYYY-MM-DD`, `DD-MM-YYYY`, `DD/MM/YYYY` and Excel dates.
  - Gender accepts the English or Hindi words.
  - Each row becomes new, update, skip or problem (with the reason). A repeated phone within the sheet is a problem.
  - Existing cards are matched by phone, then by email.
  - `import` saves everything in one transaction, re-checking the rows, and writes one history entry with the file
    name and the counts.
  - Limits: 2,000 rows and 2 MB.
- **Web**: `/work/members/import` is a step-by-step helper:
  1. Download the sample.
  2. Upload the file.
  3. Review the preview: counts plus cards for problems and updates, and the "update or skip" choice for existing
     members.
  4. Import, then see the result.

### Part C: role cards

- `/work/people` ("People and roles", Admins change; Organizers and Member managers only view):
  - Search people, open one person, and see a card per role with one plain sentence each.
  - Tap to give or remove. Organizer, Scorer and Judge ask "Which events".
  - The last-Admin guard stays.
- Role changes write history. The role select on the members page moves to this screen.

## Risks

- Offline duplicate check only sees what the phone has downloaded: the server check runs again when online, and the
  member list on the phone is refreshed on sync.
- Large sheets: rows are processed in memory (2,000 rows max), so no background job is needed.
