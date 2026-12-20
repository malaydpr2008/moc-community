# Implementation Plan: Event Pre-Registration, Identity Fields, and Review Inbox

**Branch**: `023-event-pre-registration` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/023-event-pre-registration/spec.md`

## Summary

Deliver Phase 1 pre-event management before the 2–3 January 2027 tournament so organizers stop collecting names, additions, and corrections inside scattered WhatsApp chats and notebook photos:
1. Add optional community-identity fields (`father_or_spouse_name`, `village_unit`, `district`, `approx_age`) to `MemberProfile`, showing **`village_unit` publicly** alongside display name while keeping parentage, district, phone, email, address, DOB, and approximate age strictly non-public (updating Constitution II to `2.2.0`).
2. Ship a **no-login mobile-first multi-event registration & correction form** (`/events/[slug]/register`) with smart routing (**Q1: B** — auto-add clean non-duplicate `NEW` submissions directly; route duplicates, corrections, additional-event requests, and warning-flagged entries to `WAITING`), privacy-safe duplicate pre-check, receipt reference-code lookup (**Q2: A** — zero public phone/email lookup), separate submitter contact for parent/relative entries, honeypot + Redis throttling + idempotency key, and WhatsApp share receipt.
3. Add a **Staff Review & Verification Inbox** (`Requests` tab inside Workspace `EventManager`) with side-by-side merge conflict resolution, **Auto-added** Undo, locked-bracket guards, double-approval protection (`select_for_update()` + `409 already_reviewed`), offline-first sync via `RegistrationRequestSyncHandler` + Dexie `version(5)`, and `HistoryEntry` audit trail.
4. Support **Doubles “Looking for a partner”** (`EventRegistration.needs_partner`) with a structured unpaired pool, one-tap **Pair these two** combining, bracket-build warnings, upgraded Excel/CSV bulk import (new columns, phone-conflict & duplicate flags, ignoring government IDs), and a privacy-safe printable/WhatsApp **Verification Summary** grouped by activity or village/unit.

## Technical Context

**Language/Version**: Python 3.12 (`apps/api`, managed with `uv`), TypeScript 5 / Node 22 (`apps/web`, Next.js App Router, Tailwind CSS, `next-intl`)

**Primary Dependencies**: Django + DRF + `drf-spectacular` + `django-redis` + `openpyxl` (backend); Next.js + `Dexie.js` + `lucide-react` + `@moc-community/api-client` (frontend)

**Storage**: PostgreSQL (`community_db` in dev/prod; SQLite in-memory in `test.py`), Redis (`CACHES["default"]` for DRF scoped throttling; `LocMemCache` in tests), IndexedDB via `Dexie.js` (`CommunityLocalDB` bumped to `version(5)`)

**Testing**: `pytest` / Django test runner (`apps/api`), `vitest` (`apps/web`), `just api-schema`, `just ci`

**Target Platform**: Linux Docker stack (Caddy + Gunicorn/WSGI + Next.js), responsive Desktop Web (`≥ 1024 px`) and Installable Mobile PWA (`< 768 px`, `375 px` baseline)

**Performance Goals**: Public form loads and submits comfortably on weak 3G/4G mobile connections; Excel preview handles up to 2,000 rows in a single pass; staff inbox triage runs in one screen with zero redundant round trips

**Constraints**: Offline-first staff review actions (Constitution I); zero private field leaks and no phone/email probing (Constitution II, Q2: A, Q3: A); zero hardcoded game/category/samaj names (Constitution III); ≥ 48 px touch targets, ≥ 16 px body text, EN/HI parity (Constitution V); zero new containers, zero external SMS/CAPTCHA services, no Aadhaar storage (Constitution VI)

**Scale/Scope**: Hundreds to a few thousand participants across a community event (`≤ 2,000` rows per import sheet, `5–15` activities, `1–3` organizers/helpers operating concurrently)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
| --------- | ------ | ----- |
| I. Offline-First & Conflict-Audited Sync | **PASS** | `RegistrationRequest` has client-generatable UUIDv4 PK, `version`, `field_updated_at`. Staff actions (`approve`, `merge`, `apply_correction`, `reject`, `undo`) push through `sync_outbox` + `RegistrationRequestSyncHandler`, pull only for authorized staff, and cache in Dexie `version(5)`. Public no-login submissions require connectivity to reach the shared intake, using `idempotency_key` for safe retries. |
| II. Privacy by Default & Scoped RBAC | **PASS (minor amendment planned)** | Owner approved **Q3: A**: `village_unit` displays publicly alongside display name, photo, and age-group context on published event lists. All other fields (`phone`, `phone_raw`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, `district`, `submitted_by_*`, `partner_phone`) remain strictly non-public. Plan amends `.specify/memory/constitution.md` (`2.1.0` → `2.2.0`) as the first implementation task. Public duplicate pre-check returns only `{possible_match: bool}` (requiring `full_name`), and receipt lookup uses only `REG-XXXXXX` codes (Q2: A). Staff endpoints enforce `can_manage_festival` or `member_is_member_staff`. |
| III. Template-Driven Extensibility | **PASS** | Public intake dynamically loads `ActivityModule` and `EventCategory` lists from the event. Zero game, programme, category, or samaj names hardcoded in code or UI strings (`test_no_names_in_code.py` enforced). |
| IV. Dual-Experience Responsive Web + PWA | **PASS** | Mobile-first cards & step flow at `375 px`, desktop side-by-side merge diff & table verification view at `≥ 1024 px`. |
| V. Inclusive Participation & Bilingual Parity | **PASS** | Plain words in `en.json` and `hi.json`, ≥ 48 px touch targets, ≥ 16 px body text, unlinked guest cards with `claim_code`, confirm dialogs on undo/reject, WhatsApp share button on receipts & verification summary. |
| VI. Isolated Coexistence & Typed API Contracts | **PASS** | All endpoints documented in OpenAPI (`drf-spectacular`) and generated into `packages/api-client`. Uses existing Redis cache for DRF throttling. Zero new services, zero paid APIs, zero CAPTCHA, zero new auth providers, no Aadhaar collection. |

*Post-Design Re-Check*: All 6 gates pass after Phase 1 design (`data-model.md`, `contracts/api-and-ui.md`, `quickstart.md`), with the explicit `2.1.0` → `2.2.0` minor amendment recorded below in **Complexity Tracking**.

## Project Structure

### Documentation (this feature)

```text
specs/023-event-pre-registration/
├── spec.md                     # Feature specification (clarified Q1: B, Q2: A, Q3: A)
├── plan.md                     # This file
├── research.md                 # Phase 0 architectural decisions (R1–R9)
├── data-model.md               # Phase 1 schema, transitions, privacy matrix, Dexie v5
├── quickstart.md               # Phase 1 end-to-end validation scenarios
├── contracts/
│   └── api-and-ui.md           # Phase 1 REST API & Next.js UI contracts
├── checklists/
│   └── requirements.md         # Spec quality checklist (16/16 passed)
└── tasks.md                    # Generated later by /speckit-tasks
```

### Source Code (repository root)

```text
.specify/memory/
└── constitution.md                                   # Minor amendment 2.1.0 → 2.2.0 (village_unit public locality)

