# Implementation Plan: Public Source-of-Truth Participant Sheet, Edit Suggestions & Member Feedback

**Branch**: `026-public-participant-sheet-feedback` | **Date**: 2026-12-21 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/026-public-participant-sheet-feedback/spec.md`

## Summary

Upgrade the public event and activity pages into a simple, mobile-first, non-technical **source-of-truth experience**:
1. **Participants First & Default (`US1`)**: Place **Participants** first in both the activity tab bar (default active tab before draws/matches start) and the event mini-site menu (`/events/[slug]/participants`), with plain EN/HI helper language, source-of-truth lock banners, and tap-friendly **Info (`i`)** popovers.
2. **Interactive Mobile-Friendly Participant Sheet & Suggest-Edit Approval Flow (`US2`, `US4`)**: Serve a batched, privacy-enforced `GET /api/v1/festivals/<slug>/participant-sheet/` endpoint (strictly 9 public-safe fields for public/members; all 17 fields for authorized staff). Render a dual-mode `<ParticipantSheet />` (thumb-friendly expandable **Card View** default on mobile + optional sticky-column **Sheet View**; desktop default **Sheet View**) with search, Activity/Category/Village filters, and a one-tap **Suggest Edit** drawer (open to guests & members, rate-limited, supporting blind private corrections). Route all edit suggestions through a new `RegistrationEditSuggestion` model surfaced in a unified **Sheet Edit Suggestions** sub-tab inside the existing Event Manager **Requests** inbox for 1-tap Organizer Approve/Reject (enforcing draw-lock guards and syncing version bumps cleanly).
3. **Signed-In Member Comments, Critiques & Improvement Notes (`US3`)**: Add `EventFeedbackNote` (`IMPROVEMENT`, `QUESTION`, `CRITIQUE`, `APPRECIATION`) with publicly readable board + official badged **Organizer** replies, strictly members-only posting/self-edit/delete (with confirmation), and Organizer moderation (hide/restore with audit trail).

## Technical Context

**Language/Version**: Python 3.12 (Django 5.2 + DRF + `drf-spectacular`), TypeScript 5.x (Next.js App Router + React 19 + `next-intl` + Tailwind CSS)

**Primary Dependencies**: Django REST Framework, `drf-spectacular` (OpenAPI 3.1), `@moc-community/api-client`, `next-intl`, `lucide-react`, `Dexie.js` (offline PWA cache)

**Storage**: PostgreSQL (`community_db`) adding `events.RegistrationEditSuggestion` and `events.EventFeedbackNote` (migration `0026`); IndexedDB (`Dexie.js`) on client for offline read caching of participant lists

**Testing**: Backend `pytest` + `pytest-django` + `ruff`; Frontend `node --test` + `eslint` + `tsc --noEmit` + `npm run check:i18n` + `npm run build`; Repo guard `scripts/check-fixed-names.sh`

**Target Platform**: Responsive desktop web (`≥ 1024px`: full multi-column Sheet View + side-by-side staff diff cards) and installable touch-first mobile PWA (`< 768px`: zero-overflow Card View + sticky-column Sheet View toggle + tap-friendly Info popovers)

**Project Type**: Full-stack monorepo (`apps/api`, `apps/web`, `packages/api-client`)

**Performance Goals**: Batched zero-N+1 participant-sheet query returns 500 registrations in `< 300 ms`; progressive 50-row rendering keeps mobile scrolling smooth on budget Android phones

**Constraints**: Strictly zero PII (`phone`, `email`, `date_of_birth`, `age`, `gender`, `father_or_spouse_name`, `district`, `notes`) leaked to anonymous visitors or non-staff members (Constitution II); zero hardcoded game/group/samaj names in application logic (Constitution III); full EN/HI bilingual parity, plain wording, `≥ 48 px` touch targets, `≥ 16 px` body text, confirmation before deleting (Constitution V); OpenAPI client regenerated (Constitution VI)

**Scale/Scope**: Community festivals with 50–2,000 registrations, 10–100 edit suggestions, and 10–500 feedback notes

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design Status | Post-Design Status | Verification Notes |
|---|---|---|---|
| **I. Offline-First & Conflict-Audited Sync** | PASS | PASS | Participant lists stay cached offline in `localDb`; approving a `RegistrationEditSuggestion` bumps `version` + `field_updated_at` on `MemberProfile` / `EventRegistration` so offline devices sync cleanly; offline submit attempts show a clear reconnect notice instead of failing silently. |
| **II. Privacy by Default & Scoped RBAC** | PASS | PASS | `GET /participant-sheet/` strictly strips all 8 staff-only fields unless `can_enter_people` / `can_manage_festival` / global unscoped `MEMBER_MANAGER`; `Suggest Edit` accepts private fields blindly without exposing current private values; edit-suggestion review & approval enforces `_can_review_intake` (with `override_cap` restricted to `can_manage_festival`); feedback notes expose only author `full_name` + optional `village_unit` and enforce `IsAuthenticatedMember` on posting and `can_manage_festival` on reply/moderation. |
| **III. Template-Driven Extensibility** | PASS | PASS | Zero hardcoded game, group, or samaj names in code; activity/category labels and dimensions come dynamically from `ActivityModule`, `EventCategory`, and `CategoryModule` (`scripts/check-fixed-names.sh` verified). |
| **IV. Dual-Experience Web + Mobile PWA** | PASS | PASS | Dedicated mobile **Card View** (default `< 768 px`) + optional sticky-column **Sheet View**, desktop **Sheet View** (default `≥ 1024 px`), and tap-friendly `<InfoTip />` popovers instead of hover-only tooltips. |
| **V. Inclusive Participation & Bilingual Parity** | PASS | PASS | Plain everyday EN & HI labels across tabs, source-of-truth banners, Info popovers, Suggest Edit drawer, approval diff cards, and feedback notes (`check:i18n` parity); `≥ 48 px` touch targets, `≥ 16 px` body text, and confirmation dialog before deleting member notes. |
| **VI. Isolated Coexistence & Typed Contracts** | PASS | PASS | Every new endpoint carries `@extend_schema` annotations and regenerates `packages/api-client/schema.yaml` + `src/schema.d.ts` (`just api-schema`). Reuses existing shared OIDC sign-in flow. |

## Project Structure

### Documentation (this feature)

```text
specs/026-public-participant-sheet-feedback/
├── spec.md              # Feature specification + 3 confirmed stakeholder clarifications (Q1:A, Q2:A, Q3:A)
├── plan.md              # This file (/speckit-plan output)
├── research.md          # Phase 0 design decisions & rationale
├── data-model.md        # Phase 1 schema (RegistrationEditSuggestion, EventFeedbackNote, Migration 0026)
├── quickstart.md        # Phase 1 end-to-end validation guide
├── contracts/
│   └── api-and-ui.md    # Phase 1 API & responsive UI contracts
└── checklists/
    └── requirements.md  # Spec quality checklist (16/16 passing)
