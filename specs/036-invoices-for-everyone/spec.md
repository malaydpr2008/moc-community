# Feature Specification: Invoices for everyone, and the purpose of the platform

> **Changed on 22 December 2026**: the site gives no invoices any more ([ADR 0012](../../docs/adr/0012-no-invoices.md)). What this
> spec says about invoices is history.
>
> **Changed on 27 December 2026**: the line is "Media and Broadcasting". That the site is a digital simulation and management platform
> stands in the text on About ([decision log](../../docs/14-decision-log.md), 2026-12-27, 25).

**Feature Branch**: `feat/spec-036-invoices-for-everyone`

**Created**: 2026-12-22

**Status**: Ready for planning

**Input**: Owner request of 2026-12-22: "we should generate invoice print for everyone since we are not taking any payment. lets put a link of generate invoice in spreadsheet so everyone can print it", and "add this moto at our about page that this is a digital simulation and management platform and we always attach this short tagline with all our digital cards sent on WhatsApp".

**Related**: Decisions [0006](../../docs/adr/0006-we-manage-the-event.md) and [0007](../../docs/adr/0007-invoices-for-everyone.md). Changes who may open an invoice in [spec 034](../034-invoices-only/spec.md).

## What exists today

- An invoice opens only for the signed-in person, a linked parent and staff. Of 101 people on the live list, 100 have no account.
- The About page of the live site is empty: no text was ever entered.
- Shared WhatsApp messages have the title and the link. Nothing says what the platform is.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Anyone prints an invoice from the list (Priority: P1)

A player or relative finds the name on the participant list, presses "Invoice" and prints it or saves it as a PDF.

**Why this priority**: It serves everyone in the event, and today almost nobody can do it.

**Independent Test**: Without signing in, open the invoice of a person with two games and print it on A4 and to PDF.

**Acceptance Scenarios**:

1. **Given** someone who is not signed in, **When** they press "Invoice" beside a name, **Then** they see that person's one invoice with all their games and the amount.
2. **Given** a pair or team, **When** they press "Team invoice", **Then** they see every player with their share.
3. **Given** the table view of the list, **When** it is opened on a computer, **Then** each row has the same link.
4. **Given** a person freed from the fee, **When** the invoice opens, **Then** the amount and the total are empty spaces for the event organizer to fill in, and nothing says why.
5. **Given** a game for which the organizer set no fee, **When** the invoice opens, **Then** it says "Free", as today.
6. **Given** an entry that was withdrawn, **When** the old link is opened, **Then** the page says that there is no active entry.

---

### User Story 2 - Staff hand out invoices for a whole unit (Priority: P2)

A coordinator filters the list by village and prints all invoices, or sends one by WhatsApp.

**Why this priority**: Units send their people as a group, and one person often collects for all.

**Independent Test**: Filter by one village and print. Count the invoices against the list.

**Acceptance Scenarios**:

1. **Given** a village filter, **When** staff press "Print these invoices", **Then** each person of that village is printed once.
2. **Given** an invoice, **When** "WhatsApp" is pressed, **Then** the message has the name, the amount, the link and the platform line.

---

### User Story 3 - People see what the platform is (Priority: P1)

The About page explains the purpose in a few sentences. Every shared card and message ends with one short line.

**Why this priority**: It is small, and people should know that the platform keeps records and takes no money.

**Independent Test**: Share an event, an invoice, a draw and a result to WhatsApp and look for the line in both languages.

**Acceptance Scenarios**:

1. **Given** a visitor, **When** they open About, **Then** they read the purpose even if no other text was entered.
2. **Given** any share button, **When** a message is made, **Then** the platform line is its last line before the link.
3. **Given** an Admin, **When** they change the line in the site settings, **Then** new messages use it without a new release.

### Suggested texts

| | English | Hindi |
|---|---|---|
| Line | Digital Event Simulation & Management Platform | डिजिटल इवेंट सिमुलेशन एवं प्रबंधन मंच |
| About | This is a digital simulation and management platform for our community events. We keep the entries, draws, schedules, scores and results in one place, so that every event runs smoothly. The platform does not collect any fees and does not decide anything about an event. That is up to the event organizer. | यह हमारे सामुदायिक आयोजनों का डिजिटल सिमुलेशन एवं प्रबंधन मंच है। हम प्रविष्टियाँ, ड्रॉ, समय-सारणी, स्कोर और परिणाम एक ही जगह रखते हैं, ताकि हर आयोजन सुचारु रूप से चले। यह मंच कोई शुल्क नहीं लेता और आयोजन से जुड़ा कोई निर्णय नहीं करता। वे निर्णय आयोजक करते हैं। |

### Edge Cases

- Two people have the same name: the village and the game are shown before the invoice opens.
- A player is known only by a typed name: the team invoice has them; they get their own once they have a card.
- The event is not published: only its staff can open invoices.
- Search engines must not list invoices.
- The line is left empty: messages have no empty last line.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Everyone MUST be able to open and print the invoice of each person and team on the public list of a published event, without signing in.
- **FR-002**: The list MUST have this link in the card view and the table view.
- **FR-003**: An invoice MUST show only name, village, games, groups, team, amount, number and event details. It MUST NOT show phone, email, birth date, age, father's or husband's name, district, or that a person was freed from the fee.
- **FR-004**: There MUST be one invoice for each person, with all their games. Opening it many times MUST NOT make a new number.
- **FR-005**: Each invoice MUST say that it is not a receipt.
- **FR-006**: Staff MUST be able to print the invoices of a filtered list in one step.
- **FR-007**: Opening many invoices quickly by a program MUST be slowed down, and invoices MUST NOT appear in search engines.
- **FR-008**: The invoice in the profile and the staff page MUST keep working and show the same amounts.
- **FR-009**: The site settings MUST have a platform line and a purpose text in both languages, with the suggested texts as the first content.
- **FR-010**: Every shared message, link preview and shared card image MUST have the platform line. (Changed on 2026-12-27 by
  [078](../078-link-cards/spec.md) FR-009: only the picture of a link and the site's own invitation have it.)
- **FR-011**: Printed invoices and papers MUST have the line in small letters at the bottom.
- **FR-012**: The amount of a freed person MUST be an empty space, and so MUST every total it belongs to.
- **FR-013**: Invoices MUST name the event organizer as the one who sets fees and takes money, and the platform only as the maker of the paper.

### Key Entities

- **Invoice**: as in spec 034. Only who may open it changes.
- **Site settings**: gain the platform line and the purpose text.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A person without an account finds and opens their invoice in under one minute, starting at the event page.
- **SC-002**: Invoices can be opened for 100% of the people on the public list, instead of 1%.
- **SC-003**: A check of all public invoice answers finds none of the private fields.
- **SC-004**: Every share button in both languages includes the line.

## Assumptions

- The owner decided on 22 December: leave the space for the amount empty and let the event organizer decide. This is about people freed from the fee. Other amounts are printed as the organizers set them.
- The owner approved the platform line on 22 December.
- The current tagline of the community stays; the platform line is a second, separate line.

## Out of scope

- Recording payments (decision 0002).
- Making a PDF on the server. The phone's own "Save as PDF" is used.
