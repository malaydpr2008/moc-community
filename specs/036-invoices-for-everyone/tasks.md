# Tasks: Invoices for everyone

Requirement numbers are from [spec.md](spec.md).

## API

- [x] T001 Public invoice by person number or team, with limit, `noindex` and `no-store` (FR-001, FR-004, FR-007)
- [x] T002 Test that no private field and no reason is in any public invoice (FR-003, SC-003)
- [x] T003 Empty amount for freed people, on lines, totals, team invoice and sign-up (FR-012)
- [x] T004 Link and person number in the public Excel list (FR-001)
- [x] T005 Platform line and purpose in the site settings, with first texts (FR-009)

## Web

- [x] T006 Invoice page for everyone, with a way back to the list (FR-001, FR-008)
- [x] T007 Invoice link in the card view and the table view (FR-002)
- [x] T008 Invoice paper: empty amounts, person number, who sets the fee, platform line, "not a receipt" (FR-005, FR-011 to FR-013)
- [x] T009 Staff page: find by person number, print a filtered list, send one by WhatsApp (FR-006)
- [x] T010 Platform line in shared messages, link previews and the draw picture (FR-010, SC-004)
- [x] T011 About page, footer and settings page (FR-009)
- [x] T012 Platform line at the bottom of all printed papers (FR-011)

## Finish

- [x] T013 All checks, migrations on PostgreSQL, browser run at 360 px in both languages, A4 print
- [ ] T014 On the live site: open three invoices without signing in, and send one to a phone (SC-001, SC-002)
