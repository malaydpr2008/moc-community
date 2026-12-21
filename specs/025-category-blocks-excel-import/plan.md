# Implementation Plan: Modular Category Building Blocks & Forgiving Registration Excel Round-Trip

**Branch**: `025-category-blocks-excel-import` | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/025-category-blocks-excel-import/spec.md`

## Summary

Upgrade the community event platform in two tightly linked areas:
1. **Clean Modular Category Building Blocks & Eligibility**: Restructure starter `CategoryModule` blocks into three non-overlapping dimensions — **Play Format** (`Singles`, `Doubles`, `Team`), **Group** (`Mix`, `Men`, `Women`, carrying optional library-managed bilingual `youth_name` and `doubles_name` overrides), and **Age Tier** (`Open` neutral default, `Under 18` `≤ 17`, `45+`, `60+`, `75+`) — with automatic deactivation of superseded starter blocks (leaving all existing categories untouched), exact age-band eligibility (`18–44` → `Open` only; `75+` → all except `Under 18`), and non-blocking bilingual `Mixed Doubles` same-gender pair warnings.
2. **Forgiving, 100% Round-Trip Registration Excel I/O**: Unify registration export, guided `.xlsx` template download (with live `Reference`-backed Excel dropdowns), and preview-first `.xlsx`/`.csv` import around one canonical 17-column bilingual schema (9 public zero-PII columns + 8 optional staff-only columns including new staff-only `EventRegistration.notes`). Allow blank optional fields, shared family mobile numbers (fixing the `same_phone` rejection in member import too), tick-style `Singles`/`Doubles` expansion, unpaired & `A + B` split Doubles handling, informal `Age / DOB` parsing, non-blocking namesake/eligibility warnings, opt-in creation of missing categories, 2 Games + 1 Event cap preview checks, and strictly additive/update-only idempotent re-import.

## Technical Context

**Language/Version**: Python 3.12 (Django 5.2 + DRF + `openpyxl` + `drf-spectacular`), TypeScript 5.x (Next.js App Router + React 19 + `next-intl` + Tailwind CSS)

**Primary Dependencies**: Django REST Framework, `openpyxl` (Excel read/write + `DataValidation`), `drf-spectacular` (OpenAPI 3.1), `@moc-community/api-client` (generated TS client), `next-intl`, `lucide-react`, `Dexie.js` (offline sync)

**Storage**: PostgreSQL (`community_db`) for `events.CategoryModule`, `events.EventCategory`, `events.EventRegistration`, `events.Team`, `events.TeamMember`, `accounts.MemberProfile`; IndexedDB (`Dexie.js`) on client for offline sync

**Testing**: Backend `pytest` + `pytest-django` + `ruff`; Frontend `node --test` / `vitest` + `next lint` + `tsc --noEmit` + `npm run check:i18n` + `npm run build`; Repo guard `scripts/check-fixed-names.sh`

**Target Platform**: Responsive desktop web (`≥ 1024px`) + installable touch-first mobile PWA (`< 768px`), served behind Caddy on Linux home server (dev on `localhost:8090`)

**Project Type**: Full-stack monorepo (`apps/api`, `apps/web`, `packages/api-client`)

**Performance Goals**: Import preview for up to 500 registration rows completes in `< 2 s` with batched DB lookups (zero per-row N+1 queries); template and registration `.xlsx` exports complete in `< 1 s`

**Constraints**: Zero PII in Public Export or public APIs (including new `EventRegistration.notes`); zero hardcoded game/group/samaj names in application logic (Constitution Principle III); EN/HI bilingual parity across every new UI string, warning, header alias, and starter record; `≥ 48 px` touch targets and `≥ 16 px` body text; strictly additive/update-only Excel import; formula-injection neutralization on all exported cells

**Scale/Scope**: Community festivals with 10–30 activities, 20–100 categories, and 50–2,000 registration rows per Excel import/export

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design Status | Post-Design Status | Verification Notes |
|---|---|---|---|
| **I. Offline-First & Conflict-Audited Sync** | PASS | PASS | `EventRegistration.notes` participates in `version` / `field_updated_at` LWW updates in `events/services/sync_handlers.py` (staff-only) and is emitted in `sync_engine/services.py` pull deltas ONLY for authorized staff (`can_enter_people` / `can_manage_festival`), never non-staff. Bulk Excel commit bumps versions on created/updated entities so offline devices sync cleanly. |
| **II. Privacy by Default & Scoped RBAC** | PASS | PASS | Public Excel export strictly emits only the 9 public columns; `EventRegistrationPublicSerializer` and non-staff `sync_engine/services.py` pull snapshots omit `notes`; sensitive government ID columns (`Aadhaar`, `PAN`, `Passport`, `UID`) are always stripped and never stored; staff import/export/template endpoints enforce `_can_export_registrations`. |
| **III. Template-Driven Extensibility** | PASS | PASS | All starter Play Formats, Groups, Age Tiers, and youth/doubles display labels live solely in `apps/api/events/starter/library.json` (data, editable/deletable in `/work/library`). `combine_names()` uses generic `youth_name` / `doubles_name` fields with zero hardcoded group/game/samaj strings (`scripts/check-fixed-names.sh` clean). |
| **IV. Dual-Experience Web + Mobile PWA** | PASS | PASS | Category Builder inline preview, Library Group editor, and Registration Excel Import preview all support desktop tables (`≥ 1024px`) and mobile stacked cards (`< 768px`) with `≥ 48 px` touch targets. |
| **V. Inclusive Participation & Bilingual Parity** | PASS | PASS | Full EN/HI translations for headers, starter data, template instructions, preview statuses, eligibility/mixed-doubles/namesake/cap warnings, and plain non-technical UI wording (`npm run check:i18n`). |
| **VI. Isolated Coexistence & Typed Contracts** | PASS | PASS | New/updated endpoints use `drf-spectacular` `@extend_schema` annotations and regenerate `packages/api-client` (`just api-client`). No infra/auth changes. |

## Project Structure

### Documentation (this feature)

```text
specs/025-category-blocks-excel-import/
├── spec.md              # Feature specification + 4 stakeholder clarifications
├── plan.md              # This file (/speckit-plan output)
├── research.md          # Phase 0 design decisions & rationale
├── data-model.md        # Phase 1 schema, migrations, identity & upsert state machine
├── quickstart.md        # Phase 1 end-to-end validation guide
├── contracts/
│   └── api-and-ui.md    # Phase 1 API, canonical 17-column Excel, and UI contracts
└── checklists/
    └── requirements.md  # Spec quality checklist (16/16 passing)
