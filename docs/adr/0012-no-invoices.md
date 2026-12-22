# 0012: The site gives no invoices

**Status**: Accepted 2026-12-22 (owner). Points 3 and 4 about the cash sheet and fees: replaced by
[0013](0013-no-fees.md). Built together with the front section of
[spec 038](../../specs/038-public-site-redesign/spec.md).

**Replaces**: [0007](0007-invoices-for-everyone.md), and in [0002](0002-invoices-only-no-payment-tracking.md) the part
that says that the site gives an invoice. The other part of 0002 stays: the site never records who has paid.

## Context

The site took no money and recorded no payments, so its invoice was only a paper with the fee on it. The owner said on
22 December 2026 that the plans have changed: invoices must not be mentioned any more and are removed completely. The
paperwork for the games stays.

## Decision

1. There is no invoice page, link, number, share text or sheet column, for visitors, members or staff.
2. The stored invoice numbers are deleted. They held no amounts and no payments.
3. The papers for running the event stay: forms, name lists, check-in, team sheets, draws, schedules, score sheets, judge
   sheets, winners, and the cash sheet with the day total for the organizer's own counter.
4. The fee of a game stays visible where people choose games, with the words that the organizer takes the money.
5. A person is found by the permanent person number (0008), also on the cash sheet.
6. The profile still shows linked children, entries that wait for approval, and cards that fit the account (0005).

## Alternatives considered

- **Hide the links and keep the pages.** Old links would still open invoices, and unused code would have to be tested.
- **Remove the fees too.** The fee list helps people before they send a form, and the counter needs its sheet. The owner
  asked only for the invoices to go.

## Consequences

- Links to invoices that were already shared lead to the person's page, or to the list of participants.
- Excel sheets saved earlier with an "Invoice No." column can still be brought in. The column is ignored.
- Deleting is final: the numbers cannot be brought back, except from a backup of the database.
