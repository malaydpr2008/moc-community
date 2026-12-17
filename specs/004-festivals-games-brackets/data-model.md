# Data Model: Slice 03 — Festivals, Game Modules, Scoring & Brackets

All primary keys are client-generatable **UUIDv4** (`models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)`). Mutable offline-synced entities carry `version` (monotonic `PositiveIntegerField(default=1)`), `field_updated_at` (`JSONField(default=dict)`), `created_at`, and `updated_at`.

## 1. Backend Relational Schema (`apps/api/events/models.py`)

### 1.1 `Festival`
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | UUID | PK, client-generatable |
| `title` | CharField(160) | Required, rendered verbatim |
| `slug` | SlugField(160) | Unique, auto-generated from title if omitted |
| `description` | TextField | Blank allowed |
| `start_date` | DateField | Nullable (null for casual bucket) |
| `end_date` | DateField | Nullable; validated `end_date >= start_date` when both set |
| `venue` | CharField(200) | Blank allowed |
| `is_published` | BooleanField | Default `False` (True for casual bucket) |
| `is_casual_bucket` | BooleanField | Default `False`; unique partial constraint `is_casual_bucket=True` (at most 1) |
| `status` | CharField(32) | `DRAFT`, `OPEN_FOR_REGISTRATION`, `LIVE`, `COMPLETED`, `ARCHIVED` |
| `created_by` | FK → `MemberProfile` | Nullable (`SET_NULL`) |
| `version`, `field_updated_at`, `created_at`, `updated_at` | Sync metadata | Standard |

### 1.2 `ActivityModule`
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | UUID | PK |
| `festival` | FK → `Festival` | `CASCADE`, `related_name="modules"` |
| `name` | CharField(120) | Required |
| `slug` | SlugField(120) | Unique per `(festival, slug)` |
| `kind` | CharField(16) | `GAME`, `CULTURAL`, `OTHER` (Slice 03 uses `GAME`) |
| `template_type` | CharField(32) | `SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`, `JUDGE_RUBRIC`, `PARTICIPATION` |
| `template_config` | JSONField | Validated against `template_type` schema |
| `rules_summary` | TextField | Blank allowed |
| `display_order` | PositiveIntegerField | Default `0` |
| `version`, `field_updated_at`, `created_at`, `updated_at` | Sync metadata | Standard |

