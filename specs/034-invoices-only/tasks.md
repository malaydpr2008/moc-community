# Tasks: Invoices only, no payment tracking

Requirement numbers are from [spec.md](spec.md).

## Prepare

- [x] T001 Move the fee rules, the photo cleaner and the team-person helper to their own files (FR-017)

## Remove payments, API

- [x] T002 Payment services, views, addresses, serializers and admin pages (FR-012, FR-013)
- [x] T003 Entry, pair, team, person, game and import actions no longer look at payments (FR-015)
- [x] T004 Participant list, "my entries", people page and sheets without payment status (FR-014)
- [x] T005 Accept and ignore the old payment field from offline phones (FR-016)
- [x] T006 Migration: delete payment records, photos and the payment choice (FR-019, FR-020)

## Invoice and links, API

- [x] T007 Invoice without paid or due; signed-in person and staff only; old links lead to sign-in (FR-001 to FR-007, FR-023)
- [x] T008 One rule for automatic approval, with tests for each half that does not match (FR-009, FR-009a)
- [x] T009 Link to a child: ask, approve, list, remove (FR-009b, FR-009c)
- [x] T010 Email in the public sign-up, only on new cards (FR-009d)
- [x] T011 Cards that fit me (FR-009e)
- [x] T012 Cash sheet lists everyone with a fee (FR-021)

## Web

- [x] T013 Remove the payment screens, print pages and texts (FR-012 to FR-014)
- [x] T014 Invoice and linked children in the profile (FR-005, FR-008)
- [x] T015 "Me or my child" question, automatic answer, and the staff list (FR-009 to FR-009e)
- [x] T016 Sign-up form and its last screen (FR-009d, FR-010)
- [x] T017 Cash sheet, invoice paper, printing page and the paper guide (FR-002, FR-021, FR-022)

## Finish

- [x] T018 All checks, deletion tried on PostgreSQL, browser run at 360 px in both languages (SC-001 to SC-007)
