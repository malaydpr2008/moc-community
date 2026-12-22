# Feature Specification: Invoices only, no payment tracking

> **Changed on 22 December 2026**: the site gives no invoices any more ([ADR 0012](../../docs/adr/0012-no-invoices.md)). What this
> spec says about invoices is history.

**Feature Branch**: `feat/spec-034-invoices-only`

**Created**: 2026-12-22

**Status**: Built 2026-12-22, not yet live

**Input**: Owner request of 2026-12-22: "we'll only generate invoice with fee amount and let venue coordinator deal with it. we are not tracking payments. they'll directly show their receipts there. remove upload receipts completely, lets everyone generate invoice in their profile in a few clicks. those who are not members cant generate invoice or get benefits of our memberships. … we should remove this track all payments system and replace with our new simple system by providing invoices and all paperwork needed to conduct full tournament."

**Related**: Decisions [0002](../../docs/adr/0002-invoices-only-no-payment-tracking.md), [0003](../../docs/adr/0003-invoices-are-for-members.md) and [0005](../../docs/adr/0005-automatic-approval-needs-phone-and-email.md). [analysis.md](analysis.md) shows what exists today. People who pay nothing are in [spec 035](../035-fee-waiver-for-honorees/spec.md).

**Replaces**: receipts and payment status in specs 027, 028 and 029; spec 032 FR-005, FR-008, FR-032, FR-033; spec 033 FR-002 to FR-006.

## Clarifications

### Session 2026-12-22

- Q: Who counts as a member? → A: Anyone who signs in. If they link a player through "It's me", they get that player's invoice.
- Q: What do people without an account show at the counter? → A: A parent can link their children and get their invoices. Automatic approval of any link needs both the phone number and the email to match; otherwise staff decide.
- Q: When are stored payment records and photos deleted? → A: Now, with this change. They are no longer needed.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Get my invoice from my profile (Priority: P1)

A member opens their profile, sees the event with their games and the amount, and taps once to get the invoice. They save, print or share it, and show it at the venue.

**Why this priority**: This is the new system. Everything else only clears the way for it.

**Independent Test**: Sign in as a member with two games of 100 rupees each and get the invoice on a 360-pixel phone, in both languages.

**Acceptance Scenarios**:

1. **Given** a signed-in member with entries, **When** they open their profile, **Then** each event shows the number of games, the amount and one button for the invoice.
2. **Given** they tap the button, **When** the invoice opens, **Then** it shows the organizing body, event, date, venue, invoice number, name, village, each game with its fee, the total, where to pay, and that it is not a receipt. It never says paid or not paid.
3. **Given** a game is added or removed later, **When** they open the invoice again, **Then** the amount is new and the number is the same.
4. **Given** an entry that waits for approval, **When** they open the invoice, **Then** that game is marked as waiting and is not in the total.
5. **Given** all their games are free, **When** they open it, **Then** it is an entry slip with nothing to pay.
6. **Given** a captain, **When** they open the team, **Then** a team invoice lists every player with their fee, so one person can pay for all.
7. **Given** no internet, **When** they tap the button, **Then** they are told plainly that it needs internet, or they see the last copy with its date.

---

### User Story 2 - Link myself and my children (Priority: P1)

Someone signed up without signing in, or staff entered them. They sign in, see "Is this you or your child?" with the cards that fit, and tap. If phone number and email both match, it is approved at once and the invoice is there. If not, staff decide.

**Why this priority**: Most people in the event have no account linked. Without this, an invoice "in a few taps" fails for most of them. Until now staff approved every request.

**Independent Test**: Sign up two children without an account, giving a phone number and email. Sign in with that email, link both, and open both invoices without staff. Then try with a different email and see it wait for staff.

**Acceptance Scenarios**:

1. **Given** a sign-up made without signing in, **When** it is sent, **Then** the last screen shows the sign-up number, the total to pay, and "Sign in to get your invoice". It does not show an invoice.
2. **Given** a signed-in person whose phone number and email are both on a card, and whose name is alike, **When** they choose "This is me", **Then** the card and its entries are joined to their profile at once.
3. **Given** a signed-in parent whose phone number and email are both on a child's card, **When** they choose "This is my child", **Then** the child is linked at once. The child stays a separate person, and the parent sees the child's entries and invoice in their profile.
4. **Given** only one of the two matches, or one is missing, **When** they ask, **Then** the request waits for staff. They are told that staff will look at it, not what did not match.
5. **Given** a parent chooses "This is me" on a child's card by mistake, **When** phone and email match but the name does not, **Then** nothing is joined, and the request waits for staff.
6. **Given** a card that belongs to another account, **When** someone tries to link it, **Then** it is refused.
7. **Given** a linked child, **When** the parent or staff remove the link, **Then** the parent no longer sees the child's entries or invoice, and the child's entries stay as they were.
8. **Given** staff open the requests, **When** some were approved by the site, **Then** those are marked as automatic.

---

