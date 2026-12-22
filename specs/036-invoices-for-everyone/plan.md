# Implementation Plan: Invoices for everyone

**Date**: 2026-12-22 | **Spec**: [spec.md](spec.md) | **Decisions**: [0006](../../docs/adr/0006-we-manage-the-event.md), [0007](../../docs/adr/0007-invoices-for-everyone.md)

## Approach

The invoice of spec 034 stays as it is. New is a public address that opens it by person number (spec 037) or team entry.
It returns the same data as before, which never held private details.

## Addresses

| Address | Opens for | Shows |
|---|---|---|
| `GET festivals/<slug>/invoice/?person=P-0427` | Everyone | That person's approved entries |
| `GET festivals/<slug>/invoice/?registration_id=…` | Everyone | The invoice of that team |
| `GET festivals/<slug>/my-invoice/` | The signed-in person, or a linked parent | The same, and what still waits for approval |

- Unpublished events: only their staff. A wrong number and a person without an entry get the same answer (404).
- 120 a minute for each address (`public_invoice`), `noindex` and `no-store`.
- The page is `/events/<slug>/invoice?person=…` or `?team=…`. The public Excel list has a link to it in each row.

## The empty amount

A freed person has the state `OPEN` and `amount_open` instead of the earlier `waived` flag, on the invoice, the team
invoice, the total and the last page of a sign-up. The paper has `₹ ________` there. Nothing says why. If a teammate
carries the one fee of the team, the team's amount stays.

Staff still see "No fee" with its reason on the people page. The cash sheet has an empty amount too.

## The platform line

- `SiteSettings` has `platform_line_en/hi` and `purpose_en/hi`. The first texts are the defaults, and Admins can
  change them.
- `lib/share-text.ts` makes every shared message, so that none forgets the line. An empty line leaves no gap.
- `DocumentFooter` puts it at the bottom of every printed paper. It adds no pages to the paper pack.
- A link preview has one short description: it ends with the line, and the text before it is cut to fit.

## Checks

API tests on SQLite, migrations on PostgreSQL 17, web types, lint, texts, unit tests and build. Browser run at 360 px in
both languages as visitor, member and organizer. Invoice and paper pack printed as A4.
