# Implementation Plan: No fee for people honored for studies or achievements

**Date**: 2026-12-22 | **Spec**: [spec.md](spec.md) | **Decision**: [0004](../../docs/adr/0004-honored-people-pay-no-fee.md)

## Approach

A waiver is a row for one person in one event. No amount is stored: like all fees since spec 034, what a person owes is
worked out each time, and the waiver is one more input of that calculation. So every screen and paper agrees.

## Data

`FeeWaiver` in `events`: event, person, reason, short text, nomination, given by, when.

- One row given by staff for each person and event, and one row for each approved nomination. The person owes nothing
  while at least one row exists, so ending one reason leaves the others.
- Reasons for staff: studies, achievement, other (needs a text). "Approved nomination" is set only by the approval.
- The migration also frees the people of nominations that were approved and linked before this existed.

## Rules

| Where | Rule |
|---|---|
| `events/services/fees.py` | The only place that turns a waiver into zero |
| One fee for each player | Only the freed person's share is zero |
| One fee for the whole team | A freed person never carries it. Next is a player with a card, then one known only by name. All freed: no fee |
| Nominations | `follow_nomination` runs after each review: it gives, moves or ends the waiver of that nomination |
| Joining two cards | The waiver of either stays, and the nomination points to the kept card |
| Undoing an import | A freed person's card stays, so that the waiver is there when the corrected sheet comes |
| Awards | Never looked at |

## Who may do and see what

- Giving and taking back: organizers of the event. Member managers see the reason on the people page, but cannot change
  it there. Whoever may review nominations frees a person by approving one, as FR-004 asks.
- The person, their captain and the cash counter see "No fee". The API sends them a yes or no, never the reason.
- History keeps who, when and the kind of reason. The typed text is not copied.

## Addresses

| Address | Use |
|---|---|
| `POST festivals/<slug>/people/fee-waivers/` | Give, or change the reason |
| `DELETE festivals/<slug>/people/fee-waivers/<member>/` | Take back |

Both answer with the people page. Invoices, cash sheet and "my entries" get a `waived` or `no_fee` flag. The public
sign-up options stay the same for everyone; the form asks "my entries" about the signed-in person, uncached.

## Also changed

- The participant list and its print had a column with the fee of the game beside each name. It would show ₹100 beside a
  freed person, so it is gone. Amounts are on the invoice and the cash sheet.
- A team known only by typed names was charged once on the cash sheet and once for each name on its invoice, when the
  fee is for the whole team. Both now say one fee.

## Checks

API tests on SQLite, the migration on PostgreSQL 17, web types, lint, texts, unit tests and build, and a browser run at
360 px in both languages.