### User Story 3 - The site stops asking about payments (Priority: P1)

Nobody sees an upload, a payment status, a refusal or a paid mark any more. Organizers can correct entries without being stopped by an old payment.

**Why this priority**: The owner asked for it to be removed completely. Leaving half of it confuses people at the counter.

**Independent Test**: Go through every public, member and staff screen, printout and sheet in both languages and look for payment words. Remove an entry that was marked paid.

**Acceptance Scenarios**:

1. **Given** any person, **When** they use the site, **Then** no screen asks for a receipt or screenshot, or shows whether they paid.
2. **Given** an organizer, **When** they open the event, **Then** receipts, payment checking, money totals, paid marks and the payment choice are gone. Fees and payment instructions remain.
3. **Given** an entry that was marked paid, **When** staff remove it, move it to another game, or join two cards, **Then** it works without a payment question.
4. **Given** someone opens an old invoice link, receipt link or receipt print page, **When** it loads, **Then** they see a short explanation and a way to their profile, and no personal details.
5. **Given** a phone that was offline since before the change, **When** it comes back, **Then** its waiting changes are saved and none is lost because of a removed payment field.

---

### User Story 4 - The counter works from paper (Priority: P1)

The coordinator prints the cash sheet with everyone who has a fee. For each person they take the money, or look at the receipt the person shows, and write it down.

**Why this priority**: With payments off the site, the paper is the only record of the money.

**Independent Test**: Print the counter papers for a test event and handle ten people with the phones off: cash, a shown receipt, a captain paying for a team, someone not on the list, and someone with no fee.

**Acceptance Scenarios**:

1. **Given** the cash sheet, **When** it is printed, **Then** everyone with a fee is on it once, by village and name, with invoice number, games and amount, and empty columns for amount taken, cash or receipt shown, receipt number and signature.
2. **Given** players known only by name, **When** it is printed, **Then** they are on it too.
3. **Given** someone whose fee is waived, **When** it is printed, **Then** they are listed with "No fee", so that nobody asks them to pay.
4. **Given** the total at the bottom, **When** it is compared with the invoices, **Then** it is the sum of all fees expected, not of money received.

---

### User Story 5 - All papers to run the tournament (Priority: P2)

An organizer opens one page and prints everything needed to run the event with pen and paper, from sign-up to winners.

**Why this priority**: The paper kit exists (spec 032). It must stay complete when the payment papers change.

**Independent Test**: Print the full set and compare it with the table below.

| Step | Papers | Today | Change |
|---|---|---|---|
| Sign-up | Blank sign-up form, late request form | Ready | None |
| Arrival | Public name list, check-in list | Ready | None |
| Money | Cash sheet | Lists only people not marked paid | Lists everyone with a fee; new column for a receipt shown |
| Money | Day total sheet | Ready, blank | None |
| Money | Invoices, one or all | Shows paid and due | Amount only |
| Money | Paid and unpaid list | Built on payment status | Removed; the cash sheet takes its place |
| Money | Official receipts | Built on approved photos | Removed; the organizing body gives its own |
| Teams | Team sheets | Ready | None |
| Matches | Draws, day schedule | Ready | None |
| Scoring | Score cards, set sheets, innings sheets, race and round sheets | Ready | None |
| Cultural | Judge sheets, stage calling list | Ready | None |
| Results | Winners sheet, honors list | Ready | None |

**Acceptance Scenarios**:

1. **Given** an event, **When** the organizer chooses "Print everything", **Then** all papers marked for the desk, grounds, judges and stage print, with the counter's papers last.
2. **Given** the guide "run the event on paper", **When** it is read, **Then** it matches the papers, and no longer tells staff to type money into the site.

### Edge Cases

- A person linked to two sign-ups: both are joined into one profile and one invoice. The older number keeps leading to it.
- The fee of a game changes after an invoice was printed: the site's invoice shows the new amount and says that the fee changed. The counter goes by the cash sheet.
- A person withdraws from all games: the invoice says "Cancelled" and has no amount.
- One fee for a whole team: only the captain's invoice carries it, as today.
- An entry made at the counter on the day: it goes on an empty line of the cash sheet.
- A member who paid by transfer before the change: the invoice still shows the full amount. The invoice tells them to bring their receipt.
- An event that has already finished: its payment records and photos are deleted too. Its invoices stay.
- Two parents of one child: both can be linked.
- Someone types their own email in the public form for a person who already has a card: the email is not added to that card, so it cannot be used to claim it.
- The parent changes their phone number later: existing links stay.

## Requirements *(mandatory)*

### Functional Requirements

**Invoice**

