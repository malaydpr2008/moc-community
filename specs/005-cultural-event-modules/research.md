# Phase 0 Research: Cultural & Other Event Modules (Slice 04)

**Feature**: `005-cultural-event-modules`  
**Date**: 2026-12-18

---

## Decision 1: Where `PerformanceEntry` and `JudgeScore` Live in the Backend

- **Decision**: Extend the existing `apps/api/events/` Django app (`models.py`, `permissions.py`, `serializers.py`, `views.py`, `urls.py`, plus new service module `events/services/cultural.py` and extended `events/services/templates.py` and `events/services/sync_handlers.py`).
- **Rationale**: `Festival`, `ActivityModule` (already containing `Kind.CULTURAL` / `Kind.OTHER` and `TemplateType.JUDGE_RUBRIC` / `TemplateType.PARTICIPATION`), `EventCategory`, `Team`, and `EventRegistration` already live in `events`. Co-locating `PerformanceEntry` and `JudgeScore` avoids cross-app circular foreign keys, reuses `events/permissions.py` and `FestivalOfflineBundleView`, and keeps migrations linear (`events.0002_cultural_modules`).
- **Alternatives considered**: Creating a separate `cultural` Django app. Rejected because `EventCategory`, `EventRegistration`, `WorkAssignmentsView`, and `FestivalOfflineBundleView` would require bidirectional imports and duplicate permission/serializer helpers.

---

## Decision 2: Rubric Configuration & Validation Design

- **Decision**: Extend `events/services/templates.py` with `JUDGE_RUBRIC` and `PARTICIPATION` template validators, starter presets (`singing`, `poetry`, `speech`, `custom_cultural`, `participation`), and a deterministic weighted total calculator (`Decimal` quantized to 2 decimal places).
- **Rationale**: Keeps all 6 `ActivityModule.TemplateType` definitions in one unified registry (`MODULE_PRESETS`, `validate_template_config`), so the existing `/api/v1/module-presets/` endpoint and Admin Module Builder automatically surface cultural presets alongside sports presets.
- **Template Config Schema**:
  - `JUDGE_RUBRIC`:
    ```json
    {
      "criteria": [
        { "key": "sur_pitch", "label": "Sur / Pitch", "max_score": 10, "weight": 1.0 },
        { "key": "taal_rhythm", "label": "Taal / Rhythm", "max_score": 10, "weight": 1.0 },
        { "key": "expression", "label": "Expression & Confidence", "max_score": 10, "weight": 1.0 }
      ],
      "show_individual_judge_scores_publicly": false
    }
    ```
  - `PARTICIPATION`: `{}` (no rubric criteria required).
- **Alternatives considered**: Storing criteria in a separate `RubricCriterion` relational table. Rejected because Constitution Principle III explicitly prescribes JSONB `template_config` for template-driven extensibility without schema migrations.

---

## Decision 3: Score Computation & Multi-Judge Aggregation Semantics

- **Decision**:
  1. Each `JudgeScore.total_score` = `sum(Decimal(str(score)) * Decimal(str(criterion.weight)))` over matching configured criteria, quantized to `0.01` (`ROUND_HALF_UP`).
  2. Criterion scores must be numeric, `0 <= score <= max_score`, and step-aligned to `0.5` increments (or exact integer/half-point values) so mobile quick-tap pills and `0.5` steppers validate identically on client and server.
  3. Each `PerformanceEntry.computed_total_score` = arithmetic mean of `total_score` across all `JudgeScore` rows for that entry where `is_submitted = True` (excluding `is_submitted = False` drafts), quantized to `0.01`. Returns `None` if zero submitted scores exist.
  4. `recompute_performance_score(entry)` runs inside a transaction whenever a `JudgeScore` is saved/submitted (REST or Sync) or when a module's rubric weights are updated.
- **Rationale**: Averaging submitted judges handles partial judge coverage fairly (e.g., 2 of 3 judges scored an entry) without penalizing a performer for an absent/recused judge, while showing `submitted_judges_count` to Organizers.
- **Alternatives considered**: Summing all judges' totals. Rejected because a missing judge would unfairly drop a performer's score by 33%+.

---

## Decision 4: Strict Judge Isolation & Public Anonymized Breakdown

