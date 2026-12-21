# API & UI Contracts: Offline-Ready Tournament Paperwork Kit, Mass-Start Direct Podium Scoring & Stage Calling Queue

**Feature**: `030-offline-paperwork-podium-and-stage`  
**Date**: 2026-12-21  
**OpenAPI Spec**: Regenerated via `drf-spectacular` into `packages/api-client/schema.yaml` and `packages/api-client/src/schema.d.ts`

---

## 1. OpenAPI Enum Overrides (`apps/api/config/settings/base.py`)

Verify zero collisions with existing `ENUM_NAME_OVERRIDES`:
- `"CategoryFormatEnum": "events.models.EventCategory.Format"` — `MANUAL`, `KNOCKOUT`, `ROUND_ROBIN`, `GROUPS_KNOCKOUT`, `DIRECT_PODIUM`
- `"PerformanceEntryStatusEnum": "events.models.PerformanceEntry.Status"` *(already registered; now adds `UP_NEXT`)* — `SCHEDULED`, `UP_NEXT`, `PERFORMING`, `COMPLETED`, `ABSENT`
- `"DirectPodiumHeatStatusEnum": "events.models.DirectPodiumHeat.Status"` — `PENDING`, `IN_PROGRESS`, `COMPLETED`
- `"PaperworkDocTypeEnum"`: `[("all", "All"), ("brackets", "Brackets"), ("scorecards", "Scorecards"), ("rubrics", "Judge Rubrics"), ("heats", "Mass-Start Heats"), ("stage_queue", "Stage Calling Queue")]`
- `"PaperworkScopeEnum"`: `[("FULL_FESTIVAL", "Full Festival"), ("ASSIGNED_ACTIVITIES", "Assigned Activities")]`

---

## 2. RBAC Permission Matrix

