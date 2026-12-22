# Implementation Plan: Registration ready for the public, invoices, fun games, paper kit, live volleyball

**Branch**: `feat/spec-032-registration-payment-readiness` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Summary

Three releases, each its own pull request, merged only on the owner's yes.

| Release | Pull request | Contents |
|---|---|---|
| A | `feat/spec-032-a-registration` | Organizer name, fun games, invoice, safe sign-up, team sign-up, open and close |
| B | `feat/spec-032-b-paper-kit` | Missing papers, marking invoices paid, totals |
| C | `feat/spec-032-c-volleyball` | Point-by-point volleyball |

Built on: Django REST API, Next.js app, Dexie, PostgreSQL 17, browser printing. No new dependency is needed.

## Constitution check

| Principle | How it is met |
|---|---|
| Offline first | Volleyball points save on the phone first and sync later. Sign-up needs the server, keeps its answers on the phone and says so. Marking paid needs the server; the printed cash sheet is the offline path |
| Privacy | The invoice link is unguessable, answers with `private, no-store` and is never cached. A leak test for each new view |
| Permissions | Marking paid: the same staff who review sign-ups. Undoing it: Organizers and Admins |
| No fixed names | Organizer name and games are data. No name in code, tests or starter files beyond general game kinds |
| Two languages, simple use | Every text in `en.json` and `hi.json`; 48 px targets; 16 px text |

## Decisions

1. **Organizer name on the event**: `Festival.organizer_name` and `organizer_name_hi`. One shared `DocumentHeader` web
   component prints it with the logo, falling back to the site's name. All print screens use it.
2. **Payment setting**: `Festival.payment_mode` with `CASH_AT_VENUE` (default) and `PAYMENT_PHOTO`. The API refuses new
   photos in cash mode; the web hides the upload. Old photos and their staff screens stay.
3. **Fee per player**: no change in billing code. `PER_ACTIVITY` already charges each player and each partner. `PER_TEAM`
   stays as an option that is off.
4. **Fun game**: a new value `FUN` in `ActivityModule.Kind`. `services/caps.py` skips it in both limits, whatever
   `counts_toward_cap` says. `is_cultural_module` must return false for it, because a fun game may use the
   `PARTICIPATION` style. New fun games start with one open group in `DIRECT_PODIUM` format, no maximum and fee 0.
5. **Invoice**: a new `EntryInvoice` model: event, number, secret token, and exactly one owner (a member, a team entry, or
   a waiting request). It stores no amounts. Lines and state are worked out from active entries, fees and
   `EntryPaymentStatus`, so it cannot disagree with the fee list. When a request is approved or joined to a person, its
   invoice moves to that person; if they already have one, the old link opens the kept invoice.
6. **Paid mark**: `EntryPaymentStatus` gains `paid_by` (`CASH`, `ONLINE` or empty) and `paper_receipt_number`.
   Marking an invoice paid sets every unpaid line on it in one transaction. The team invoice skips players who are already
   paid. Paid amounts come from the saved fee, so a later fee change does not alter them.
7. **Totals**: reconciliation adds up paid lines, not receipts only. Players known only by name are counted as owing. They
   get a guest card when their payment is recorded, as today.
8. **No double entries**: the submit step locks the event's row for the time it checks and saves, so limits hold and
   repeats are seen. The form's one-time key is made when the form opens and kept until a success. Checked on PostgreSQL,
   because SQLite does not test locks.
9. **Robot trap**: a filled hidden box no longer returns a false success. The request is saved as waiting with a warning,
   and staff decide.
10. **Request limits**: per address raised to 60 a minute, with a second limit per phone number of 30 an hour, so one helper can enter many relatives. The values
    are settings, tested against SC-003.
11. **Team sign-up**: request items gain `team_mode` (`HAVE_TEAM`, `FIND_TEAM`), `team_name` and `team_players`. "Find me a
    team" creates a waiting player, not a `Team`. Staff build teams from that list with the existing team entry services.
12. **Late requests**: after closing, the same form saves requests marked late. They are never added automatically.
13. **Signed-in member**: the API uses the signed-in profile when the person signs up themselves, never for someone else.
14. **Volleyball**: points are a list in `score_payload` (`points`, `rally_setup`), like cricket's balls. It reuses the one-Scorer
    hold, the coalesced outbox save and the 12-second live address. Python and TypeScript replay the same scripted matches.
    It is switched on per game with `template_config.rally_scoring`; no new table.

## Data changes

| Migration | Release | Change |
|---|---|---|
| `0034` | A | `Festival.organizer_name`, `organizer_name_hi`, `payment_mode`; `Kind.FUN`; `EntryInvoice`; `RegistrationRequest.is_late`; `ActivityModule.on_entry_form`; no cultural limit by default for new events |
| `0035` | B | `EntryPaymentStatus.paid_by`, `paper_receipt_number`, `paid_at` |

Both only add. Invoices for the 169 existing entries are made when first opened or printed, not in the migration.
New private names go into `PRIVATE_FIELDS`: the invoice token and `paper_receipt_number`.

## Risks

- **Time**: the last date in the notice is 23 December. The live settings in gaps.md section A can be fixed today without
  this release. If Release A is late, people can still sign up, and invoices can be printed later for everyone.
- **Hot path**: the event row lock makes sign-ups wait in line. The load test must show that 300 in 10 minutes is no problem.
- **Existing payments**: people may already have paid online. They must be marked paid before invoices are given out.