### 1.3 `EventCategory`
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | UUID | PK |
| `module` | FK → `ActivityModule` | `CASCADE`, `related_name="categories"` |
| `name` | CharField(120) | Required (e.g., *Open Men's Singles*) |
| `entry_type` | CharField(16) | `SOLO`, `DOUBLES`, `TEAM`, `GROUP` |
| `format` | CharField(16) | `MANUAL`, `KNOCKOUT`, `ROUND_ROBIN` |
| `age_group_filter` | CharField(32) | Blank allowed |
| `gender_filter` | CharField(32) | Blank allowed |
| `max_participants` | PositiveIntegerField | Nullable |
| `registration_open` | BooleanField | Default `True` |
| `version`, `field_updated_at`, `created_at`, `updated_at` | Sync metadata | Standard |

### 1.4 `Team` & `TeamMember`
- **`Team`**:
  - `id` (UUID, PK), `category` (FK → `EventCategory`, `CASCADE`), `name` (CharField 120), `captain_member` (FK → `MemberProfile`, nullable `SET_NULL`), `created_at`, `updated_at`.
- **`TeamMember`**:
  - `id` (UUID, PK), `team` (FK → `Team`, `CASCADE`, `related_name="members"`), `member` (FK → `MemberProfile`, nullable `SET_NULL`), `guest_name` (CharField 120, blank allowed), `role_label` (CharField 60, blank allowed).
  - Constraint: `member IS NOT NULL OR guest_name != ""` (supports privacy-safe member self-registration with typed roster labels + full Member/Guest linking by Organizers/Scorers).

### 1.5 `EventRegistration`
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | UUID | PK, client-generatable (supports offline walk-ins) |
| `category` | FK → `EventCategory` | `CASCADE`, `related_name="registrations"` |
| `member` | FK → `MemberProfile` | Nullable (`CASCADE`, set for `SOLO`) |
| `team` | FK → `Team` | Nullable (`CASCADE`, set for `DOUBLES`/`TEAM`/`GROUP`) |
| `status` | CharField(24) | `REGISTERED`, `CHECKED_IN`, `WITHDRAWN`, `DISQUALIFIED` |
| `seed_number` | PositiveIntegerField | Nullable |
| `registered_by` | FK → `MemberProfile` | Nullable (`SET_NULL`) |
| `version`, `field_updated_at`, `created_at`, `updated_at` | Sync metadata | Standard |

**Constraints**:
- Exactly one of `member` or `team` is set (`CheckConstraint`).
- Partial unique constraints for active registrations (`status IN ('REGISTERED', 'CHECKED_IN')`) on `(category, member)` where `member IS NOT NULL` and `(category, team)` where `team IS NOT NULL` to prevent duplicate active registrations.

### 1.6 `Match`
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | UUID | PK, client-generatable (supports offline manual & casual matches) |
| `category` | FK → `EventCategory` | `CASCADE`, `related_name="matches"` |
| `round_label` | CharField(64) | e.g., `Round 1`, `Quarter-Final`, `Semi-Final`, `Final`, `Casual` |
| `round_number` | PositiveIntegerField | Default `1` (orders bracket columns & round-robin rounds) |
| `bracket_position` | PositiveIntegerField | Nullable (1-indexed within round for Knockout trees) |
| `next_match` | FK → `self` | Nullable (`SET_NULL`) |
| `next_match_slot` | CharField(1) | `""`, `"A"`, `"B"` (which slot in `next_match` receives the winner) |
| `scheduled_at` | DateTimeField | Nullable |
| `court_or_table` | CharField(64) | Blank allowed |
| `side_a_registration` | FK → `EventRegistration` | Nullable (`SET_NULL`) |
| `side_b_registration` | FK → `EventRegistration` | Nullable (`SET_NULL`) |
| `side_a_label` | CharField(120) | Blank allowed (used for quick casual display label fallback) |
| `side_b_label` | CharField(120) | Blank allowed (used for quick casual opponent name when opponent is not a registered member) |
| `score_payload` | JSONField | Validated against `category.module.template_type` |
| `winner_registration` | FK → `EventRegistration` | Nullable (`SET_NULL`) |
| `winner_side` | CharField(1) | `""`, `"A"`, `"B"` (works uniformly for both tournament registrations and casual quick opponents) |
| `is_draw` | BooleanField | Default `False` |
| `status` | CharField(24) | `SCHEDULED`, `IN_PROGRESS`, `COMPLETED`, `WALKOVER`, `CANCELLED` |
| `notes` | TextField | Blank allowed |
| `recorded_by` | FK → `MemberProfile` | Nullable (`SET_NULL`) |
| `version`, `field_updated_at`, `created_at`, `updated_at` | Sync metadata | Standard |

---

## 2. State Transitions & Invariants

- **Match Status**:
  - `SCHEDULED` → `IN_PROGRESS` → `COMPLETED` | `WALKOVER` | `CANCELLED`.
  - In `KNOCKOUT` categories: `COMPLETED` and `WALKOVER` MUST specify a winning side (`winner_side in {"A", "B"}`) and `is_draw = False`. Upon save/sync, `advance_knockout_winner` populates `next_match.side_a_registration` (if `next_match_slot == "A"`) or `next_match.side_b_registration` (if `next_match_slot == "B"`).
- **Privacy Projections**:
  - Public serializers for `EventRegistration`, `Team`, and `Match` ONLY ever serialize `display_name` (from `member.full_name` or `team.name` or `side_*_label`), `avatar_url`, and `age_group` — NEVER `phone`, `email`, `address`, `date_of_birth`, or `claim_code`.

---

## 3. Client IndexedDB Schema (`apps/web/src/lib/offline/db.ts`)

Dexie `moc_community_local` upgrades cleanly to `version(2)` (keeping all existing v1 stores backward-compatible) with strongly typed records for:
- `festivals` (`id, slug, status, is_casual_bucket`) — includes `offline_downloaded_at` metadata tracked in `sync_meta` (`offline_festivals` map).
- `modules` (`id, festival_id, slug, kind`)
- `categories` (`id, module_id, format`)
- `registrations` (`id, category_id, member_id, status`) — includes denormalized `display_name`, `age_group`, `avatar_url`, `team_members` so offline UI renders without joins.
- `matches` (`id, category_id, status, round_number`) — includes denormalized `side_a_name`, `side_b_name`, `module_template_type`, `module_template_config` so offline Match Scorer opens instantaneously.

## 4. Offline Sync Handlers (`apps/api/events/services/sync_handlers.py`)

- **`MatchSyncHandler` (`entity_type="Match"`)**:
  - Supports updating existing tournament matches (permission: global Admin/Organizer, festival-scoped Organizer/Scorer, or module-scoped Scorer) AND creating new manual/casual matches offline (casual matches permitted for any authenticated Member with `side_a_registration` belonging to self; tournament manual matches permitted for Scorer+).
  - Validates `score_payload`, `status`, `winner_side`, `is_draw` against the module's template.
  - Triggers `advance_knockout_winner(instance)` automatically when a Knockout match transitions to `COMPLETED`/`WALKOVER`.
  - Runs standard field-level LWW merge and raises `SyncConflict` on overlapping concurrent edits.
- **`EventRegistrationSyncHandler` (`entity_type="EventRegistration"`)**:
  - Supports offline walk-in registration creation (Solo member/guest) and status/seed updates (`CHECKED_IN`, `REGISTERED`, `WITHDRAWN`, `DISQUALIFIED`) by Organizers and scoped Scorers.
  - Runs standard field-level LWW merge and raises `SyncConflict` on concurrent status/seed edits.