| Capability / Endpoint | Anonymous / Plain Member | Scoped Judge (`can_judge_module`) | Scoped Scorer (`can_score_module`) | Member Manager (`MEMBER_MANAGER`) | Festival Organizer (`can_manage_festival`) | Global Site Admin (`is_global_admin`) |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /festivals/<slug>/paperwork-pack/` | `403` | Assigned modules only | Assigned modules only | Full festival | Full festival | Full festival (unrestricted) |
| Configure `DIRECT_PODIUM` format / `PUT /categories/<id>/calling-queue/` (lock/order/time) | `403` | `403` | `403` | `403` | Allowed | Allowed |
| `GET/POST /categories/<id>/heats/`, `PATCH/DELETE /podium-heats/<id>/`, `POST /categories/<id>/heats/advance/` | `403` | `403` | Assigned modules | `403` | Allowed | Allowed |
| `GET/PUT/DELETE /categories/<id>/podium/` & offline `CategoryPodium` / `DirectPodiumHeat` sync | `403` | `403` | Assigned modules | `403` | Allowed | Allowed |
| `POST /performances/<id>/stage-status/` & offline `PerformanceEntry` `status`-only sync | `403` | `403` | Assigned modules | `403` | Allowed | Allowed |
| Public activity page, Winners, `my-sheet-status`, `me/entries` (Confirmed Slot # + Session Start Time + Live Now On Stage) | Public / Own entries (zero PII, zero `calling_slot_duration_minutes`) | Same | Same | Same | Same | Same |

---

## 3. REST Endpoints

### 3.1 One-Stop Printable Tournament Paperwork Pack (US1)

#### `GET /api/v1/festivals/<slug>/paperwork-pack/`
- **Operation ID**: `getFestivalPaperworkPack`
- **Auth**: `IsAuthenticatedMember` + `get_printable_module_ids(actor, festival)` (returns `403` if caller has zero printable modules in the festival or explicitly requests an unassigned `module_id` / `category_id`).
- **Response Headers**: `Cache-Control: private, no-store` (prevents shared-device/proxy caching of staff paperwork payloads including staff-only `calling_slot_duration_minutes`).
- **Query Parameters**:
  - `doc_type` (`PaperworkDocTypeEnum`, default `all`)
  - `module_id` (optional UUID; may be repeated to filter to specific permitted modules)
  - `category_id` (optional UUID; may be repeated to filter to specific permitted categories)
  - `blank_count` (optional integer `0..50`, default `0`; generates `N` blank scorecards **per selected game module/template**, and `N` blank numbered slots when rendering an undrawn bracket)
  - `judge_copies` (optional integer `1..10`, default `1`)
- **Privacy Invariant (FR-006)**: Response MUST NEVER include `phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, `verification_note`, `review_note`, `notes` (staff notes), or any payment receipt/status data.
- **Response `200 OK`** (`PaperworkPackResponseSerializer`):
  ```json
  {
    "festival": {
      "id": "uuid",
      "slug": "annual-festival",
      "title": "Community Sports & Cultural Festival",
      "title_hi": "सामुदायिक खेल एवं सांस्कृतिक महोत्सव",
      "start_date": "2026-12-28",
      "end_date": "2026-12-29",
      "venue": "Community Ground",
      "venue_hi": "सामुदायिक मैदान"
    },
    "generated_at": "2026-12-27T18:00:00Z",
    "scope": "FULL_FESTIVAL",
    "doc_type": "all",
    "blank_count": 0,
    "judge_copies": 3,
    "modules": [
      {
        "id": "uuid",
        "slug": "activity-1",
        "name": "Activity Name",
        "name_hi": "गतिविधि नाम",
        "kind": "GAME",
        "template_type": "SETS_POINTS",
        "template_config": { "best_of": 3, "points_to_win": 21 },
        "categories": [
          {
            "id": "uuid",
            "name": "Open Singles",
            "name_hi": "ओपन एकल",
            "entry_type": "SOLO",
            "format": "KNOCKOUT",
            "draw_state": "LOCKED",
            "calling_queue_locked": false,
            "calling_session_starts_at": null,
            "calling_slot_duration_minutes": null,
            "calling_stage_label": "",
            "calling_stage_label_hi": "",
            "participants": [
              {
                "serial_no": 1,
                "registration_id": "uuid",
                "display_name": "Aarav Sharma",
                "display_name_hi": "आरव शर्मा",
                "village_unit": "North Zone",
                "village_unit_hi": "उत्तरी क्षेत्र",
                "seed_number": 1,
                "team_member_names": [],
                "performance_title": ""
              }
            ],
            "matches": [
              {
                "match_number": 1,
                "round_number": 1,
                "round_label": "Quarterfinal",
                "round_label_hi": "क्वार्टर फाइनल",
                "stage": "KNOCKOUT",
                "group_label": "",
                "bracket_position": 1,
                "court_or_table": "Court 1",
                "scheduled_at": null,
                "side_a_name": "Aarav Sharma",
                "side_a_name_hi": "आरव शर्मा",
                "side_a_village": "North Zone",
                "side_a_village_hi": "उत्तरी क्षेत्र",
                "side_a_seed": 1,
                "side_b_name": "Rohan Verma",
                "side_b_name_hi": "रोहन वर्मा",
                "side_b_village": "South Zone",
                "side_b_village_hi": "दक्षिणी क्षेत्र",
                "side_b_seed": 4,
                "is_bye": false,
                "status": "SCHEDULED"
              }
            ],
            "heats": [],
            "podium": [],
            "performances": []
          }
        ]
      }
    ]
  }
  ```

---

### 3.2 Mass-Start / Multi-Heat Direct Podium Endpoints (US2)

#### `GET /api/v1/categories/<category_id>/heats/`
- **Operation ID**: `listCategoryPodiumHeats`
- **Auth**: `IsAuthenticatedMember` + `can_score_module`
- **Response `200 OK`**: `{ "heats": DirectPodiumHeatSerializer[] }`

