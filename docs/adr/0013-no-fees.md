# 0013: The site does not mention fees

**Status**: Accepted 2026-12-22 (owner). Built with [spec 045](../../specs/045-no-fees/spec.md).

**Replaces**: [0004](0004-honored-people-pay-no-fee.md); in [0002](0002-invoices-only-no-payment-tracking.md) and
[0012](0012-no-invoices.md) every part about fees, the cash sheet and the day total. What stays from 0002: the site never
records who has paid.

## Context

After the invoices were removed, the site still showed the fee of each game, a sum after an entry, a cash sheet for the
counter and marks for people who pay nothing. The owner said: "can we stop mentioning fee at all every place? its not our
job." The site is a platform for managing the event. Money is between people and the event organizer.

## Decision

1. No page, form, message, Excel sheet, printed paper or reply of the server mentions a fee, an amount, a payment or cash.
2. Stored fee amounts, how they were counted, fee instructions, and "pays no fee" marks with their reasons are deleted.
3. The site does not say "free" either. It says nothing about money.
4. Old Excel sheets with fee columns can still be brought in. Those columns are ignored.
5. An organizer who wants to announce a fee can write it as a normal notice, in their own words.

## Alternatives considered

- **Hide the amounts and keep the data.** Unused data about who pays nothing, and why, is a privacy risk without any use.
- **A switch for each event.** Other events may want fees one day, but every switch has to be tested and explained. It can
  be built again if somebody really asks for it.

## Consequences

- Deleting is final. Only a backup of the database has the old amounts and marks.
- People will ask the organizer about money. The contacts on the event page answer that.
