# Feature Specification: Person numbers, birth dates and the same person

**Feature Branch**: `feat/spec-037-person-number`

**Created**: 2026-12-22

**Status**: Ready for planning. The owner decided the open question on 2026-12-22 (FR-009)

**Input**: Owner request of 2026-12-22: "we should take dob input with calendar feature instead of people manually typing strings in different formats. if mobile and DOB matches then its a duplicate for sure", "we need to provide everyone a unique id to prevent timing conflicts", and "we also need to identify same person is registering in multiple events. we need a robust system for that in advance."

**Related**: Decision [0008](../../docs/adr/0008-one-person-one-number.md). Builds on the people page of [spec 033](../033-entry-limits-and-people/spec.md). Percentages come in [spec 040](../040-match-score-and-analysis/spec.md).

## What exists today

Counted on 22 December 2026 in the six staff sheets (333 rows):

| | Rows | Share |
|---|---|---|
| With a mobile number | 163 | 49% |
| With a date of birth | 20 | 6% |
| With neither a date of birth nor an age, counted by person | 185 of 238 | 78% |

- The rows are about 238 people. Up to 31 of them look like repeats with the same or a similar name and village.
- 12 mobile numbers are shared by two or more people of a family.
- 13 of the 238 people are in more than one game. Repeats hide more: with the likely repeats joined, it is 29 of 207, about one in seven.
- The date of birth is typed as text, day first. The age can be given instead. People have no number, only entries and invoices do.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Choose the birth date in a calendar (Priority: P1)

The person taps the date field, chooses the year, then the month, then the day. Nothing is typed, and there is only one format.

**Why this priority**: The date of birth is the best sign for finding the same person, and almost nobody has given it.

**Independent Test**: On a 360-pixel phone, enter 5 April 1962 and 31 December 2015 in both languages.

**Acceptance Scenarios**:

1. **Given** an elder born in 1962, **When** they use the calendar, **Then** they need at most five taps, without moving month by month.
2. **Given** a chosen date, **When** it is shown, **Then** the month is a word (5 April 1962), so day and month cannot be mixed up.
3. **Given** someone who does not know the date, **When** they choose "I don't know the date", **Then** they can give the age and continue.
4. **Given** a computer or a screen reader, **When** the field is used, **Then** it also works with the keyboard alone.
5. **Given** a sheet with "03/04/1990", **When** it is brought in, **Then** staff see how it was read before saving.

---

### User Story 2 - One number for each person (Priority: P1)

Every person has a short number such as P-0427. It is the same in every game and every event.

**Why this priority**: Names repeat and are spelled in many ways. The number is what draws, schedule and sheets can rely on.

**Independent Test**: Enter one person in three games by three ways (form, sheet, walk-in) and find the same number each time.

**Acceptance Scenarios**:

1. **Given** the people already on the site, **When** this goes live, **Then** everyone has a number.
2. **Given** the list, an invoice, a draw or a check-in paper, **When** it shows a person, **Then** the number is beside the name.
3. **Given** a sheet with a "Person No." column, **When** it is brought in, **Then** those rows go to exactly these people, whatever the spelling.
4. **Given** two cards are joined, **When** someone uses the old number, **Then** they reach the person.

---

### User Story 3 - The same person is noticed at once (Priority: P1)

When someone is entered a second time and the birth date and other details agree, the entry goes to the same person by itself. In all other cases staff decide in one tap.

**Why this priority**: Entry limits and the schedule are only right if one person is one card.

**Independent Test**: Enter the same person twice with mobile and birth date, then a twin, then a brother with the same mobile.

**Acceptance Scenarios**:

1. **Given** the same birth date and name, and the same mobile, email, or father and village, **When** a sheet is brought in, **Then** the row goes to the existing person and the preview says so.
2. **Given** the same in a public registration, **When** it is sent, **Then** the entry is added to the person who is already there, without staff. The sender sees the same as everyone else.
3. **Given** the same mobile and birth date but another first name, **When** it is found, **Then** staff are asked "Twins, or the same person?".
4. **Given** the same mobile and different birth dates, **When** it is found, **Then** they are treated as family, not as a repeat.

