# API & Sync Contracts: Cultural & Other Event Modules (Slice 04)

**Feature**: `005-cultural-event-modules`  
**Base URL**: `/api/v1/` (OpenAPI generated via `drf-spectacular` → `packages/api-client`)

---

## 1. Module Presets & Configuration (Extended)

### `GET /api/v1/module-presets/`
Now includes Cultural & Other starter presets alongside existing game presets:
- `singing` (`kind: CULTURAL`, `template_type: JUDGE_RUBRIC`)
  - Criteria: `sur_pitch` ("Sur / Pitch", 10, 1.0), `taal_rhythm` ("Taal / Rhythm", 10, 1.0), `expression` ("Expression & Confidence", 10, 1.0)
  - `show_individual_judge_scores_publicly: false`
- `poetry` (`kind: CULTURAL`, `template_type: JUDGE_RUBRIC`)
  - Criteria: `content` ("Content & Originality", 10, 1.0), `delivery` ("Delivery & Voice Modulation", 10, 1.0), `expression` ("Expression", 10, 1.0)
- `speech` (`kind: CULTURAL`, `template_type: JUDGE_RUBRIC`)
  - Criteria: `content` ("Content & Structure", 10, 1.0), `clarity` ("Clarity & Delivery", 10, 1.0), `stage_presence` ("Stage Presence & Time Adherence", 10, 1.0)
- `custom_cultural` (`kind: CULTURAL`, `template_type: JUDGE_RUBRIC`)
  - Default single criterion: `overall` ("Overall Performance", 10, 1.0) — editable by Admin/Organizer
- `participation` (`kind: OTHER`, `template_type: PARTICIPATION`)
  - `template_config: {}`

### `PATCH /api/v1/modules/{module_id}/`
- Validates `template_config` for `JUDGE_RUBRIC` (non-empty `criteria`, unique `key`s, positive `max_score`, positive `weight`, boolean `show_individual_judge_scores_publicly`).
- If existing `JudgeScore` rows exist for the module and rubric criteria change, recomputes all affected `JudgeScore.total_score` and `PerformanceEntry.computed_total_score` safely and includes `has_existing_scores: true` in module detail metadata so the UI can warn Organizers before editing.

---

## 2. Registrations (Extended)

### `POST /api/v1/categories/{category_id}/registrations/`
- Accepts optional `performance_title` (`string`, max 200 chars) on Solo or Group registrations for `CULTURAL` / `OTHER` categories.
- Returned in `EventRegistrationSerializer` (publicly safe display metadata).

---

## 3. Performance Lineup Endpoints

### `GET /api/v1/categories/{category_id}/performances/`
- **Auth**: Public if parent festival `is_published=True`; otherwise requires `can_view_festival`.
- **Response** (`200 OK`): Ordered list of `PerformanceEntry` projections:
  - Always public-safe: `id`, `category_id`, `registration_id`, `performer_name`, `performer_age_group`, `performer_avatar_url`, `is_group`, `title_or_topic`, `order_number`, `status`, `award_label`, `version`, `updated_at`.
  - When `category.winners_published == True` (or caller is Festival Organizer/Admin): also includes `computed_total_score`, `final_rank`, and `remarks`.
  - When `category.winners_published == True` AND `module.template_config.show_individual_judge_scores_publicly == True`: includes `public_judge_breakdown`:
    ```json
    [
      { "judge_label": "Judge 1", "criterion_scores": { "sur_pitch": 8.5, "taal_rhythm": 9.0, "expression": 8.0 }, "total_score": 25.5 }
    ]
    ```
    (Zero real judge names, zero judge IDs, zero private judge remarks.)
  - **Privacy guarantee**: Never includes phone, email, address, DOB, or private judge remarks.

### `POST /api/v1/categories/{category_id}/performances/`
- **Auth**: `can_manage_festival(member, festival_id)` (`403` otherwise).
- **Body**: `{ "id"?: uuid, "registration_id": uuid, "title_or_topic"?: string, "order_number"?: int, "status"?: string, "award_label"?: string, "remarks"?: string }`
- **Response**: `201 Created` (`PerformanceEntry`).

### `POST /api/v1/categories/{category_id}/populate-lineup/`
- **Auth**: `can_manage_festival(member, festival_id)`.
- **Behavior**: Creates `PerformanceEntry` rows for all active (`REGISTERED` / `CHECKED_IN`) registrations in the category that do not yet have a `PerformanceEntry`, preserving sequential `order_number` and copying `registration.performance_title` into `title_or_topic`.
- **Response**: `200 OK` `{ "created_count": int, "performances": [...] }`.

### `PATCH /api/v1/performances/{entry_id}/` & `DELETE /api/v1/performances/{entry_id}/`
- **Auth**: `can_manage_festival(member, festival_id)`.
- Updates `order_number`, `title_or_topic`, `status`, `award_label`, `remarks` (increments `version` and updates `field_updated_at`).

---

## 4. Judge Rubric Scoring Endpoints (Strict Judge Isolation)

