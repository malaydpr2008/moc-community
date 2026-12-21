# Quickstart Validation Guide: Spec 029 — Verified Online Payment Receipts, Reconciliation & Offline Fee Register

**Feature**: `029-verified-payment-receipts` | **Date**: 2026-12-21

## Prerequisites

- Spec 028 implemented and migrated (`events.0028_pre_event_fees_nominations`), plus Spec 029 migration applied (`events.0029_verified_payment_receipts`).
- OpenAPI schema & TypeScript client regenerated (`& "C:\Program Files\Git\bin\bash.exe" scripts/api-schema.sh`).

## Automated Quality Gates

Run from `z:\moc-community` (PowerShell 5.1):
```powershell
& "C:\Program Files\Git\bin\bash.exe" scripts/check-fixed-names.sh
Push-Location apps/api; uv run ruff check .; uv run ruff format --check .; $env:DJANGO_SETTINGS_MODULE="config.settings.test"; uv run python manage.py makemigrations --check --dry-run; uv run pytest -q; Pop-Location
pnpm --filter @moc-community/api-client typecheck
pnpm --filter web check:i18n; pnpm --filter web test; pnpm --filter web lint; pnpm --filter web typecheck; pnpm --filter web build
```

## End-to-End Validation Scenarios

### Scenario 1 — Official Payment Receipt Generation & Privacy Isolation (US1, Q1: A, Q2: A)
1. Upload an online payment screenshot covering 2 paid games (₹100 each) for a signed-in participant (or family).
2. In Event Manager → **Requests → Payment Receipts**, open the pending receipt → verify the **Verified Amount** field auto-prefills `200`, confirm/adjust if needed, and click **Approve**.
3. As the **signed-in covered participant**, open the Participant Sheet → **My Entries & Status** → click **View / Print Receipt** → confirm clean bilingual receipt displays `PAY-XXXXXX`, covered names & villages, itemized games & fees, verified total `₹200`, verifier name, and date.
4. While **signed out** and while signed in as an **unrelated member**, request `GET /api/v1/payment-receipts/<id>/official/` and visit `/events/<slug>/receipts/<id>/print` → confirm **`403`** / access denied with zero data leaked.

### Scenario 2 — Reconciliation Dashboard, Auditable Revocation & Accounting Export (US2, Q3: A)
1. Approve receipts across 2 activities and 2 organizers.
2. Sign in as a **Member Manager** → verify `GET /payment-reconciliation/`, `POST /void/`, and `GET /exports/payment-reconciliation.xlsx` all return **`403`** (Q3: A).
3. Sign in as a **Festival Organizer** → open **Payment Reconciliation** → confirm exact totals by activity and by verifying organizer, and download `payment-reconciliation.xlsx` (verify both `Receipts` and `Activity Summary` sheets).
4. Click **Revoke Verification** on one verified receipt with reason `"Duplicate screenshot"` → confirm receipt status becomes `VOIDED`, opening its official receipt displays the unmistakable **VOID / REVOKED** stamp with reason, the uncovered game reverts to `UNVERIFIED`, reconciliation totals decrease accurately, and `HistoryEntry("event.payment_receipt.voided")` is recorded.

### Scenario 3 — Offline-Ready Printable Fee Verification Register (US3, Q3: A)
1. As a **Member Manager** or **Festival Organizer**, open `/work/events/<slug]/print-fee-register`.
2. Switch between **Player A–Z**, **Village / Unit**, and **Activity** groupings and `EN` / `HI` / `EN + HI` language modes.
3. Confirm every paid game displays its verified receipt code (`PAY-XXXXXX`), unpaid games display remaining fee due, free games display `Free`, and a blank **Entry Verified** column renders cleanly for A4 printing.
4. While signed out or as a regular **Member** or **Scorer**, attempt to access `GET /fee-verification-register/` and `/work/events/<slug]/print-fee-register` → confirm **`403`** / blocked.