```

### Source Code (repository root)

```text
apps/api/
├── accounts/
│   ├── services/
│   │   └── member_import.py                      # Shared family-phone fix + shared sensitive headers
│   └── tests/
│       └── test_member_import.py                 # Tests for shared family phones & namesake warnings
├── events/
│   ├── models.py                                 # CategoryModule youth/doubles labels; EventRegistration.notes
│   ├── migrations/
│   │   ├── 0024_category_module_labels_and_registration_notes.py
│   │   └── 0025_update_starter_category_modules.py
│   ├── starter/
│   │   └── library.json                          # Clean 3x3x5 starter category_modules
│   ├── serializers.py                            # Staff-only notes; strict exclusion from Public serializer
│   ├── serializers_ops.py                        # Preview/commit serializers for registration Excel import
│   ├── views.py                                  # Staff notes + mixed_doubles_same_gender warning
│   ├── views_intake.py                           # Pair combine mixed_doubles_same_gender warning
│   ├── views_library.py                          # Expose youth_name/doubles_name on CategoryModuleSerializer
│   ├── views_ops.py                              # Upgraded export + new template, preview, commit views
│   ├── urls.py                                   # Routes for registration template, preview, commit
│   ├── services/
│   │   ├── category_modules.py                   # Smart combine_names() with youth/doubles overrides
│   │   ├── eligibility.py                        # check_mixed_doubles_warning() + exact age verification
│   │   ├── excel_io.py                           # Canonical 9/17-column export_registrations_xlsx()
│   │   ├── library.py                            # sync_starter_category_modules() non-destructive deactivation
│   │   ├── registration_excel.py                 # NEW: template generator + forgiving preview & commit engine
│   │   └── sync_handlers.py                      # Staff-only EventRegistration.notes LWW push & conflict snapshot
│   └── tests/
│       ├── test_category_modules.py              # Starter sync, youth/doubles auto-naming, non-destructive migration
│       ├── test_eligibility.py                   # Full age matrix (0-17, 18-44, 45-59, 60-74, 75+) & mixed doubles
│       └── test_registration_excel.py            # NEW: PDF-modeled messy sheet, round-trip, privacy, partial upload
└── sync_engine/
    └── services.py                               # Gate EventRegistration.notes in sync pull deltas to staff only

apps/web/
├── messages/
│   ├── en.json                                   # EN strings for youth/doubles labels, warnings, Excel import/export
│   └── hi.json                                   # HI parity strings
└── src/
    ├── lib/
    │   ├── category-modules.ts                   # Mirror combineModuleNames() youth/doubles overrides
    │   ├── category-modules.test.ts              # Unit tests for all auto-naming combinations
    │   ├── library.ts                            # CategoryModuleItem youth/doubles label fields
    │   └── events/
    │       └── api.ts                            # Typed client helpers for template, preview, commit, export
    ├── components/domain/events/
    │   ├── category-combiner.tsx                 # Inline editable preview + smart auto-naming
    │   ├── registration-excel-panel.tsx          # NEW: Guided template, public/staff export, preview & commit UI
    │   └── category-list-panel.tsx               # Staff registration notes field + mixed doubles warning banner
    └── app/[locale]/work/
        ├── library/page.tsx                      # Group youth_name / doubles_name bilingual inputs + preview
        └── events/[slug]/...                     # Mount RegistrationExcelPanel in festival workspace

packages/api-client/                              # Regenerated OpenAPI TypeScript client (`just api-client`)
```

**Structure Decision**: Use the existing monorepo layout (`apps/api`, `apps/web`, `packages/api-client`) with a dedicated `events/services/registration_excel.py` service and `components/domain/events/registration-excel-panel.tsx` component so festival registration Excel round-trip remains modular, testable, and decoupled from Member Directory import while sharing canonical header/normalization/privacy helpers.

## Complexity Tracking

No Constitution violations — all six principles pass cleanly with zero exceptions.
