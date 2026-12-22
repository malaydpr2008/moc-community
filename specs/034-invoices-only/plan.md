# Implementation Plan: Invoices only, no payment tracking

**Date**: 2026-12-22 | **Spec**: [spec.md](spec.md) | **Today's code**: [analysis.md](analysis.md)

## Approach

1. **Move first, without changing behavior.** Fee rules go to `events/services/fees.py`, the photo cleaner to
   `core/private_images.py`, and the "person behind a team name" helper to `events/services/team_people.py`.
2. **Remove.** Payment services, views, addresses, serializers, admin pages, screens, print pages, texts and tests.
3. **Add.** Links to children, automatic approval, the email in the sign-up form, invoices in the profile.
4. **Delete the data** in a migration, with the photo files.

## Data

| Change | Notes |
|---|---|
| Delete `PaymentReceipt`, `PaymentReceiptTarget`, `EntryPaymentStatus`, `ParticipantPaymentStatus`, `Festival.payment_mode` | One migration. `private_receipt_upload_to` stays importable for old migrations |
| Delete `private/receipts/` in media | After the transaction commits. A missing folder is not an error |
| New `GuardianLink`: guardian, child, who approved it, automatic or not, when | One row per pair of people. Moves along when two cards are joined |
| `IdentityClaimRequest.relation`: self or child; `auto_approved` | Old requests are "self" |
| `RegistrationRequest.email` | Private field, optional |

History entries, fees, payment instructions, invoice numbers and entries are not touched.

## Automatic approval (decision 0005)

One function decides, in `accounts/services/auto_approval.py`, so that no second rule can grow elsewhere:

- phone: both filled in and equal after the usual cleaning of the number;
- email: `user.email` of the account and `email` of the card, both filled in and equal without regard to capitals;
- for "self", also the name alike by `name_match`;
- the card has no account and is not deleted.

Asking and approving run in one transaction with the card locked. The answer to the person is "approved" or "waiting".

## Addresses

| Address | Change |
|---|---|
| Receipts, reconciliation, export, fee register, invoice photo, paid, undo, money totals (13) | Removed. They answer 404 |
| Invoice by private link | Removed, with its secret. The web page at the old address explains it and offers sign-in |
| My invoice | New: for me or a linked child, signed in only |
| "It's me" | Takes the relation; may answer approved at once |
| Cards that fit me | New: only cards where both facts match |
| Linked children | New: list and remove |

## Offline

Phones that have not updated may still send `confirm_payment`. The server ignores it and saves the change.

## Checks

API tests on SQLite and the deletion on PostgreSQL 17, web types, lint, texts, unit tests and build, and a browser run at
360 px in both languages. Tests that also cover other behavior are rewritten, not deleted.