### `GET /api/v1/categories/{category_id}/judge-sheet/`
- **Auth**: `can_judge_module(member, module)` (`JUDGE` role scoped to module/festival/global, or Festival Organizer/Admin). `403` for unassigned Judges, Scorers, or regular Members.
- **Response** (`200 OK`):
  ```json
  {
    "category": { "id": "...", "name": "...", "winners_published": false, ... },
    "module": { "id": "...", "name": "Singing", "template_type": "JUDGE_RUBRIC", "template_config": { ... } },
    "festival": { "id": "...", "slug": "...", "title": "..." },
    "performances": [ ... ],
    "my_scores": [ ... ]
  }
  ```
- **Strict Isolation**: `my_scores` is ALWAYS filtered strictly by `judge_member=request.user.member_profile`. Never returns another Judge's scores or remarks.

### `PUT /api/v1/performances/{entry_id}/judge-score/`
- **Auth**: `can_judge_module(member, module)`.
- **Guard**: If `module.template_type != JUDGE_RUBRIC` → `400 Bad Request`. If `category.winners_published == True` → `409 Conflict` with `{ "detail": "Winners already published — ask Organizer to re-open judging." }`.
- **Body**: `{ "id"?: uuid, "criterion_scores": { "<key>": number }, "comment"?: string, "is_submitted": boolean }`
- **Behavior**: Upserts `(entry=entry, judge_member=actor)` idempotently, validates criterion keys & `[0, max_score]` with `0.5` step precision, computes `total_score`, recomputes `entry.computed_total_score` (mean of submitted scores), increments `version`.
- **Response**: `200 OK` (`JudgeScore` serializer + `entry_computed_total_score` for Organizers or `null` for Judges to prevent inferring other judges' scores).

---

## 5. Organizer Cultural Results & Winner Publication

### `GET /api/v1/categories/{category_id}/cultural-results/`
- **Auth**: `can_manage_festival(member, festival_id)` ONLY (`403` for Judges, Scorers, Members, Public).
- **Response** (`200 OK`):
  ```json
  {
    "category_id": "...",
    "winners_published": false,
    "winners_published_at": null,
    "assigned_judges_count": 3,
    "entries": [
      {
        "performance": { ... },
        "submitted_judges_count": 2,
        "draft_judges_count": 1,
        "computed_total_score": 26.25,
        "suggested_rank": 1,
        "is_tied": false,
        "judge_scores": [
          {
            "id": "...",
            "judge_member_id": "...",
            "judge_name": "Ramesh Sharma",
            "criterion_scores": { "sur_pitch": 8.5, "taal_rhythm": 9.0, "expression": 8.5 },
            "total_score": 26.0,
            "comment": "Great voice control",
            "is_submitted": true
          }
        ]
      }
    ]
  }
  ```

### `POST /api/v1/categories/{category_id}/publish-winners/`
- **Auth**: `can_manage_festival(member, festival_id)`.
- **Body**:
  ```json
  {
    "rankings": [
      { "entry_id": "uuid", "final_rank": 1, "award_label": "1st Prize", "remarks": "" },
      { "entry_id": "uuid", "final_rank": 2, "award_label": "2nd Prize" }
    ]
  }
  ```
- **Behavior**: Atomically updates `final_rank`, `award_label`, `remarks` on listed `PerformanceEntry` rows, sets `category.winners_published = True`, `winners_published_at = now()`.
- **Response**: `200 OK` updated cultural results summary.

### `POST /api/v1/categories/{category_id}/unpublish-winners/`
- **Auth**: `can_manage_festival(member, festival_id)`.
- **Behavior**: Sets `category.winners_published = False` (re-opening Judge score edits & late offline sync retries while keeping previously entered `final_rank` / `award_label` intact for review).
- **Response**: `200 OK` `{ "winners_published": false }`.

---

## 6. Offline Bundle, Assignments & Sync Engine Extensions

### `GET /api/v1/festivals/{slug}/offline-bundle/` (Extended)
- Adds `performances: PerformanceEntry[]` and `judge_scores: JudgeScore[]`.
- **Strict Judge Isolation**: `judge_scores` contains ONLY `judge_member = actor` for Judges (never other Judges' scores); empty for unauthenticated / regular Members; all scores only for Festival Organizers/Admins.

### `GET /api/v1/work/assignments/` (Extended)
- Includes `assigned_cultural_categories` for assigned Judges and Festival Organizers/Admins, with `scored_count` (count of `JudgeScore` with `is_submitted=True` by `actor`) and `total_performances_count`.

### `POST /api/v1/sync/push/` (Extended)
- Registers two new entity handlers:
  - `entity_type: "PerformanceEntry"` → requires `can_manage_festival`; supports creating/updating `title_or_topic`, `order_number`, `status`, `award_label`, `remarks`; field-level LWW + `SyncConflict` on overlapping concurrent edits.
  - `entity_type: "JudgeScore"` → requires `can_judge_module` AND `judge_member == actor` (enforces Judge isolation even on forged payloads); rejects with `REJECTED` + `"Winners already published — ask Organizer to re-open judging."` if `category.winners_published == True`; validates rubric criteria; recomputes `total_score` & `PerformanceEntry.computed_total_score`; creates `SyncConflict` if same Judge edits overlapping fields on two offline devices.

### `GET /api/v1/sync/pull/` (Extended)
- Returns delta arrays for `performances` (visible festivals) and `judge_scores` (strictly scoped: own scores for Judges, all scores for Festival Organizers/Admins, empty for Members).