- **Decision**:
  - **Judge API & Sync Pull**: When `actor` has `JUDGE` access (and is NOT an Organizer/Admin for that festival), every read endpoint (`GET /api/v1/categories/{id}/performances/`, `GET /api/v1/festivals/{slug}/offline-bundle/`, `GET /api/v1/sync/pull/`) filters `JudgeScore` strictly by `judge_member_id = actor.id`. No other Judge's `JudgeScore` rows, names, or comments ever leave the server.
  - **Organizer/Admin Tally**: `GET /api/v1/categories/{id}/cultural-results/` is restricted exclusively to `can_manage_festival(member, festival_id)` and returns full per-judge breakdowns with real Judge display names, draft vs. submitted status, tie indicators, and computed totals.
  - **Public Showcase (`show_individual_judge_scores_publicly = true` + `winners_published = true`)**: Public serializers assign deterministic anonymous labels (`"Judge 1"`, `"Judge 2"`, ... sorted stably by `judge_member_id` within the category) with numeric `criterion_scores` and `total_score` ONLY — never `judge_member_id`, never `full_name`, and never `comment`.
- **Rationale**: Satisfies Constitution Principle II ("Judges MUST only view and edit their own `JudgeScore` entries") and Clarifications Session 2026-12-18 Q1.
- **Alternatives considered**: Filtering other judges' scores on the frontend. Rejected as an unacceptable security/privacy leak.

---

## Decision 5: Winner Publication Lock & Late Offline Judge Sync

- **Decision**:
  - Add `winners_published: BooleanField(default=False)` and `winners_published_at: DateTimeField(null=True, blank=True)` to `EventCategory`.
  - `POST /api/v1/categories/{id}/publish-winners/` atomically persists Organizer-confirmed `final_rank`, `award_label`, and `remarks` on each `PerformanceEntry` and sets `category.winners_published = True`.
  - `POST /api/v1/categories/{id}/unpublish-winners/` sets `category.winners_published = False` so Organizers can re-open judging for late offline judge sheets or corrections.
  - While `category.winners_published` is `True`, both REST (`PUT /api/v1/performances/{id}/judge-score/`) and `JudgeScoreSyncHandler` reject `JudgeScore` writes with HTTP `409` / sync `REJECTED` and message `"Winners already published — ask Organizer to re-open judging"`. The PWA keeps the mutation in `sync_outbox` with status `REJECTED` (visible in `SyncDrawer` with retry) so zero offline data is ever lost.
- **Rationale**: Directly implements Clarifications Session 2026-12-18 Q2 and guarantees published rankings never silently drift.
- **Alternatives considered**: Silently accepting late judge scores without updating ranks. Rejected because it creates hidden discrepancies between Judge screens and published results.

---

## Decision 6: Optional Member Self-Submission of `title_or_topic`

- **Decision**: Add optional `performance_title = models.CharField(max_length=200, blank=True)` to `EventRegistration`. When a Member registers for a `CULTURAL` or `OTHER` category, the registration form shows an optional "Performance Title / Topic" input. When an Organizer runs "Populate Lineup from Registrations" (`POST /api/v1/categories/{id}/populate-lineup/`), each created `PerformanceEntry.title_or_topic` is pre-filled from `registration.performance_title`, and remains editable by Organizers/Admins at any time.
- **Rationale**: Directly implements Clarifications Session 2026-12-18 Q3 without creating premature `PerformanceEntry` rows before Organizers finalize the stage lineup.
- **Alternatives considered**: Auto-creating `PerformanceEntry` on every registration. Rejected because withdrawn/unchecked-in registrations would clutter the stage order before check-in.

---

## Decision 7: Offline Sync Handlers & Dexie Schema Upgrade

- **Decision**:
  - Register `PerformanceEntrySyncHandler` (`entity_type = "PerformanceEntry"`) and `JudgeScoreSyncHandler` (`entity_type = "JudgeScore"`) in `apps/api/events/services/sync_handlers.py` and `apps/api/sync_engine/handlers.py`.
  - Extend `sync/pull` in `apps/api/sync_engine/services.py` to include `performances` (for visible festivals) and `judge_scores` (strictly scoped: own scores for Judges, all scores for Festival Organizers/Admins, empty for public/regular Members).
  - Upgrade Dexie `moc_community_local` in `apps/web/src/lib/offline/db.ts` from `version(2)` to `version(3)` with typed `LocalPerformanceRecord` and `LocalJudgeScoreRecord` interfaces (preserving the pre-allocated `performances` and `judge_scores` tables and adding `winners_published` on `LocalCategoryRecord`).
  - Update `accounts/services/guests.py` (`merge_guest_into_profile`) to also transfer any `JudgeScore` rows (unlikely for guests, but complete) while existing `EventRegistration` & `Team` transfer already preserves all `PerformanceEntry` links seamlessly.
- **Rationale**: Zero breaking changes to existing IndexedDB stores; full offline-first parity with Slice 03's `Match` scoring flow.
