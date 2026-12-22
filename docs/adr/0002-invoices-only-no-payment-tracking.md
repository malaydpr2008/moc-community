# 0002: The site gives invoices and does not track payments

**Status**: Invoices replaced by [0012](0012-no-invoices.md) and fees by [0013](0013-no-fees.md); the site still never
records payments. Accepted 2026-12-22 (owner). Built by [spec 034](../../specs/034-invoices-only/spec.md).

**Replaces**: receipt upload and approval (specs 027, 028, 029), paid marks and money totals (spec 032 FR-008, FR-032,
FR-033), the screenshot on the invoice (spec 033 FR-002 to FR-006).

## Context

People pay coordinators by WhatsApp transfer or in cash at the venue. The organizing body takes the money and gives its
own paper receipt. The site never handled money, yet it grew a second set of books beside it: photos to upload, staff to
approve them, paid marks, refusals, cancellations, corrections and totals.

- It can never be right. It only knows what somebody typed or uploaded.
- It has two places to cancel a payment. A payment proved by a photo cannot be taken back on the invoice screen, only on
  the receipts screen. The owner ran into this on 2026-12-22.
- It holds photos of payments, which are private data we do not need.
- It reaches into unrelated work: removing an entry, joining two cards, moving to another game, making pairs, undoing an
  import and offline sync all stop to look for payments.

## Decision

1. The site works out the fee and gives an **invoice** with the amount. That is all it knows about money.
2. Nobody uploads a receipt. No screen, list or sheet says who has paid.
3. The venue coordinator takes the money, or looks at the receipt a person shows, and writes it on the **printed** cash
   sheet.
4. Fee settings stay: the fee of each game, per person or per team, and the payment instructions.
5. Stored payment records and photos are deleted together with the screens. The owner confirmed on 2026-12-22 that they
   are no longer needed.

## Alternatives considered

- **Keep a simple "paid" tick.** Less work, but it is still a second set of books, and people would ask why it is wrong.
- **Hide the screens and keep the rules.** The hidden rules would still block removing an entry or joining two cards.
- **Pay online on the site.** Out of scope since the first version, and the money is not ours.

## Consequences

- Good: far less to build, test and explain; fewer private photos; entries can be corrected freely.
- The site can no longer answer "who has not paid?" or "how much came in?". Only the paper cash sheets can.
- Someone who paid early still sees the full amount on the invoice and must bring their receipt.
- Deleting is final. The update that removes the screens also removes the records and photos from the live site.
- Going back would mean building it again. The old code stays in the Git history.
