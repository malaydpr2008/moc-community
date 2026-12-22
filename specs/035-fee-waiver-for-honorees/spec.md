# Feature Specification: No fee for people honored for studies or achievements

**Feature Branch**: `feat/spec-034-invoices-only`

**Created**: 2026-12-22

**Status**: Built 2026-12-22, not yet live

**Input**: Owner request of 2026-12-22: "those who are going to be rewarded for good academics and extraordinary achievements should not be charged any amount. if we have added that field too yet otherwise record this decision and create spec for that too."

**Related**: Decision [0004](../../docs/adr/0004-honored-people-pay-no-fee.md). Works with the invoices and cash sheet of [spec 034](../034-invoices-only/spec.md).

## What exists today

- No field can free a person from a fee. A fee belongs to a game and is the same for everyone.
- Nominations for these honors exist (spec 028). Staff approve them, can link them to a person, and can publish them. Approving has no effect on fees.
- In the live event, nominations are closed and have no categories.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Staff free a person from all fees (Priority: P1)

An organizer finds the person, chooses "No fee", picks the reason, and saves. From then on the person owes nothing in this event.

**Why this priority**: Most honored people have no nomination on the site, and the event is near.

**Independent Test**: Free a person with three paid games and open their invoice, their team's invoice and the cash sheet.

**Acceptance Scenarios**:

1. **Given** a person with paid games, **When** an organizer frees them, **Then** their invoice shows each game with "No fee" and nothing to pay.
2. **Given** they join another game later, **When** the invoice is opened, **Then** that game has no fee either.
3. **Given** they play in a pair or team where each player pays, **When** the team invoice is opened, **Then** only their share is zero.
4. **Given** the choice was wrong, **When** an organizer takes it back, **Then** the normal fees return, and the history shows who did both and when.
5. **Given** someone who is not an organizer, **When** they try to free a person, **Then** they are refused.

---

### User Story 2 - An approved nomination frees the person (Priority: P2)

When staff approve a nomination that is linked to a person, that person is freed without a second step.

**Why this priority**: It prevents forgetting, but the first story already covers everyone.

**Independent Test**: Approve a linked nomination and open the person's invoice, then change it to refused.

**Acceptance Scenarios**:

1. **Given** a linked nomination, **When** it is approved, **Then** the person pays no fee in that event, with the nomination as the reason.
2. **Given** an approved nomination without a linked person, **When** staff look at it, **Then** they are told that nobody is freed yet and can link the person.
3. **Given** the approval is taken back, **When** no other reason exists, **Then** the fees return. A waiver that staff gave directly stays.

---

### User Story 3 - The counter knows (Priority: P1)

The coordinator sees "No fee" beside the person on the printed cash sheet and does not ask for money.

**Why this priority**: A person who is being honored must not be asked to pay in front of others.

**Independent Test**: Print the cash sheet with two freed people and compare the total with the invoices.

**Acceptance Scenarios**:

1. **Given** freed people, **When** the cash sheet is printed, **Then** they are listed with "No fee" and the total does not include them.
2. **Given** an organizer, **When** they open the people page, **Then** they can show only the people without a fee, with the reason.

### Edge Cases

- The person has one card per spelling: joining the two cards keeps the waiver.
- One fee for a whole team, and the freed person is the captain: the team still owes its fee, and the next player carries it.
- The freed person withdraws: the waiver stays, in case they return.
- A person already paid before they were freed: the site does not know this. Giving money back is up to the coordinators.
- A person is honored but plays nothing: nothing to do.
- A new event: the waiver does not carry over.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Organizers MUST be able to free a person from all fees of one event, and take it back.
- **FR-002**: A reason MUST be chosen: good studies, extraordinary achievement, or other with a short text.
- **FR-003**: The waiver MUST cover all present and later entries of that person in that event, and no one else's.
- **FR-004**: Approving a nomination linked to a person MUST free them. Taking the approval back MUST end only that reason.
- **FR-005**: Invoices, team invoices, the sign-up total of a signed-in person, the cash sheet, the people page and its sheet MUST all show the same amount.
- **FR-006**: The invoice and cash sheet MUST say only "No fee". The reason MUST be visible to staff only.
- **FR-007**: Both steps MUST be kept in the history with who and when, without private details.
- **FR-008**: Joining two cards MUST keep a waiver of either.
- **FR-009**: Sports and competition winners MUST NOT be freed by winning an award.
- **FR-010**: All texts MUST be in Hindi and English and usable on a 360-pixel phone.

### Key Entities

- **Fee waiver**: one person, one event, a reason, who gave it and when, and the nomination it came from, if any.
- **Nomination**: as in spec 028.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An organizer frees a person in under 30 seconds.
- **SC-002**: For every freed person, the amount to pay is zero on all papers and screens named in FR-005.
- **SC-003**: The total of the cash sheet equals the sum of all invoices, with freed people counted as zero.
- **SC-004**: The reason is found on no public page, public list or printed invoice.

## Assumptions

- "Not charged any amount" means all games and cultural events of the event, also those unrelated to the honor.
- The organizers decide who is honored. The site does not check marks or certificates.
- The waiver is per event. Next year is decided again.
- This is built after or together with spec 034, because both change the invoice and the cash sheet.

## Out of scope

- Discounts or part payments.
- Fee waivers for other reasons as an automatic rule, for example age or family income.