```

### Source Code (repository root)

```text
apps/api/
├── config/
│   └── settings/base.py                          # Add throttle rates: edit_suggestions, feedback_post
├── events/
│   ├── models.py                                 # Add RegistrationEditSuggestion & EventFeedbackNote
│   ├── migrations/
│   │   └── 0026_registration_edit_suggestions_and_feedback.py
│   ├── serializers_sheet.py                      # NEW: OpenAPI-typed serializers for sheet, edit suggestions & feedback
│   ├── services/
│   │   ├── participant_sheet.py                  # NEW: batched participant sheet builder + edit-suggestion submit/approve/reject
│   │   └── feedback.py                           # NEW: member feedback CRUD, organizer reply & moderation service
│   ├── views_sheet.py                            # NEW: views for participant-sheet, edit-suggestions & feedback endpoints
│   ├── urls.py                                   # Register Spec 026 routes
│   └── tests/
│       └── test_participant_sheet_and_feedback.py # NEW: privacy, RBAC, draw-lock, approval diff, feedback & rate-limit tests

apps/web/
├── messages/
│   ├── en.json                                   # EN strings for participant sheet, InfoTips, Suggest Edit, review inbox & feedback
│   └── hi.json                                   # HI parity strings
└── src/
    ├── lib/
    │   └── events/
    │       └── sheet-api.ts                      # NEW: typed client helpers for sheet, edit suggestions & feedback
    ├── components/
    │   ├── ui/
    │   │   └── info-tip.tsx                      # NEW: accessible tap-friendly Info (i) popover component
    │   └── domain/
    │       ├── event-site/
    │       │   └── event-menu.tsx                # Place Participants tab first in public festival menu
    │       └── events/
    │           ├── participant-sheet.tsx          # NEW: Card View + sticky-column Sheet View + filters + InfoTips
    │           ├── suggest-edit-sheet.tsx         # NEW: plain-language Suggest Edit drawer (public + blind private fields)
    │           ├── event-feedback-section.tsx     # NEW: public-read / member-post comments & organizer replies/moderation
    │           ├── edit-suggestions-panel.tsx     # NEW: staff Current vs. Suggested approval diff cards
    │           ├── intake-requests-tab.tsx        # Mount unified Pre-Registrations | Sheet Edit Suggestions toggle
    │           └── event-manager.tsx              # Sum pending edit suggestions into Requests tab badge
    └── app/[locale]/events/[slug]/
        ├── FestivalHubClient.tsx                  # Add prominent source-of-truth Participant Sheet entry banner
        ├── participants/
        │   └── page.tsx                           # NEW: Festival-wide Master Participant Sheet + Feedback page
        └── activities/[moduleSlug]/
            └── ModuleDetailClient.tsx             # Reorder Participants tab first & default pre-draw + mount Sheet & Feedback

packages/api-client/                               # Regenerated OpenAPI TypeScript client (`just api-schema`)
```

**Structure Decision**: Keep Spec 026 cleanly modularized into dedicated backend files (`events/services/participant_sheet.py`, `events/services/feedback.py`, `events/serializers_sheet.py`, `events/views_sheet.py`) and reusable frontend components (`participant-sheet.tsx`, `suggest-edit-sheet.tsx`, `event-feedback-section.tsx`, `edit-suggestions-panel.tsx`, `info-tip.tsx`) so existing `views.py`, `views_intake.py`, and `intake-requests-tab.tsx` stay lean and maintainable.

## Complexity Tracking

No Constitution violations — all six principles pass cleanly with zero exceptions.
