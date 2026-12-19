# Feature Specification: Member register and helpers

**Feature Branch**: `010-member-register`

**Created**: 2026-12-19

**Status**: Draft (waits for the owner's yes on [the plan](../../docs/10-community-solution-plan.md))

**Input**: owner, 2026-12-19: "I have to feed member data manually this time and i would like to assign roles to
people so they can do it. keep things easy since our members are not a computer geek."

## Owner decision (2026-12-19): participants and members

People added or imported by staff are **event participants**. **Members** join by signing in themselves (and can
then link a participant card with its claim code). Staff screens therefore say "Participants and members", "Add
participant", "Import participants" and "Participant manager" (the role `MEMBER_MANAGER`, unchanged in code).

## Why

Today staff can add a person with a name only (a "guest"), nobody can edit another member's details, there is no way
to load a list, and only Admins can do anything with roles. The owner has to enter the samaj's members by hand and
wants helpers to share that work.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Add a member with a simple form (Priority: P1)

A Member manager opens **Members → Add member**, fills a short form (name, photo, phone, email, gender, date of birth
or age, address, occupation, plus the samaj's own details such as "Native village"), taps **Save and add next**, and
the next empty form opens. A warning appears if a member with the same phone, or the same name and date of birth,
already exists.

**Why this priority**: this is the owner's first job.

**Independent Test**: a Member manager adds three members in a row on a phone; each appears in the list with their
details; a fourth with the same phone shows the duplicate warning.

**Acceptance Scenarios**:

1. **Given** a Member manager, **When** they save the form with only a name, **Then** the member is saved (every other
   detail is optional) and gets a claim code.
2. **Given** a member with phone `+919876543210`, **When** another is entered with the same phone, **Then** the form
   warns and offers "Open the existing card" or "Save anyway".
3. **Given** no internet, **When** a member is added, **Then** it is saved on the phone and sent when the internet
   returns (as walk-in guests are today).

---

### User Story 2 - Import members from an Excel sheet (Priority: P1)

The Member manager taps **Import from Excel**, downloads a sample sheet whose columns match the current member details,
fills it on a computer, uploads it, sees a preview (new, will update, problems in red with the reason), and imports.

**Why this priority**: most of the samaj's data already sits in registers and sheets.

**Independent Test**: upload a sheet of 50 rows with 2 bad rows (bad phone, missing name): the preview shows 48 good
and 2 problems; import adds 48; uploading the same sheet again finds 48 existing members and adds none.

**Acceptance Scenarios**:

1. **Given** a `.xlsx` or `.csv` file, **When** it is uploaded, **Then** nothing is saved until the person taps Import
   on the preview.
2. **Given** a row whose phone matches an existing member, **When** previewed, **Then** it is shown as "will update"
   or "skip" (the person chooses once for all).
3. **Given** a sheet of up to 2,000 rows, **When** imported, **Then** it finishes in under a minute and the history
   records who imported which file.

---

### User Story 3 - Give helpers roles in plain words (Priority: P1)

An Admin opens **People and roles**, finds a person, and taps a role card: Member manager, Editor, Organizer, Scorer,
Judge or Admin. Each card says in one sentence what it allows. For Organizer, Scorer and Judge the Admin chooses an
event (or activity) or "all events". Removing a role is the same card, tapped off.

**Why this priority**: the owner wants helpers to do the data entry.

**Independent Test**: the Admin makes a person Member manager; that person signs in and can add members but cannot
give roles or change site settings.

**Acceptance Scenarios**:

1. **Given** a Member manager, **When** they open People and roles, **Then** they can see roles but not change them.
2. **Given** the last Admin, **When** someone tries to remove their Admin role, **Then** it is refused (as today).
3. **Given** any role change, **When** it is saved, **Then** the history shows who changed it and when.

---

### User Story 4 - The samaj's own member details (Priority: P2)

An Admin opens **Settings → Member details** and adds details such as "Father's / husband's name" (text), "Native
village" (choice from a list), "Gotra" (text), "Blood group" (choice). Each detail has a type (text, number, date,
choice), whether it is required, and who may see it: everyone on published pages, signed-in members, or staff only.

**Why this priority**: every samaj records different things; nothing is fixed in code.

**Independent Test**: add "Native village" (members-only): it appears on the add form, in the Excel sample sheet and
on the member's card for signed-in members, and never on a public page.

**Acceptance Scenarios**:

1. **Given** a detail marked staff-only, **When** a member views another member, **Then** the detail is not shown or
   sent by the API.
2. **Given** a detail is removed, **When** members are listed, **Then** their old values are kept (hidden) and come
   back if the detail is restored.
3. **Given** phone, email, address and date of birth, **When** any detail settings change, **Then** these four stay
   never public (constitution II).

---

### User Story 5 - Members find their own card when they sign in (Priority: P2)

A member who was added by staff signs in with Google or email through the main site. If exactly one unlinked card has
the same email, the site shows **"Is this you? Ramesh Bhatt, Udaipur"** with Yes / No. Yes links the card and its
history. Otherwise the member can enter the card's claim code, or a Member manager links the card to the account.

**Why this priority**: staff-entered data becomes the member's own without typing it again.

**Independent Test**: add a card with email `a@x.com`; sign in (stand-in provider) as `a@x.com`: the question shows
the card's name; Yes links it; the member's `/me` shows the staff-entered details.

**Acceptance Scenarios**:

1. **Given** two unlinked cards with the same email, **When** the member signs in, **Then** no card is offered
   automatically (a Member manager links the right one).
2. **Given** the question, **When** the member taps No, **Then** nothing is linked and it is not asked again for that
   card.
3. **Given** the question, **Then** it shows only the name and the native place (or city), never other details.

---

### User Story 6 - Families (Priority: P3)

A Member manager groups members into a family: a family name, a head, a shared address, and each member's relation
(spouse, son, daughter, father, mother, other — the list is editable). The member card shows the family; the family
page lists its members.

**Why this priority**: useful for a samaj register, but members can be added alone.

**Independent Test**: make a family of four; each card shows the family; changing the family address updates the
shared address on the family page.

**Acceptance Scenarios**:

1. **Given** a family, **When** a member opts into the member list, **Then** other members see the family name, but
   not the address (constitution II).

### Edge Cases

- A sheet with Hindi names, extra columns or columns in another order: names are kept as typed; unknown columns are
  listed in the preview and ignored; columns are matched by their header.
- Phone written as `98765 43210` or `09876543210`: changed to `+919876543210`; impossible numbers are shown as
  problems.
- A member deleted by mistake: deleting asks first, and a deleted member can be restored by an Admin for 30 days.
- A Member manager edits a card while the member edits it on their phone offline: the existing field-level sync
  rules apply; conflicts go to the conflict review list.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Staff with the Member manager or Admin role MUST be able to add, edit, delete (soft) and restore member
  cards with the core details and the Admin-defined details.
- **FR-002**: Member cards added by staff MUST keep today's guest behaviour (claim code, merge, appear in events),
  under the plain name "Not yet signed in".
- **FR-003**: Import MUST accept `.xlsx` and `.csv`, offer a generated sample sheet, show a preview with row-level
  problems, match existing members by phone (then by email), and save only on confirmation, in one transaction.
- **FR-004**: The roles `MEMBER_MANAGER` and `EDITOR` MUST be added (constitution 2.1.0). Member managers MUST see
  private member details; Editors MUST NOT.
- **FR-005**: An Admin MUST be able to give and remove every role from one screen with plain descriptions; scopes as
  today (event or activity) for Organizer, Scorer and Judge.
- **FR-006**: Admin-defined member details MUST support text, number, date and choice, a required flag, an order and a
  visibility (public, members, staff), and appear on the form, the import sheet, the card and the export.
- **FR-007**: On sign-in, exactly one unlinked card with the same verified email MUST be offered with "Is this you?";
  linking MUST move nothing else and MUST be recorded.
- **FR-008**: Every add, edit, delete, restore, import, link and role change MUST be written to a history (who, when,
  what changed, old and new values except private details, which show "changed").
- **FR-009**: Admins MUST be able to export members to Excel; each export MUST be recorded in the history.
- **FR-010**: Families (P3): family, head, shared address, relation labels (editable list).
- **FR-011**: All screens MUST follow the plan's ease rules (§ 5) and be in English and Hindi.
- **FR-012**: "Find samaj people" (`/members`, spec 015) MUST search by the native village and city details once they
  exist, showing only details each member allowed.

### Key Entities

- **MemberProfile** (exists): gains `extra` (values of Admin-defined details), `added_by`, `deleted_at`.
- **MemberDetail** (new): key, label (en, hi), type, choices, required, visibility, order, active.
- **Family**, **FamilyMember** (new, P3): name, head, address; member, relation.
- **HistoryEntry** (new): actor, action, target, changes, time.
- **RoleAssignment** (exists): two new role values.

## Success Criteria *(mandatory)*

- **SC-001**: A Member manager adds a member on a phone in under 1 minute (name, phone, village).
- **SC-002**: A 200-row sheet is imported with its preview in under 5 minutes by a non-technical helper (owner's
  check).
- **SC-003**: No private detail appears on a public page or in the API for a non-staff viewer (tests over every
  visibility level).
- **SC-004**: The owner gives a helper the Member manager role without help.

## Assumptions

- The main site gives this site a verified email only (no phone), so automatic linking is by email.
- Up to a few thousand members; no paging problems at that size.
- Excel files are read with `openpyxl` (new dependency, small, pure Python).
