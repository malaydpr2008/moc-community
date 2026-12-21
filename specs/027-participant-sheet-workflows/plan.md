# Implementation Plan: Participant Sheet Bilingual Search, Partner Matching, Identity Claims, Payment Receipts & Direct Admin Edits

**Branch**: `027-participant-sheet-workflows` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/027-participant-sheet-workflows/spec.md`

## Summary

Spec 027 upgrades the Spec 026 Participant Sheet into a complete bilingual, self-service + admin-friendly event roster workflow:
1. **Bilingual EN/HI Participant Data & Cross-Script Search (US1, Q1: A)** — Additive `full_name_hi` / `village_unit_hi` on `MemberProfile` and `name_hi` on `Team`, language-aware display with automatic fallback, cross-script search regardless of active locale, combined EN/HI Excel import, and a staff Translation Sheet export + duplicate-safe `enrich` import mode (plus syncing the external Excel generator format guide).
2. **Guided Doubles Partner Matching & Mutual Match Highlight (US2)** — In-drawer picker of other active unpaired players in the exact same Doubles category alongside custom partner name entry and a "Looking for a partner" toggle, batched Mutual Match highlighting in staff review, and atomic one-tap pair formation on approval.
3. **Authenticated Withdrawal Guard & Highlighted Action Controls (US3)** — Server + UI sign-in enforcement for withdrawal requests (`401 login_required_for_withdraw` for guests; self vs on-behalf badge for staff) and high-contrast visual separation for the **Suggest Edit** button on both Card View and Sheet View.
4. **"It's Me" Identity Claim & Top "My Entries & Status" Strip (US4)** — New `IdentityClaimRequest` (`CLM-XXXXXX`) with side-by-side staff review, hardened atomic guest profile merge, conflict auto-closure, and a signed-in personal status strip at the top of the Participant Sheet.
5. **Private Payment Receipt Screenshot Upload & Verification (US5, Q2: B)** — No-login-allowed (rate-limited) + signed-in receipt uploads covering 1..N family members in a single transfer, client-side canvas image compression, server-side Pillow validation + EXIF/GPS stripping, private storage under `private/receipts/` blocked from static serving in Caddy & Django dev, permission-checked streaming endpoint, and staff approval/rejection queue updating strictly private per-member event payment status.
6. **Site Admin Instant Direct Edit Without Approval (US6, Q3: A)** — Strict global-Admin-only (`is_global_admin`) direct-edit endpoint and drawer saving public, bilingual, private, partner, status, notes, and payment changes immediately with privacy-masked `HistoryEntry` logging and confirmation guards on draw-locked structural edits.

## Technical Context

**Language/Version**: Python 3.12 (Django 5.1+ / DRF 3.15+ / `uv`), TypeScript 5.x (Next.js App Router / React 19 / `pnpm`)
**Primary Dependencies**: Django, Django REST Framework, `drf-spectacular`, `Pillow` (EXIF-stripped image sanitization), `openpyxl` (bilingual Excel I/O), `django-allauth` (OIDC sign-in), Next.js, Tailwind CSS, `next-intl`, `Dexie.js`, `lucide-react`, `@moc-community/api-client`
**Storage**: PostgreSQL (`community_db`, additive migrations `accounts/0008` and `events/0027`), Redis cache, host HDD media volume (`/app/media/private/receipts/` blocked from public static serving), client IndexedDB (`localDb` public-safe cache only)
**Testing**: `pytest` + `pytest-django` (API), `vitest` (Web), `ruff`, `eslint`, `tsc`, `next build`, `check:i18n`, `scripts/check-fixed-names.sh`
**Target Platform**: Dual-experience responsive Web + Mobile PWA (360 px phones to 1280+ px desktops) served behind Caddy on home server
**Project Type**: Monorepo web application (`apps/api`, `apps/web`, `packages/api-client`, `infra/docker`)
**Performance Goals**: Batched zero-N+1 sheet and review list queries (< 300 ms p95 for 500+ rows); instant client-side bilingual search filtering; client-compressed mobile receipt uploads (< 1 MB typical)
**Constraints**: Strict Constitution II privacy (zero PII/receipts/payment status in public APIs, exports, or offline caches; EXIF stripped; permission-checked media serving); zero hardcoded samaj/game/group names; 100% EN/HI i18n parity; ≥ 48 px touch targets and ≥ 16 px body text
**Scale/Scope**: Community festivals of 100–2,000 participant rows, 10–30 activity modules, concurrent event-day family & staff usage on intermittent mobile connections

## Constitution Check

*GATE: Checked pre-design and re-checked post-Phase 1 design.*

| Principle | Status | Verification / Design Compliance |
| --- | --- | --- |
| **I. Offline-First & Conflict-Audited Sync** | PASS | New mutable entities (`ParticipantPaymentStatus`) and updated models (`MemberProfile`, `EventRegistration`) maintain monotonic `version` + `field_updated_at`. Public sheet offline cache stores strictly public bilingual fields (`player_name_hi`, `village_unit_hi`, `is_unclaimed_guest`) and strips all private/staff/payment data. Write drawers show clear offline notices when disconnected. |
| **II. Privacy by Default & Scoped RBAC** | PASS | Receipt images stored in `private/receipts/`, explicitly blocked with `404` in `Caddyfile.prod` and Django `config/urls.py`, EXIF/GPS stripped via Pillow, served strictly after `_can_view_payment_receipt` check with `Cache-Control: private, no-store`. Payment status and receipt data never appear on public sheet or public exports. Direct edit strictly gated to global `RoleAssignment.Role.ADMIN` (`is_global_admin`); review queues gated via `_can_review_intake`. All private fields masked in `core/history.py`. |
| **III. Template-Driven Extensibility** | PASS | Zero hardcoded game, group, or samaj names; all bilingual labels, categories, and formats remain data-driven and verified by `scripts/check-fixed-names.sh`. |
| **IV. Dual-Experience Responsive Web + Mobile PWA** | PASS | Mobile-default expandable Card View and desktop-default sticky Sheet View both support highlighted Suggest Edit, "It's Me", Upload Receipt, Direct Admin Edit, and compact top "My Entries & Status" strip with zero horizontal overflow at 360 px. |
| **V. Inclusive Participation & Bilingual Parity (`en`/`hi`)** | PASS | Full EN/HI participant data + cross-script search + automatic fallback; plain-language bilingual UI strings (`check:i18n`); ≥ 48 px touch targets; ≥ 16 px body text; guest-to-member claiming via "It's Me" + staff verification. |
| **VI. Isolated Coexistence & Typed API Contracts** | PASS | Reuses isolated `community_db`, existing HDD media mount, and OIDC sign-in on `malayonlineclasses.in`. Payment receipts are manual offline proof only (no online payment gateway or paid ticketing). All new/updated endpoints emit OpenAPI schemas regenerated into `packages/api-client`. |

**Gate Result**: ALL 6 PRINCIPLES PASS — zero violations, no Complexity Tracking exceptions required.

## Project Structure

### Documentation (this feature)

```text
specs/027-participant-sheet-workflows/
├── spec.md                  # Finalized feature specification (Q1:A, Q2:B, Q3:A + Improvements 1-5)
├── plan.md                  # This implementation plan
├── research.md              # Phase 0 architecture & security decisions
├── data-model.md            # Phase 1 schema changes, new models & state machines
├── quickstart.md            # Phase 1 verification & end-to-end validation guide
├── contracts/
│   └── api-and-ui.md        # Phase 1 REST, media-security, Excel & UI contracts
└── checklists/
    └── requirements.md      # Spec quality checklist (16/16 passed)