#### `POST /api/v1/categories/<category_id>/heats/`
- **Operation ID**: `createOrGenerateCategoryPodiumHeats`
- **Auth**: `IsAuthenticatedMember` + `can_score_module` + `assert_activity_editable`
- **Request Body** (`DirectPodiumHeatCreateOrGenerateSerializer`):
  - Mode A — Auto-generate balanced heats:
    ```json
    {
      "action": "generate",
      "round_number": 1,
      "heat_size": 8,
      "heat_count": null,
      "only_checked_in": false,
      "replace_existing_round": true
    }
    ```
  - Mode B — Manual single heat creation:
    ```json
    {
      "action": "create",
      "id": "optional-client-uuid",
      "round_number": 1,
      "heat_number": 1,
      "label": "Heat 1",
      "is_final": false,
      "participant_registration_ids": ["uuid-1", "uuid-2"]
    }
    ```
- **Response `201 Created`**: `{ "heats": DirectPodiumHeatSerializer[] }`

#### `PATCH /api/v1/podium-heats/<heat_id>/` & `DELETE /api/v1/podium-heats/<heat_id>/`
- **Operation IDs**: `updateDirectPodiumHeat`, `deleteDirectPodiumHeat`
- **Auth**: `IsAuthenticatedMember` + `can_score_module` + `assert_activity_editable`
- **PATCH Request**: Any subset of `label`, `is_final`, `status`, `participant_registration_ids`, `qualifier_registration_ids`, `notes`. Increments `version`, updates `field_updated_at`, and records `core.history`.
- **DELETE Response**: `204 No Content`. (Destructive heat deletion and `replace_existing_round` bulk regeneration are online-only; UI clearly states when offline.)

#### `POST /api/v1/categories/<category_id>/heats/advance/`
- **Operation ID**: `advanceCategoryPodiumHeats`
- **Auth**: `IsAuthenticatedMember` + `can_score_module` + `assert_activity_editable`
- **Request Body**:
  ```json
  {
    "from_round_number": 1,
    "as_final": true,
    "heat_size": null,
    "label": "Final"
  }
  ```
- **Behavior**: Collects all deduplicated `qualifier_registration_ids` across heats in `from_round_number` (400 if empty), creates `round_number = from_round_number + 1` (either a single Final heat when `as_final=true` or balanced semi-final heats when `heat_size` is provided), and marks prior heats `COMPLETED`.
- **Response `201 Created`**: `{ "heats": DirectPodiumHeatSerializer[] }`

#### `GET / PUT / DELETE /api/v1/categories/<category_id>/podium/` *(Extended Existing Endpoint)*
- **Auth**: Relaxed from `can_manage_festival` to `can_score_module` (plus `assert_activity_editable` on write) so authorized Scorers, Organizers, and Site Admins can save/publish podiums.
- **PUT Request** (`QuickPodiumWriteSerializer` extended):
  ```json
  {
    "places": [
      { "rank": 1, "registration_id": "uuid-a", "result_note": "11.8s" },
      { "rank": 2, "registration_id": "uuid-b", "result_note": "12.1s" },
      { "rank": 3, "registration_id": "uuid-c", "result_note": "12.4s" },
      { "rank": 3, "registration_id": "uuid-d", "result_note": "12.4s" }
    ],
    "publish": true
  }
  ```
- **Validation**: Supports up to 4 tied entries per rank (`1..3`), `min_length=1` and `max_length=12` entries total (use `DELETE /categories/<category_id>/podium/` to clear), optional 2nd/3rd places (`Q2: A`), zero duplicate registrations across ranks.
- **Response `200 OK`** (both `GET` and `PUT`, reusing `_place()`):
  ```json
  {
    "places": [
      { "rank": 1, "registration_id": "uuid-a", "name": "...", "avatar_url": null, "result_note": "11.8s" }
    ],
    "winners_published": true,
    "category_version": 4
  }
  ```
- `PodiumPlaceSerializer` (used by `FestivalWinnersView`, `WinnersListView`, `CategoryDetailView`, and `CategoryPodiumView`) includes optional `result_note: str` (default `""`).

---

### 3.3 Locked Stage Calling Queue Endpoints (US3)