- **FR-001**: The invoice MUST show the fee of each game and the total to pay. It MUST NOT show or suggest whether anything was paid.
- **FR-002**: The invoice MUST say that it is not a receipt, where to pay, and that a person who already paid should bring their receipt.
- **FR-003**: A person MUST have one invoice per event. Its number MUST stay the same when entries change, and numbers already given out MUST stay valid.
- **FR-004**: Fees MUST be worked out as today: per person and game, per entry, or one per team, with free games at zero.
- **FR-005**: Anyone who has signed in MUST be able to make an invoice for themselves and for each linked child, from their profile, in at most two taps after opening it.
- **FR-006**: The server MUST refuse an invoice to anyone else, except staff who may see the event's participants. Hiding the button is not enough.
- **FR-007**: Old private invoice links MUST NOT show an invoice any more. They MUST lead to sign-in.
- **FR-008**: The member MUST be able to save, print and share the invoice.

**Linking and people without an account**

- **FR-009**: A signed-in person MUST be able to ask to link a card as themselves or as their child. The site MUST approve by itself only when the phone number and the checked email of their account are both the same as on the card. For "This is me" the name MUST be alike too. Everything else MUST wait for staff.
- **FR-009a**: The answer MUST NOT say what did not match, and tries MUST be limited.
- **FR-009b**: A child's card MUST be linked, not joined. The parent and staff MUST be able to remove the link.
- **FR-009c**: Automatic approvals MUST be kept in the history and marked for staff.
- **FR-009d**: The public sign-up MUST offer an optional email, saying why it helps. It MUST be saved only on a card made by that sign-up, never on a card that already existed.
- **FR-009e**: After signing in, a person MUST be shown the cards where both phone number and email match, and only those, so that they need not search.
- **FR-010**: Signing up MUST stay open to everyone. Someone without an account MUST see their number and the total, and how to get an invoice.
- **FR-011**: Staff MUST be able to find anyone by name, village, phone or number, and print their invoice.

**Removal**

- **FR-012**: Uploading, checking, approving, refusing and cancelling receipts MUST be removed, for members and staff.
- **FR-013**: Paid marks, payment notes, money totals, the paid and unpaid list, the payment export and the official receipt MUST be removed, along with the event's payment choice.
- **FR-014**: Payment status MUST disappear from the participant list, "my entries", the people page, all sheets and all printouts. The people page and its sheet keep the fee.
- **FR-015**: No action on an entry, pair, team, person, game, group or import MAY depend on a payment.
- **FR-016**: Changes waiting on offline phones MUST still be accepted after the update.
- **FR-017**: Fee settings, payment instructions, proof photos of nominations, and the linking of cards MUST keep working. They share code with the parts being removed.

**Stored records**

- **FR-018**: Dropped on 2026-12-22. The owner does not need a list of the old payments.
- **FR-019**: Stored payment records and photos MUST be deleted by this update. Invoices, fees and entries MUST NOT be touched by it.
- **FR-020**: Past entries in the change history MUST stay.

**Papers and general**

- **FR-021**: The cash sheet MUST list everyone with a fee and everyone whose fee is waived, as in Story 4.
- **FR-022**: The paper kit MUST match the table in Story 5, and the paper guide MUST be updated.
- **FR-023**: Phone, father's or husband's name, address, email, age, birth date and district MUST NOT appear on an invoice. Tests MUST prove it.
- **FR-024**: All texts MUST be in Hindi and English, in plain words, and usable on a 360-pixel phone.

### Key Entities

- **Member**: anyone who has signed in.
- **Link to a child**: a member and a card, who approved it and when, and whether the site did it by itself.
- **Invoice**: one per person and event, and one per team. Has a number and its owner. Amounts are worked out when it is opened.
- **Fee**: belongs to a game, with the rule for who owes it.
- **Sign-up**: what someone sent in the public form. Holds the phone number and, if given, the email.
- **Removed**: receipt, people covered by a receipt, payment status, paid mark, payment choice.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A member gets from their profile to their invoice in at most two taps and 10 seconds on a mid-range phone.
- **SC-002**: A person who gave their phone number and email in a sign-up without an account has their invoice within 3 minutes of starting to sign in, without staff.
- **SC-002a**: No card is linked without staff when the phone number or the email differs or is missing.
- **SC-003**: No payment status, upload or paid mark is found on any screen, printout or sheet, in both languages.
- **SC-004**: The total of the cash sheet equals the sum of all invoices of the event.
- **SC-005**: At the counter, a person with an invoice is found on the cash sheet in under 20 seconds.
- **SC-006**: A visitor or another member who tries to open someone's invoice is refused every time.
- **SC-007**: No entry, person, invoice number or waiting offline change is lost by the update.

## Assumptions

- Coordinators take the money and give the organizing body's own paper receipt.
- The live event stays open during the change, and invoice numbers already given out are in use.
- Paying online on the site stays out of scope.
- The home server's normal backup is the only copy of the old payment records after the update.
- "Benefits of our memberships" means the invoice for now. Other benefits need their own spec.

## Order of release

One update, before the event: the invoice in the profile, the links, the new cash sheet, the removal from all screens, and the deletion. [Spec 035](../035-fee-waiver-for-honorees/spec.md) follows in the same pull request or right after it.

## Out of scope

- A membership fee, membership levels or membership cards.
- Any record of money received.