```

### Source Code (repository root)

```text
apps/api/
├── accounts/
│   ├── models.py                                   # MemberProfile.full_name_hi, village_unit_hi
│   ├── migrations/0008_bilingual_participant_fields.py
│   └── services/guests.py                          # Hardened merge_guest_into_profile (bilingual + Spec 023/026/027 FKs)
├── core/
│   └── history.py                                  # Mask payment_note & verification_note
├── config/
│   ├── settings/base.py                            # Throttle rates (identity_claims, payment_receipt_upload) + OpenAPI enums
│   └── urls.py                                     # Block /media/private/* in DEBUG before static()
└── events/
    ├── models.py                                   # Team.name_hi, nullable suggestion.registration, IdentityClaimRequest, PaymentReceipt, PaymentReceiptTarget, ParticipantPaymentStatus
    ├── migrations/0027_sheet_workflows.py
    ├── permissions.py                              # is_global_admin()
    ├── services/
    │   ├── participant_sheet.py                    # Bilingual projection/search, partner picker/mutual match/atomic pairing, login-guarded withdraw, direct Admin edit
    │   ├── identity_claims.py                      # "It's Me" submit/list/approve/reject + my-sheet-status projection
    │   ├── payment_receipts.py                     # Pillow EXIF strip, private storage, guest/family upload, staff review, private image access check
    │   ├── registration_excel.py                   # Combined bilingual EN+HI columns & duplicate-safe enrich/translation mode
    │   └── excel_io.py                             # mode=translation export & optional ?bilingual=1 columns
    ├── serializers_sheet.py                        # Extended sheet/suggestion serializers + claims, receipts, my-status, direct-edit serializers
    ├── views_sheet.py                              # Extended sheet/suggestion views + claims, receipts, image streaming, my-status, direct-edit views
    ├── views_ops.py                                # Translation export & enrich import query/form params
    ├── urls.py                                     # New Spec 027 routes
    └── tests/
        ├── test_participant_sheet_and_feedback.py  # Regression + bilingual/partner/withdraw tests
        ├── test_sheet_claims_receipts_admin.py     # Comprehensive tests for claims, private receipts/EXIF/403/404, direct Admin edit
        └── test_registration_excel.py              # Bilingual combined + translation enrich import/export tests