#### `PUT /api/v1/categories/<category_id>/calling-queue/`
- **Operation ID**: `configureCategoryCallingQueue`
- **Auth**: `IsAuthenticatedMember` + `can_manage_festival`
- **Request Body** (`CallingQueueConfigSerializer`):
  ```json
  {
    "ordered_entry_ids": ["perf-uuid-1", "perf-uuid-2", "perf-uuid-3"],
    "calling_queue_locked": true,
    "calling_session_starts_at": "2026-12-28T19:00:00+05:30",
    "calling_slot_duration_minutes": 5,
    "calling_stage_label": "Main Stage",
    "calling_stage_label_hi": "मुख्य मंच"
  }
  ```
- **Behavior**:
  - Atomically renumbers `PerformanceEntry.order_number` (`1..N`) when `ordered_entry_ids` is supplied (validating all IDs belong to `category_id`).
  - Updates `calling_queue_locked`, `calling_queue_locked_at`, `calling_session_starts_at`, `calling_slot_duration_minutes`, `calling_stage_label`, `calling_stage_label_hi`, increments `EventCategory.version`, and writes `core.history` (`event.calling_queue.update`).
  - While `calling_queue_locked=True`, `populate_category_lineup` and individual `order_number` edits via `PATCH /performances/<id>/` return `409 calling_queue_locked` (Organizers either reorder atomically through `PUT /calling-queue/` or unlock first).
- **Response `200 OK`**: Returns updated calling queue metadata + ordered `PerformanceEntrySerializer[]`.

#### `POST /api/v1/performances/<entry_id>/stage-status/`
- **Operation ID**: `updatePerformanceStageStatus`
- **Auth**: `IsAuthenticatedMember` + `can_score_module` + `assert_activity_editable`
- **Request Body**:
  ```json
  {
    "status": "PERFORMING",
    "auto_complete_current": true
  }
  ```
- **Behavior**:
  - Transitions `entry.status` to one of `SCHEDULED`, `UP_NEXT`, `PERFORMING`, `COMPLETED`, `ABSENT`.
  - When `status == "PERFORMING"` and `auto_complete_current` is `true`, marks any other currently `PERFORMING` entry in the same category as `COMPLETED` (and triggers `mark_linked_blocks_completed` for it).
  - Increments `entry.version` and updates `entry.field_updated_at["status"]`.
- **Response `200 OK`**: `{ "performance": PerformanceEntrySerializer, "now_on_stage_slot": 2, "up_next_slot": 3 }`

#### Extended Public & Personal Status Fields (Zero Public Clock Estimates — Q3: A)
- **`EventCategorySerializer` & `CategoryDetailSerializer`**:
  - Public fields on `EventCategorySerializer` (hydrated into Dexie `LocalCategoryRecord` via `FestivalOfflineBundleView`, `ModuleDetailView`, and `sync/pull`): `calling_queue_locked`, `calling_session_starts_at`, `calling_stage_label`, `calling_stage_label_hi`.
  - Staff-only field on `EventCategorySerializer` / `CategoryDetailSerializer`: `calling_slot_duration_minutes` (serialized strictly when request/actor context has `can_score_module` / `can_manage_festival`; `null` for public/plain-member callers — all callers including `FestivalOfflineBundleView`, `ModuleDetailView`, `CategoryDetailView`, and `build_pull_delta` pass staff context).
  - Additional detail fields on `CategoryDetailSerializer`: `now_on_stage_slot` (`int | null`), `up_next_slot` (`int | null`), `podium` (`PodiumPlaceSerializer[]` when `winners_published=True`).
- **`FestivalOfflineBundleView` (`AllowAny`) & `sync/pull` Privacy Gating**:
  - `podium_heats` (containing staff scorer `notes`) and unpublished `category_podiums` (`winners_published=False`) are emitted strictly for modules where the caller satisfies `can_score_module`; anonymous and plain-member callers receive `podium_heats: []` and only `winners_published=True` `category_podiums`.
- **`FestivalMySheetStatusView` (`my_entries[]`) & `MyEntriesView` (`[]`)**:
  - Additive optional fields on each entry item (populated only when `category.calling_queue_locked=True` and a `PerformanceEntry` exists for the registration):
    - `calling_slot_number`: `int | null`
    - `calling_session_starts_at`: `datetime | null`
    - `calling_stage_label`: `str`
    - `calling_stage_label_hi`: `str`
    - `calling_entry_status`: `PerformanceEntryStatusEnum | null`
    - `calling_now_on_stage_slot`: `int | null`