apps/api/
├── config/settings/base.py                           # DRF DEFAULT_THROTTLE_RATES (intake_*) + NUM_PROXIES (DJANGO_NUM_PROXIES) + enum overrides
├── core/history.py                                   # Add approx_age to PRIVATE_FIELDS
├── accounts/
│   ├── models.py                                     # MemberProfile + father_or_spouse_name, village_unit, district, approx_age
│   ├── migrations/0006_identity_fields.py
│   ├── serializers.py                                # Audience-scoped identity fields + ImportColumns/Row/Entry/Warning serializers + ScorerGuestSerializer guard
│   ├── views.py                                      # AdminMemberListView ?q= search across village_unit and district
│   ├── services/guests.py                            # Copy new identity fields on claim/merge
│   ├── services/member_import.py                     # New columns, shared _key() normalizer, ignored_sensitive, phone_conflict (no auto-overwrite), possible_duplicate, Looking-for-partner doubles
│   └── tests/test_identity_and_import.py
├── events/
│   ├── models.py                                     # Festival.public_intake_open, EventRegistration.needs_partner/requested_partner_name, RegistrationRequest
│   ├── migrations/0021_pre_registration.py
│   ├── services/eligibility.py                       # effective_age() fallback to approx_age
│   ├── services/draws.py                             # Exclude needs_partner from draw slots + unpaired_count helper
│   ├── services/brackets.py                          # Exclude needs_partner from bracket generation
│   ├── services/intake.py                            # NEW: evaluate_intake(), submit_intake(), duplicate matching, approve/merge/correct/reject/undo, combine_pair(), verification_summary()
│   ├── services/sync_handlers.py                     # NEW: RegistrationRequestSyncHandler
│   ├── serializers.py                                # Intake public/staff serializers, village_unit/needs_partner on public reg, unpaired_count
│   ├── views_intake.py                               # NEW: Public intake/pre-check/status + Staff requests/actions + Combine pair + Verification summary views
│   ├── urls.py                                       # Wire new endpoints
│   └── tests/test_pre_registration.py                # Comprehensive API, privacy, throttle, merge, undo, offline sync & doubles tests
└── sync_engine/
    ├── handlers.py                                   # Register RegistrationRequestSyncHandler + identity fields on MemberProfileSyncHandler
    ├── services.py                                   # Staff-only delta pull for registration_requests
    └── serializers.py                                # Extend SyncPullResponseSerializer