apps/web/
├── messages/
│   ├── en.json                                     # Bilingual UI copy for all Spec 027 flows
│   └── hi.json                                     # 100% key parity Hindi translations
└── src/
    ├── lib/events/
    │   ├── sheet-api.ts                            # Generated-type wrappers for sheet, claims, receipts, my-status, direct-edit
    │   ├── ops-api.ts                              # Translation sheet download & enrich import option
    │   └── image-compress.ts                       # Client-side canvas receipt compression + unit test
    └── components/domain/events/
        ├── participant-sheet.tsx                   # Bilingual display/fallback/search, highlighted Suggest Edit, "It's Me", Upload Receipt, Admin Edit, top MySheetStatusStrip
        ├── my-sheet-status-strip.tsx               # Signed-in personal entries, partner, private payment & claims strip
        ├── suggest-edit-sheet.tsx                  # Bilingual EN/HI fields, Doubles available-partner picker, login-gated withdraw
        ├── identity-claim-sheet.tsx                # "It's Me" drawer with optional private verification note
        ├── payment-receipt-sheet.tsx               # Mobile-friendly single/family receipt upload with preview & compression
        ├── admin-direct-edit-sheet.tsx             # Site Admin instant direct-edit drawer with locked-draw confirmation
        ├── edit-suggestions-panel.tsx              # Bilingual diffs, Mutual Match highlight, self/on-behalf withdrawal badge
        ├── identity-claims-panel.tsx               # Event Manager side-by-side "It's Me" approval queue
        ├── payment-receipts-panel.tsx              # Event Manager zoomable private receipt approval queue
        ├── intake-requests-tab.tsx                 # Unified 4-tab Requests inbox with live counts
        ├── registration-excel-panel.tsx            # Translation Sheet download & "Update bilingual translations" enrich toggle
        └── event-manager.tsx                       # Aggregate Requests tab pending badge (intake + edits + claims + receipts)

packages/api-client/
├── schema.yaml                                     # Regenerated OpenAPI schema
├── src/schema.d.ts                                 # Regenerated TypeScript types
└── src/index.ts                                    # Exported Spec 027 types

infra/docker/
└── Caddyfile.prod                                  # Block /media/private/* with 404 before /media/* file_server

External organizer documentation (outside git repo, user-requested Improvement #4):
D:\Bhattmewara_event\00_docs\EXCEL_IMPORT_FORMAT_GUIDE.md
```

**Structure Decision**: Extends the existing monorepo architecture (`apps/api`, `apps/web`, `packages/api-client`, `infra/docker`) cleanly without introducing any new services, databases, or containers.

## Complexity Tracking

No Constitution violations — table intentionally omitted.
