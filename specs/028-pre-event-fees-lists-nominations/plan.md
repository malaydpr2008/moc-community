# Implementation Plan: Per-Game Fee Tracking, Printable Verification Lists, Per-Activity Deadlines & Talent Nominations

**Branch**: `028-pre-event-fees-lists-nominations` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/028-pre-event-fees-lists-nominations/spec.md`

## Summary

Spec 028 delivers all pre-event operational upgrades identified from real community circulars and organizer confirmations (`Q1: A`, `Q2: A`, `Q3: A`, `Q4: A`):
1. **Per-Game / Per-Entry Payment Verification & Fee Summary (US1, Q1: A)** — Configurable `entry_fee_amount` on `ActivityModule`, `fee_billing_basis` defaulting to `PER_ACTIVITY` (Singles + Doubles in the same game = 1 game fee) with optional switch to `PER_ENTRY`, new `EntryPaymentStatus` model, relaxed `PaymentReceiptTarget` unique constraint so one receipt can cover multiple games for the same player/family, accurate private fee balance summaries in `My Entries & Status` and staff sheet, and clean `"FREE"` status for zero-fee activities.
2. **Browser Print-Ready Public Verification Lists & Staff Check-In Clipboard Sheets (US2, Q2: A)** — Two dedicated `@media print` views (`/events/[slug]/participants/print` with zero PII & EN/HI/EN+HI modes + WhatsApp share helper; `/work/events/[slug]/print-checkin` staff-only with father/spouse name, mobile, fee due, and blank Receipt # / Present / Signature columns). Zero server-side PDF dependencies.
3. **Staggered Per-Activity Deadlines, Cap Exemption & Custom Intake Declarations (US3, Q4: A)** — Optional `entries_close_at` per `ActivityModule`, `counts_toward_cap` flag (default `True`; strictly preserving festival sports/cultural caps while letting non-competitive showcases opt out), bilingual `intake_prompts` (defaulting to staff-only visibility with per-prompt `is_public` opt-in), and optional mandatory `rules_declaration` checkbox validated on registration.
4. **Community Talent Felicitation Nominations & Explicit Honors Publishing (US4, Q3: A)** — New `TalentNomination` (`NOM-XXXXXX`) model with optional EXIF-stripped private proof image under `private/nominations/`, permission-checked streaming endpoint, Event Manager 5th inbox sub-tab with duplicate hints, printable Ceremony Calling Sheet (`/work/events/[slug]/print-honors`), and explicit separate Publish-to-Honors step (never auto-published; proof photos strictly private forever).
5. **Full-Length Numbered Official Circulars & Activity-Linked Coordinators (US5)** — Additive `circular_number`, `title`, `title_hi`, and widened 3,000-char `text`/`text_hi` on `EventNotice` with one-tap Copy/Share; additive `village_unit` & `module_ids[]` on `EventInfo.contacts[]` surfacing activity-specific coordinators with Call/WhatsApp links strictly when `show_phone` is opted in.

## Technical Context

**Language/Version**: Python 3.12 (Django 5.1+ / DRF 3.15+ / `uv`), TypeScript 5.x (Next.js App Router / React 19 / `pnpm`)
**Primary Dependencies**: Django, Django REST Framework, `drf-spectacular`, `Pillow` (shared in-memory EXIF-stripped sanitizer), Next.js, Tailwind CSS (`@media print` layouts), `next-intl`, `Dexie.js`, `lucide-react`, `@moc-community/api-client`
**Storage**: PostgreSQL (`community_db`, single additive migration `events/0028_pre_event_fees_nominations.py`), Redis cache, existing backed-up HDD media mount (`/app/media/private/nominations/` protected by existing `/media/private/*` `404` blocks), IndexedDB (`localDb` public-safe cache only)
**Testing**: `pytest` + `pytest-django` (API), Node test runner (Web), `ruff`, `eslint`, `tsc`, `next build`, `check:i18n`, `scripts/check-fixed-names.sh`
**Target Platform**: Dual-experience responsive Web + Mobile PWA (360 px phones to 1280+ px desktops) + A4 print/Save-as-PDF layouts behind Caddy on the 1.4 GiB home server
**Project Type**: Monorepo web application (`apps/api`, `apps/web`, `packages/api-client`)
**Performance Goals**: Batched zero-N+1 sheet, nomination inbox, and payment status queries (< 300 ms p95 for 500+ rows); instant print view rendering for 200+ rows across 10+ activities
**Constraints**: Strict Constitution II privacy (zero individual payment statuses, staff-only prompt answers, nomination phones/proof photos, or non-opted-in coordinator phones in public APIs/printouts/caches); zero hardcoded community/activity/recognition category names; 100% EN/HI i18n parity; ≥ 48 px touch targets and ≥ 16 px body text; zero server-side PDF generator
**Scale/Scope**: Community festivals of 100–2,000 participant rows, 10–30 activities, 20–200 talent nominations, multi-game family receipts

## Constitution Check

*GATE: Checked pre-design and re-checked post-Phase 1 design.*

| Principle | Status | Verification / Design Compliance |
| --- | --- | --- |
| **I. Offline-First & Conflict-Audited Sync** | PASS | New mutable entities (`EntryPaymentStatus`, `TalentNomination`) carry UUIDv4 PKs, monotonic `version`, and `field_updated_at`. Public verification print view works from cached public sheet offline. New write forms (nominations, receipts, intake) display clear bilingual offline notices when disconnected. (Offline event-day cash desk & podium scoring are cleanly scoped to Spec 029.) |
| **II. Privacy by Default & Scoped RBAC** | PASS | Per-entry payment statuses/balances, staff-only custom prompt answers (Q4: A default), nomination contacts/proof photos (Q3: A forever private under `private/nominations/`, EXIF stripped, `/media/private/*` `404` + permission-checked `/proof/` endpoint with `Cache-Control: private, no-store`), and non-opted-in coordinator phones never appear on public pages, public printouts, or offline caches. Approval of a Talent Nomination stays private until an explicit organizer Publish step. Sensitive fields masked in `core/history.py`. |
| **III. Template-Driven Extensibility** | PASS | Zero hardcoded samaj, game, fee amount, deadline, prompt, or recognition category names — every fee, billing basis, deadline, cap-exemption toggle, intake prompt, declaration, circular, recognition category, and coordinator is organizer-configured data verified by `scripts/check-fixed-names.sh`. |
| **IV. Dual-Experience Responsive Web + Mobile PWA** | PASS | Responsive mobile-first forms/drawers (360 px phones with zero horizontal overflow) + desktop Event Manager panels + crisp A4 print/Save-as-PDF views with self-hosted Noto Sans / Devanagari fonts. |
| **V. Inclusive Participation & Bilingual Parity (`en`/`hi`)** | PASS | 100% EN/HI UI copy (`check:i18n`), bilingual fee instructions, bilingual custom prompts/declarations, bilingual circulars, bilingual print modes (`EN`, `HI`, `EN + HI`), plain-language copy, ≥ 48 px touch targets, ≥ 16 px body text, and no-login self/third-party Talent Nominations. |
| **VI. Isolated Coexistence & Typed API Contracts** | PASS | Reuses `community_db`, existing `/app/media/private/` mount, and existing OIDC auth with zero new containers or PDF binaries. Manual offline verification only (no payment gateway or ticketing). All new/extended endpoints emit OpenAPI schemas regenerated into `packages/api-client`. |

**Gate Result**: ALL 6 PRINCIPLES PASS — zero violations, no Complexity Tracking exceptions required.

## Project Structure

### Documentation (this feature)

```text
specs/028-pre-event-fees-lists-nominations/
├── spec.md                  # Finalized feature specification (Q1:A, Q2:A, Q3:A, Q4:A)
├── plan.md                  # This implementation plan
├── research.md              # Phase 0 architecture, privacy & billing decisions
├── data-model.md            # Phase 1 additive schema changes, EntryPaymentStatus & TalentNomination
├── quickstart.md            # Phase 1 end-to-end validation scenarios
├── contracts/
│   └── api-and-ui.md        # Phase 1 REST, OpenAPI enum, privacy & UI contracts
└── checklists/
    └── requirements.md      # Spec quality checklist (16/16 passed)
```

### Source Code (repository root)

```text
apps/api/
├── accounts/
│   └── services/guests.py                          # Transfer EntryPaymentStatus & TalentNomination in merge_guest_into_profile
├── core/
│   └── history.py                                  # Mask nominee_phone, nominator_phone, nominator_name
├── config/
│   └── settings/base.py                            # Throttle talent_nominations + OpenAPI ENUM_NAME_OVERRIDES
└── events/
    ├── models.py                                   # Festival/ActivityModule/EventRegistration/EventNotice/PaymentReceiptTarget extensions + EntryPaymentStatus + TalentNomination
    ├── migrations/0028_pre_event_fees_nominations.py
    ├── services/
    │   ├── caps.py                                 # Honor ActivityModule.counts_toward_cap=False
    │   ├── intake.py                               # Per-activity deadlines, custom intake_prompts & rules_declaration validation/propagation, coordinators
    │   ├── payment_receipts.py                     # Shared sanitize_private_image, per-entry EntryPaymentStatus reads/writes, multi-game receipts, fee summary
    │   ├── participant_sheet.py                    # Per-entry payment_status/fee_due, public vs staff intake responses, Site Admin entry-scoped payment edit
    │   ├── identity_claims.py                      # Per-entry payment status & fee_summary in build_my_sheet_status
    │   └── nominations.py                          # TalentNomination submit/list/review/publish/unpublish, duplicate hints, private proof access check
    ├── serializers.py                              # Extended Festival, ActivityModule, EventNotice (circulars), EventInfo (activity coordinators)
    ├── serializers_intake.py                       # Extended intake options & request item custom_responses / rules_declaration
    ├── serializers_sheet.py                        # Extended sheet/my-status/receipt serializers + TalentNomination serializers
    ├── views.py                                    # Billing-basis change confirmation guard on Festival patch, extended notices & info
    ├── views_sheet.py                              # TalentNomination views & permission-checked /proof/ streaming view
    ├── urls.py                                     # New TalentNomination routes
    └── tests/
        ├── test_pre_event_fees_and_deadlines.py    # Per-game fee billing, partial payment, multi-game receipts, staggered deadlines, cap exemption, custom prompts privacy
        └── test_nominations_circulars_coords.py    # Talent nominations EXIF/403/404/explicit publish, 3000-char circulars, coordinator show_phone privacy

apps/web/
├── messages/
│   ├── en.json                                     # Bilingual UI copy for all Spec 028 flows
│   └── hi.json                                     # 100% key parity Hindi translations
└── src/
    ├── lib/events/
    │   ├── sheet-api.ts                            # Generated-type wrappers for updated sheet/status/receipts + Talent Nominations
    │   └── print-share.ts                          # Bilingual WhatsApp verification notice & circular share text formatter + unit test
    ├── app/[locale]/
    │   ├── events/[slug]/
    │   │   ├── activities/[moduleSlug]/ModuleDetailClient.tsx # Activity-linked coordinator cards (show_phone opt-in)
    │   │   ├── register/page.tsx                   # Per-activity closed badges, fee display, custom prompts, mandatory rules checkbox, activity coordinators
    │   │   ├── participants/print/page.tsx         # Public Verification Print / Save-as-PDF page (zero PII)
    │   │   └── nominations/page.tsx                # Public Talent Felicitation Nomination form page
    │   └── work/events/[slug]/
    │       ├── print-checkin/page.tsx              # Staff-only Check-In Clipboard Print page
    │       └── print-honors/page.tsx               # Staff-only Talent Felicitation Ceremony Calling Sheet print page
    └── components/domain/
        ├── live/
        │   ├── notices.tsx                         # Full-length numbered circulars (3,000 chars) + one-tap Copy/Share
        │   └── info-view.tsx                       # Activity-linked coordinator editor & festival/activity coordinator cards (show_phone opt-in)
        └── events/
            ├── participant-sheet.tsx               # Fee banner, public intake responses, Print Verification List & Print Check-In buttons
            ├── my-sheet-status-strip.tsx           # Per-entry payment badges + private fee summary (total/paid/due)
            ├── payment-receipt-sheet.tsx           # Multi-game/family entry selector with deduplicated expected fee total & free-activity filter
            ├── payment-receipts-panel.tsx          # Per-target game/fee details + expected total in staff review
            ├── participant-print-view.tsx          # Reusable grouped Activity -> Category print layout (public & staff clipboard modes)
            ├── talent-nomination-form.tsx          # Bilingual self/third-party nomination form with client-side image compression
            ├── talent-nominations-panel.tsx        # Event Manager 5th inbox tab (zoomable proof, duplicate hints, approve vs explicit publish)
            ├── intake-requests-tab.tsx             # Expand to 5 sub-tabs including Talent Nominations
            └── event-manager.tsx                   # Aggregate 5 pending counts + activity fee/deadline/prompt/rules settings + print links

packages/api-client/
├── schema.yaml                                     # Regenerated OpenAPI schema
├── src/schema.d.ts                                 # Regenerated TypeScript types
└── src/index.ts                                    # Exported Spec 028 types
```

**Structure Decision**: Extends the existing monorepo (`apps/api`, `apps/web`, `packages/api-client`) with zero new services, containers, or PDF libraries.

## Complexity Tracking

No Constitution violations — table intentionally omitted.