apps/web/
├── messages/
│   ├── en.json                                       # Plain bilingual strings (intake, requests, merge, verification, partner pool, identity fields)
│   └── hi.json
└── src/
    ├── lib/
    │   ├── offline/db.ts                             # Bump Dexie to version(5) (+ registration_requests table + new fields)
    │   ├── offline/sync-client.ts                    # Pull/push RegistrationRequest + new MemberProfile fields
    │   ├── events/intake.ts                          # NEW: Pure client DOB validation, eligibility helper, WhatsApp summary formatter
    │   ├── events/intake.test.ts                     # NEW: Vitest unit tests
    │   └── events/intake-api.ts                      # NEW: Typed API helpers for public intake, requests, pair combine, summary
    ├── components/domain/events/
    │   ├── intake-requests-tab.tsx                   # NEW: Staff Requests inbox + side-by-side merge diff modal
    │   ├── verification-summary-panel.tsx            # NEW: Printable public-safe summary + WhatsApp share copy
    │   ├── event-manager.tsx                         # Add Requests tab (with waiting badge) + Verification Summary access
    │   ├── entry-settings.tsx                        # Add public_intake_open toggle + copyable register link
    │   ├── category-list-panel.tsx                   # Looking-for-a-partner strip + Pair these two + bracket warning
    │   └── pair-entry-sheet.tsx                      # Add Looking-for-a-partner choice
    └── app/[locale]/
        ├── events/[slug]/
        │   ├── register/page.tsx                     # NEW: Public no-login multi-event registration & correction form
        │   ├── register/status/page.tsx              # NEW: Reference-code-only receipt status check
        │   ├── FestivalHubClient.tsx                 # Register / Add Event / Fix Details CTA when public_intake_open
        │   └── activities/[moduleSlug]/ModuleDetailClient.tsx  # Display village_unit + Looking-for-a-partner badge + CTA
        └── work/members/
            ├── page.tsx                              # Display/search village_unit & district (staff)
            ├── new/page.tsx                          # Add father_or_spouse_name, village_unit, district, approx_age
            ├── [id]/page.tsx                         # Edit new identity fields
            └── import/page.tsx                       # Show phone_conflict, possible_duplicate, ignored_sensitive warnings
```

**Structure Decision**: Extends the existing `apps/api` (`accounts`, `events`, `sync_engine`, `core`) + `apps/web` + `packages/api-client` monorepo structure without adding any new apps or packages. Splitting intake endpoints into `apps/api/events/views_intake.py` and `apps/api/events/services/intake.py` keeps the already-large `views.py` clean and reviewable.

## Incremental Vertical Delivery Strategy

- **Part A — Identity Fields, Doubles Pool & Import Upgrade (Foundation + Quick Data Cleanup)**
  - Constitution II minor amendment (`2.2.0`), `accounts` `0006_identity_fields`, `events` `0021_pre_registration`, `eligibility.py` `approx_age`, `guests.py` merge, `member_import.py` upgrade, `needs_partner` + `pairs/combine/`, `CategoryListPanel` / `PairEntrySheet` / `/work/members/*`.
  - *Value delivered immediately*: lets the owner clean and import `D:\Bhattmewara_event` spreadsheets right away with zero Aadhaar, village/unit, father's name, and unpaired doubles intact.
- **Part B — Public No-Login Multi-Event Registration & Status Check (Replaces WhatsApp Chat)**
  - `intake.py` (`evaluate_intake()`, smart `AUTO_ADDED` vs `WAITING`, duplicate pre-check, receipt lookup, throttles, honeypot, idempotency), `views_intake.py` public endpoints, `/events/[slug]/register`, `/events/[slug]/register/status`, `EntrySettings` toggle, CTA on public event pages.
- **Part C — Staff Review Inbox, Side-by-Side Merge & Offline Sync**
  - Staff review endpoints (`approve`, `merge`, `apply-correction`, `reject`, `undo`), `RegistrationRequestSyncHandler`, Dexie `version(5)`, `intake-requests-tab.tsx` inside `EventManager`.
- **Part D — Verification Summary, Bilingual Audit & CI Gate**
  - `verification-summary` endpoint + `verification-summary-panel.tsx` (printable & WhatsApp copy), full `en.json`/`hi.json` check, `just api-schema`, `just ci`, and `quickstart.md` walkthrough.

## Complexity Tracking

> Only minor Constitution clarification note (zero architectural violations):

| Item | Why Needed | Simpler Alternative Rejected Because |
| ---- | ---------- | ------------------------------------ |
| Constitution II minor amendment (`2.1.0` → `2.2.0`): allow `village_unit` publicly on event lists | Owner decision **Q3: A** — same-name participants across Dungarpur/Banswara/Baroda/Sagwara cannot be told apart on public lists without village/unit locality. Phone, email, home address, DOB, approx. age, father's/husband's name, and district remain strictly non-public. | Hiding `village_unit` publicly causes confusion and extra WhatsApp correction messages asking "which Ramesh/Jay is this?" |
| Public `intake_submit` requires network (while staff review is offline-first) | A shared no-login web form submitted by community members must reach the central server to check duplicates and issue a unique `REG-XXXXXX` reference code. Client keeps an `idempotency_key` for safe retries on flaky connections. | Offline queuing for anonymous visitors cannot check cross-device duplicates or assign authoritative receipt codes. |
