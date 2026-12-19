# Feature Specification: Enter many participants into games at once

**Feature Branch**: `021-bulk-entries`

**Created**: 2026-12-19

**Status**: Approved (owner, 2026-12-19: "lets go in recommended order", bulk entry first, before the event on
2–3 January 2027)

**Input**: the owner imports participants (spec 010) and then has to put each one into their game and group. With a
few hundred entries, one at a time is too slow.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tick many people into a group (Priority: P1)

In Workspace → Events, an Organizer opens a game's group and taps **Enter many**. A list of participants and members
opens with a search box. When the group is for an age group or gender, **Only people who fit this group** is on.
People already entered are shown ticked and cannot be ticked again. The Organizer ticks people and taps **Enter 12
people**.

**Why this priority**: it is the quickest way to fill a group from people already on the site.

**Independent Test**: tick 12 people in a singles group: 12 entries appear; ticking two of them again adds nothing.

**Acceptance Scenarios**:

1. **Given** a group "Under 16, Girls", **When** the list opens, **Then** only people whose age group and gender fit
   are shown until the Organizer turns the filter off.
2. **Given** 3 of the ticked people are already entered, **When** saved, **Then** 9 are added and the message says
   3 were already in.
3. **Given** a pairs or team group, **Then** Enter many is not offered (teams are entered with their name and
   players, spec 017).

---

### User Story 2 - Entries straight from the import sheet (Priority: P1)

On the import page, the Participant manager chooses the event, and the sheet's **Entries** column lists each person's
games, like `Carrom - Open; Chess - Under 16`. The preview shows each entry as new, already entered, or not found.
Importing saves the people and their entries together.

**Why this priority**: one sheet can carry everything the help desk collected on paper.

**Independent Test**: a sheet of 20 people with 30 entries, one misspelt game: the preview shows 29 entries and one
"not found"; importing adds the people and 29 entries; importing again adds nothing.

**Acceptance Scenarios**:

1. **Given** an entry written in Hindi (`कैरम - ओपन`), **Then** it matches the game and group by their Hindi names.
2. **Given** a game with only one group, **When** the entry names just the game (`Carrom`), **Then** it goes into
   that group.
3. **Given** an entry that cannot be matched, or names a pairs or team group, **Then** the person is still imported,
   and the preview lists that entry with the reason.
4. **Given** an event is chosen, **When** the sample sheet is downloaded, **Then** it has an Entries column and a
   second sheet listing every entry name that will be understood.

### Edge Cases

- Entries separated by `;`, `,` or new lines; extra spaces and any case are fine. The dash between game and group can
  be `-`, `–`, `/` or `:`.
- A group's player limit does not stop staff (as for single entries today).
- Deleted cards cannot be entered.

## Requirements *(mandatory)*

- **FR-001**: `POST /categories/{id}/registrations/bulk/` enters many people into a singles group in one go, skips
  people already entered, and refuses pairs and team groups.
- **FR-002**: Organizers of the event (or site-wide), Scorers of that game, and Participant managers may enter people.
- **FR-003**: The import accepts an optional event and an Entries column; entries are matched by the game and group
  names in English or Hindi; entry problems never stop the person from being imported.
- **FR-004**: The sample sheet for an event lists the understood entry names on a second sheet.
- **FR-005**: English and Hindi; plan § 5 ease rules.

## Success Criteria *(mandatory)*

- **SC-001**: 50 people are entered into a group in under 2 minutes with the tick list.
- **SC-002**: The owner imports a real sheet with entries and finds each person in the right groups (owner's check).