---

### 3.4 Offline Sync Mutation Payloads (`POST /api/v1/sync/push`)

1. **`entity_type: "DirectPodiumHeat"`**:
   - `entity_id`: Heat UUID (client-generated UUIDv4 for offline create; `(category_id, round_number, heat_number)` collisions resolved cleanly via `resolve_instance` / `InvalidSyncPayloadError`, never 500)
   - `payload`: `{ category_id, round_number, heat_number, label, is_final, status, participant_registration_ids, qualifier_registration_ids, notes }`
2. **`entity_type: "CategoryPodium"`**:
   - `entity_id`: `category_id`
   - `base_version`: `EventCategory.version` (handler `snapshot()` projects strictly `podium_places` & `winners_published` so unrelated `EventCategory` edits never false-conflict)
   - `payload`: `{ podium_places: [{ rank, registration_id, result_note }], winners_published: true }`
3. **`entity_type: "PerformanceEntry"`** *(extended)*:
   - Existing payload fields; `status` now accepts `"UP_NEXT"`. Scoped Scorers (`can_score_module` + `assert_activity_editable`) are permitted when `payload` modifies only `status`.

---

## 4. Frontend Routes & UI Contracts (`apps/web`)

| Route / Component | Audience | Key Capabilities & Guardrails |
| --- | --- | --- |
| `/work/events/[slug]/paperwork` (`PaperworkPackHub`) | Global Site Admins, Organizers, Member Managers, scoped Scorers & Judges | Scope selector (locked to assigned activities for Scorers/Judges), document-type filter (`All`, `Brackets`, `Scorecards`, `Judge Rubrics`, `Mass-Start Heats`, `Stage Calling Queue`), language toggle (`EN`, `HI`, `EN + HI`), `blank_count` (0–50 per selected module), `judge_copies` (1–10), live A4 preview, single-click `window.print()` with `@media print` page breaks, `print:hidden` `/work` chrome, and zero PII |
| `/work/podium/[categoryId]` (`DirectPodiumScorer`) | Global Site Admins, Organizers, scoped Scorers | Mobile-first (≥ 48 px targets, zero overflow at 360 px) searchable bilingual participant picker, optional **Heats** tab (auto-group balanced heats, move participants, tap **Qualified**, **Advance to Final**, shortcut to print Heat Sheet), direct **Podium** tab (1st/2nd/3rd, "+ Add tied winner", optional 3rd, optional result remark, **Save & Publish Podium**), 100% offline-first via Dexie + `sync_outbox` |
| `/work/stage/[categoryId]` (`StageCallingQueuePanel`) | Global Site Admins, Organizers (setup/lock/reorder), scoped Scorers (live backstage stepping) | Organizer setup: up/down reorder buttons, session date/start time, optional planning slot duration, optional stage label, **Lock & Publish Calling List**, **Print Anchor Cue Sheet**. Backstage runner: one-tap **Up Next**, **On Stage**, **Done**, **Absent** buttons (≥ 48 px), offline-first via `PerformanceEntry` outbox |
| `EventManager` (`apps/web/src/components/domain/events/event-manager.tsx`) | Festival Staff | Prominent **"Print Paperwork Pack"** button linking to `/work/events/[slug]/paperwork`; Direct Podium format option when creating/editing categories + embedded `DirectPodiumScorer` / `StageCallingQueuePanel` links |
| `ModuleDetailClient.tsx` & `CulturalLineupView.tsx` | Public & Signed-in Participants | Renders Direct Podium published winners (including tied ranks & result notes); for locked calling queues shows **Session Start Time**, stage label, live **"Now On Stage: Slot #X"** banner, `UP_NEXT` badge, and confirmed Slot #s (never auto-calculated per-slot clock times) |
| `MySheetStatusStrip.tsx` & `MyEntriesCard` | Signed-in Participants | Surfaces confirmed **Slot #X**, **Session Start Time**, and live stage progress (*"Now on stage: Slot #2 · Your slot: #5"*) |
