# What exists today: payments, invoices and members

Read on 2026-12-22 on `main` (`57a283a`). One flow was also run in a test with made-up people. Requirement numbers are from [spec.md](spec.md).

## The cancelled payment

Reproduced in a test:

| Step | Invoice shows |
|---|---|
| Mark paid at the counter, then take it back | Not paid, 200 due. Works |
| Send a photo, staff approve it | Paid |
| "Take back paid mark" on the invoice screen | **Refused** (`nothing_to_undo`). Still paid |
| Cancel the receipt on the receipts screen | Not paid, 200 due. Works |

The invoice screen shows the button for every paid invoice, but `undo_paid` in `cash_desk.py` skips payments proved by a photo. FR-012 and FR-013 remove both screens, so it is not repaired separately.

## Can be removed

| Part | Where | Size |
|---|---|---|
| Receipts, approval, cancellation, reconciliation, fee register | `events/services/payment_receipts.py` | about 2,700 lines, see "Must be kept" |
| Paid marks and money totals | `events/services/cash_desk.py` | 410 lines, the cash sheet stays |
| Payments following a person or an entry | `member_payments.py`, `entry_moves.py`, `pairing.py`, `guests.py` | parts |
| Screens: receipts, reconciliation, upload, official receipt, fee register, paid mark, money, invoice photo, and three print pages | `apps/web` | about 5,700 lines |
| Tests of the above | `events/tests` | most of ten files, 6,500 lines |
| API addresses | receipts (6), reconciliation, its export, fee register, invoice photo, paid, undo paid, money totals | 13 |

## Must be kept, though it lives in the same files

| Piece | Used by |
|---|---|
| `effective_fee_billing_basis`, `is_team_fee`, `team_payer_id` | Invoices, sign-up totals, cash sheet |
| `sanitize_private_image` | Proof photos of nominations |
| `profile_for_team_member` | People page, participant list |
| Clearing answers when an entry moves to another game | `entry_moves.py` |

First step of the build: move these to their own files, with no change in behavior.

## Where payments block or change other work

| Action | Today | Requirement |
|---|---|---|
| Remove an entry | Asks for a confirmation, then withdraws it instead of removing it | FR-015 |
| Undo a sign-up, join it to another person | Same question | FR-015 |
| Delete a game or a group | Refused when any payment exists | FR-015 |
| Change a fee rule | Refused or asks when someone paid | FR-015 |
| Undo an import | Keeps entries that are paid | FR-015 |
| Rejoin after withdrawing | Moves the old payment back | FR-015 |
| Offline removal | Sends `confirm_payment` | FR-016: accept and ignore it |

## Members and invoices

| # | Finding | Requirement |
|---|---|---|
| M1 | No "member" status exists. There is an account linked to a card, or a card without an account | FR-005: anyone who signs in |
| M2 | The profile page already has an invoice button per event (`my-entries-card.tsx`), but it shows no amount and only leads to the private link | FR-005 |
| M3 | The invoice opens for anyone with the link, signed in or not (`InvoiceByTokenView`) | FR-006, FR-007 |
| M4 | The public sign-up shows the invoice at the end (`signup-done.tsx`) | FR-010 |
| M5 | A signed-in person who signs up themselves gets the entry on their own profile | Keep |
| M6 | Someone who signed up without an account needs a claim code from staff, or a request that staff approve | FR-009 |
| M7 | People entered from a sheet have no account. How many of the live event's people have one cannot be seen from outside | FR-009 |
| M8 | Invoices store no amounts, so removing payments does not change their numbers or their owner | FR-003 |
| M9 | The email of an account is checked by the main site and copied at each sign-in (`accounts/adapters.py`). The phone number is typed by the person | FR-009: compare `User.email`, not `MemberProfile.email` |
| M10 | The public sign-up has no email field. The sheet for bulk import has one | FR-009d |
| M11 | Joining a card to an account cannot be undone | FR-009b: a child is linked, not joined |

## Risks

- **Time.** Entries close on 23 December and the event is on 2 and 3 January. The removal touches entry, sync and import code that people are using now.
- **Older app versions on phones.** They may call removed addresses for a while. These must answer plainly and not break the page.
- **People who already paid.** After the switch the site no longer knows them. They must bring their receipt.
- **Few automatic approvals at first.** Cards made before this change mostly have no email, so their requests wait for staff.
