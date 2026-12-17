# Data Model: Cultural & Other Event Modules (Slice 04)

**Feature**: `005-cultural-event-modules`  
**App**: `apps/api/events/` (migration `0002_cultural_modules`) & `apps/web/src/lib/offline/db.ts` (`Dexie` v3)

---

## 1. Backend PostgreSQL Models (`apps/api/events/models.py`)

### 1.1 Existing Model Extensions

#### `EventCategory` (extended)
| Field | Type | Constraints / Default | Purpose |
|---|---|---|---|
| `winners_published` | `BooleanField` | `default=False` | Controls public visibility of `final_rank` / `computed_total_score` / public breakdown and locks `JudgeScore` edits when `True`. |
| `winners_published_at` | `DateTimeField` | `null=True, blank=True` | Audit timestamp of last winner publication. |

#### `EventRegistration` (extended)
| Field | Type | Constraints / Default | Purpose |
|---|---|---|---|
| `performance_title` | `CharField(max_length=200)` | `blank=True, default=""` | Optional song/poem/speech title entered by Member or Organizer at registration; pre-fills `PerformanceEntry.title_or_topic` when building lineup. |

---

### 1.2 New Model: `PerformanceEntry`

Represents a registered Solo participant or Group's stage appearance within a `CULTURAL` or `OTHER` `EventCategory`.

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUIDField` | `primary_key=True, default=uuid.uuid4, editable=False` | Client-generatable UUIDv4 |
| `category` | `ForeignKey(EventCategory)` | `on_delete=CASCADE, related_name="performances"` | Parent cultural category |
| `registration` | `ForeignKey(EventRegistration)` | `on_delete=CASCADE, related_name="performance_entries"` | Must belong to same `category` |
| `title_or_topic` | `CharField(max_length=200)` | `blank=True, default=""` | Song title, poem name, speech topic |
| `order_number` | `PositiveIntegerField` | `default=1` | Stage performance sequence (`1, 2, 3...`) |
| `status` | `CharField(max_length=24)` | Choices: `SCHEDULED`, `PERFORMING`, `COMPLETED`, `ABSENT`; default `SCHEDULED` | Stage lifecycle |
| `computed_total_score` | `DecimalField(max_digits=7, decimal_places=2)` | `null=True, blank=True` | Mean of submitted `JudgeScore.total_score` values |
| `final_rank` | `PositiveIntegerField` | `null=True, blank=True` | Organizer-confirmed rank (`1`, `2`, `3`, etc.; shared ranks allowed for ties) |
| `award_label` | `CharField(max_length=120)` | `blank=True, default=""` | e.g., `1st Prize`, `Best Voice`, `Special Mention`, `Crowd Favorite` |
| `remarks` | `TextField` | `blank=True, default=""` | Optional Organizer remarks |
| `version` | `PositiveIntegerField` | `default=1` | Monotonic sync version |
| `field_updated_at` | `JSONField` | `default=dict, blank=True` | Field-level LWW timestamps |
| `created_at` | `DateTimeField` | `auto_now_add=True` | |
| `updated_at` | `DateTimeField` | `auto_now=True` | |

**Constraints & Ordering**:
- `UniqueConstraint(fields=["category", "registration"], name="unique_performance_per_registration_in_category")`
- `ordering = ["order_number", "created_at"]`
- `clean()`: validates `registration.category_id == category_id`.

**State Transitions (`status`)**:
- `SCHEDULED` → `PERFORMING` → `COMPLETED`
- `SCHEDULED` / `PERFORMING` → `ABSENT` (excluded from automatic winner suggestions; reversible by Organizer back to `SCHEDULED` if performer arrives late).

---

### 1.3 New Model: `JudgeScore`

Represents one assigned Judge's rubric evaluation of a single `PerformanceEntry`.

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUIDField` | `primary_key=True, default=uuid.uuid4, editable=False` | Client-generatable UUIDv4 |
| `entry` | `ForeignKey(PerformanceEntry)` | `on_delete=CASCADE, related_name="judge_scores"` | Target performance |
| `judge_member` | `ForeignKey(accounts.MemberProfile)` | `on_delete=CASCADE, related_name="judge_scores"` | Assigned judge profile |
| `criterion_scores` | `JSONField` | `default=dict, blank=True` | Map of `criterion.key -> numeric score` (0.5 step precision) |
| `total_score` | `DecimalField(max_digits=7, decimal_places=2)` | `default=Decimal("0.00")` | Auto-computed weighted sum |
| `comment` | `TextField` | `blank=True, default=""` | Private judge remarks (never public; visible only to self & Organizers/Admins) |
| `is_submitted` | `BooleanField` | `default=False` | `False` = draft (excluded from aggregate); `True` = submitted |
| `version` | `PositiveIntegerField` | `default=1` | Monotonic sync version |
| `field_updated_at` | `JSONField` | `default=dict, blank=True` | Field-level LWW timestamps |
| `created_at` | `DateTimeField` | `auto_now_add=True` | |
| `updated_at` | `DateTimeField` | `auto_now=True` | |

**Constraints & Ordering**:
- `UniqueConstraint(fields=["entry", "judge_member"], name="unique_judge_score_per_entry_and_judge")`
- `ordering = ["entry__order_number", "updated_at"]`

**Validation Rules**:
- `entry.category.module.template_type` MUST be `JUDGE_RUBRIC`.
- `entry.category.winners_published` MUST be `False` on write (otherwise reject with `409 Conflict` / sync `REJECTED`).
- For every criterion in `module.template_config["criteria"]`:
  - If provided (or all required when `is_submitted = True`): value must be numeric, `0 <= val <= max_score`, and `(val * 2)` must be an integer (half-point `0.5` precision).
- Unknown criterion keys are rejected or ignored safely when validating against current rubric.

---

## 2. Offline Client-Side IndexedDB Schema (`apps/web/src/lib/offline/db.ts` — `Dexie` v3)

```ts
export interface LocalPerformanceRecord {
  id: string;
  category_id: string;
  registration_id: string;
  performer_name: string;
  performer_age_group?: string;
  performer_avatar_url?: string | null;
  is_group?: boolean;
  title_or_topic: string;
  order_number: number;
  status: "SCHEDULED" | "PERFORMING" | "COMPLETED" | "ABSENT";
  computed_total_score?: number | null;
  final_rank?: number | null;
  award_label?: string;
  remarks?: string;
  public_judge_breakdown?: Array<{
    judge_label: string; // "Judge 1", "Judge 2"
    criterion_scores: Record<string, number>;
    total_score: number;
  }>;
  version?: number;
  updated_at?: string;
}

export interface LocalJudgeScoreRecord {
  id: string;
  entry_id: string;
  category_id: string;
  judge_member_id: string;
  criterion_scores: Record<string, number>;
  total_score: number;
  comment: string;
  is_submitted: boolean;
  version?: number;
  updated_at?: string;
}
```

**IndexedDB Version 3 Stores**:
- `performances: "id, category_id, order_number, registration_id"`
- `judge_scores: "id, entry_id, category_id, judge_member_id, [entry_id+judge_member_id]"`
- `LocalCategoryRecord` adds `winners_published?: boolean`, `winners_published_at?: string | null`, `performances_count?: number`.