---

### User Story 4 - Everyone in more than one game (Priority: P1)

Staff see who plays in more than one game, before the schedule is made.

**Why this priority**: These are the people who can be called to two places at once.

**Independent Test**: Compare the list with the staff sheets for ten people.

**Acceptance Scenarios**:

1. **Given** the people page, **When** staff choose "More than one game", **Then** each person is shown once with the number and all games.
2. **Given** all entries, **When** staff open "Games sharing players", **Then** they see for each two games how many people play both, and who.
3. **Given** missing details, **When** staff choose "No birth date" or "No mobile", **Then** they get a list to complete, for each village.

### Edge Cases

- A walk-in is entered without internet: the card gets its number when it reaches the server. Until then the paper has the name and village.
- A person has no birth date, no mobile and a common name: nothing is decided by itself.
- A mobile number is written with +91, 0 or spaces: it is the same number.
- A child is entered with a parent's mobile: different birth date and name, so another person.
- A date in the future, before 1900, or for an age that does not fit the group: the person is told in plain words.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every place that asks for a date of birth MUST use the same calendar: registration, profile, member card, walk-in and corrections. It MUST start with the year.
- **FR-002**: A date MUST be shown with the month as a word.
- **FR-003**: "I don't know the date" MUST lead to the age in years. The date of birth MUST be asked for first.
- **FR-004**: Bringing in sheets MUST show how each date was read, and MUST mark dates where day and month could be swapped.
- **FR-005**: Every person MUST have one short, permanent number that is never reused. People already on the site MUST get theirs.
- **FR-006**: The number MUST be on public lists, invoices, draws, papers and staff sheets, and staff MUST be able to search by it.
- **FR-007**: The sheets for bringing in entries MUST accept the number, and it MUST win over the spelling of the name.
- **FR-008**: Joining two cards MUST keep both numbers working.
- **FR-009**: The same date of birth and the same or similar name, together with the mobile, the email, or both father's name and village, MUST count as surely the same person, unless another detail disagrees. With another first name, staff MUST be asked, because twins share the rest.
- **FR-010**: A sure match in a sheet MUST go to the existing person, with a note in the preview. A sure match in a public registration MUST be approved without staff and MUST NOT change the details of the person. If it breaks a limit or repeats an entry, it MUST wait for staff.
- **FR-011**: The public form MUST NOT tell the sender that a person with these details exists.
- **FR-012**: Staff MUST have the lists "More than one game", "Games sharing players", "No birth date" and "No mobile", on the screen and as a sheet.
- **FR-013**: Date of birth and mobile MUST stay private, as today. The number MUST NOT contain or reveal them.
- **FR-014**: Who joined which cards MUST be in the history, and what was approved without staff MUST be marked as automatic.
- **FR-015**: "It's me" MUST be approved without staff when name and birth date agree and also the mobile or the checked email.

### Key Entities

- **Person number**: belongs to one person for good. Old numbers of joined cards lead to the kept one.
- **Date of birth**: one date, with a note whether it was chosen, read from a sheet, or only an age is known.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Entering a birth date takes at most five taps and 15 seconds on a phone.
- **SC-002**: At least 80% of new entries have a date of birth, instead of 6%.
- **SC-003**: Every person on the list has exactly one number.
- **SC-004**: Bringing in the same sheet twice adds no person.
- **SC-005**: No two people who are twins or share a family mobile are joined without a decision by staff.
- **SC-006**: No sure match waits for staff, unless a limit or a repeated entry is the reason.

## Assumptions

- The date of birth stays optional, because the constitution includes elders who do not know it.
- The number is public, like the name. It gives access to nothing.

## Out of scope

- Percentages and adjustable filters (spec 040).
- Finding a schedule without clashes (spec 041).
