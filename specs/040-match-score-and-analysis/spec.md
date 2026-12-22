# Feature Specification: Match percentage, filters and analysis of entries

**Feature Branch**: `feat/spec-040-match-score`

**Created**: 2026-12-22

**Status**: Recorded. Planned after the redesign (specs 038 and 039)

**Input**: Owner request of 2026-12-22: "track possible duplicate entries using advance maths where we can detect entries with 90% , 95% , 100% or any percent of similarity. we need those advance math and math based filters … great if we can preserve them as modular features for future usage with other modules."

**Related**: Decisions [0008](../../docs/adr/0008-one-person-one-number.md) and [0009](../../docs/adr/0009-calculations-apart-from-data.md). Needs the person number of [spec 037](../037-person-number-and-same-person/spec.md).

## What exists today

- The people page finds names that look alike, across Hindi and English spelling. It gives no percentage and no reason.
- A first trial on the staff sheets of 22 December joined 333 rows into 238 people and left 67 pairs to look at. Most of these pairs have the same name and village and nothing else to compare. No calculation can decide them, only better details can.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See how alike two people are, and why (Priority: P1)

Staff see each possible repeat with a percentage and the reasons in plain words, and decide.

**Why this priority**: A percentage without a reason cannot be trusted.

**Independent Test**: Check 40 made-up pairs with known answers: repeats, twins, brothers, father and son, different spelling.

**Acceptance Scenarios**:

1. **Given** two cards, **When** they are compared, **Then** staff see for example "95%: same mobile, same village, name spelled differently".
2. **Given** missing details, **When** the percentage is shown, **Then** it also says what is missing and what would settle it.
3. **Given** details that contradict each other, such as two birth dates, **When** they are compared, **Then** the percentage falls clearly, even with the same name.
4. **Given** staff said "different people", **When** the list is opened again, **Then** the pair stays away until one of its details changes.

---

### User Story 2 - Filter by percentage (Priority: P1)

**Why this priority**: The surest pairs are settled first, and the rest when there is time.

**Independent Test**: Move the limit from 80 to 95 and compare the number of pairs.

**Acceptance Scenarios**:

1. **Given** the list of pairs, **When** staff choose 100%, 95%, 90%, 80% or their own number, **Then** only those pairs are shown, with a count for each step.
2. **Given** other filters such as village, game, no mobile or over the limit, **When** they are combined, **Then** the count is right.
3. **Given** several cards of one person, **When** they are shown, **Then** they stand together as one group.

---

### User Story 3 - Check a sheet before bringing it in (Priority: P2)

**Why this priority**: It is easier to avoid a repeat than to join it later.

**Independent Test**: Check a sheet with 100 rows against the event without saving anything.

**Acceptance Scenarios**:

1. **Given** a sheet, **When** it is checked, **Then** each row shows the best match on the site and in the sheet itself, with the percentage.
2. **Given** the result, **When** staff download it, **Then** they get a sheet for staff with one row for each person.

---

### User Story 4 - Numbers about the entries (Priority: P3)

**Why this priority**: Useful for planning, but nothing waits for it.

**Independent Test**: Compare five numbers with a count by hand.

**Acceptance Scenarios**:

1. **Given** an event, **When** the analysis is opened, **Then** staff see entries by game, village, age group and gender, missing details, people in several games, and the expected number of matches and hours.

### Edge Cases

- Common names in one village; one family with one mobile; a woman entered once with her father's and once with her husband's name; a name with or without the surname; first name and surname swapped.
- Thousands of people: the result still comes quickly.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Two people MUST get a percentage from 0 to 100, with reasons in both languages.
- **FR-002**: Name in either script, father's or husband's name, village, mobile, birth date or age, gender and email MUST count, each with its own weight. A missing detail MUST lower certainty, not count as a difference.
- **FR-003**: 100% MUST be reserved for the rule of spec 037. A common name MUST count less than a rare one.
- **FR-004**: Staff MUST be able to filter by any percentage, together with other filters.
- **FR-005**: No percentage alone MAY join two cards.
- **FR-006**: Weights MUST be checked against a test set of made-up pairs. The result, with wrong and missed pairs, MUST be written down for each change.
- **FR-007**: A sheet MUST be able to be checked without saving.
- **FR-008**: The calculations MUST be usable by other parts of the site without changing them (decision 0009).
- **FR-009**: Percentages, reasons and pairs MUST be visible only to staff who may see the private details.

### Key Entities

- **Comparison**: two people, a percentage, reasons, missing details, and the version of the weights.
- **Decision**: same person or different people, by whom and when.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In the test set, at least 95 of 100 pairs shown at 95% or more are really the same person.
- **SC-002**: At least 90 of 100 real repeats with a mobile or birth date are found at 80% or more.
- **SC-003**: The list for 3,000 people is ready within 5 seconds.
- **SC-004**: Staff settle 20 pairs in 5 minutes.

## Assumptions

- The percentage says how alike the details are. It is a help for deciding, not a proof.

## Out of scope

- Comparing photos or identity papers.
