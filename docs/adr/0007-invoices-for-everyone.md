# 0007: Everyone can open and print any player's invoice

**Status**: Replaced by [0012](0012-no-invoices.md). Accepted 2026-12-22 (owner). Built by [spec 036](../../specs/036-invoices-for-everyone/spec.md).

**Replaces**: [0003](0003-invoices-are-for-members.md), where an invoice was a benefit for members.

## Context

Decision 0003 was made to give membership a value. But 100 of 101 people on the live list have no account, so almost
nobody could open an invoice. The site takes no money and does not record payments (0002), so an invoice proves nothing
and opens no door.

## Decision

1. Each person on the public list has an "Invoice" link. No sign-in is needed.
2. The invoice shows only what the public list shows, plus the fee: name, village, games, team, amount.
3. Phone, email, birth date, age, father's name and district are never on it.
4. Where a person was freed from the fee (0004), the invoice says nothing about it. The amount is an empty space, and the
   event organizer fills it in.
5. Changing anything still needs the permissions of today.

## Alternatives considered

- **Invoice after typing the mobile number.** Many entries have no number, so many people would be locked out.
- **Private links sent by staff.** More work for staff for a paper with nothing private on it.

## Consequences

- An empty amount can still make someone curious. It gives no reason, and the organizer can write any amount.
- The cash sheet for the organizers keeps "No fee", because it is their own list.
- Anyone can print someone else's invoice. It says that it is not a receipt.
- Decision 0005 stays: linking a card to an account still needs phone and email to match.
