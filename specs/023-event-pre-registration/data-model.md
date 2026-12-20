# Data Model: Event Pre-Registration, Identity Fields, and Review Inbox

**Feature**: `023-event-pre-registration` | **Date**: 2026-12-20

## 1. Existing Model Extensions

### `accounts.MemberProfile` (Migration `accounts/migrations/0006_identity_fields.py`)

| Field | Type | Null / Blank | Default | Visibility | Purpose |
| ----- | ---- | ------------ | ------- | ---------- | ------- |
| `father_or_spouse_name` | `CharField(150)` | `blank=True` | `""` | Members & Staff only (never public) | Distinguishes same-name participants in samaj lists and duplicate checks |
| `village_unit` | `CharField(120)` | `blank=True` | `""` | **Public** on published event lists (Constitution II v2.2.0) | Locality context so families can identify same-name players across villages/units |
| `district` | `CharField(120)` | `blank=True` | `""` | Members & Staff only (never public) | Optional administrative district for staff sorting and verification |
| `approx_age` | `PositiveSmallIntegerField` | `null=True, blank=True` | `None` | Members & Staff only (never public) | Fallback age (`1..120`) when exact `date_of_birth` is unknown; ignored whenever `date_of_birth` is set |

**Validation & rules**:
- `approx_age` (when non-null): must satisfy `1 <= approx_age <= 120` (serializer + form + DB `CheckConstraint`).
- `date_of_birth` (when non-null): must be a real calendar date and `<= today()` (impossible dates such as `31-09-2000` rejected with bilingual error `invalid_date_of_birth`).
- `eligibility.effective_age(member, day)`: returns `age_on(member.date_of_birth, day)` if `date_of_birth` is set, else `member.approx_age`.
- `merge_guest_into_profile()`: copies `father_or_spouse_name`, `village_unit`, `district`, and `approx_age` from unclaimed guest into target profile when target field is empty (never overwrites non-empty member data).
- `core/history.py`: add `approx_age` to `PRIVATE_FIELDS` (recorded as `"changed"`).
- **Explicitly excluded**: No Aadhaar or government ID column is created anywhere.

---

### `events.Festival` (Migration `events/migrations/0021_pre_registration.py`)

| Field | Type | Null / Blank | Default | Purpose |
| ----- | ---- | ------------ | ------- | ------- |
| `public_intake_open` | `BooleanField` | no | `False` | Independent toggle enabling public no-login `/events/[slug]/register` link (defaults `False` so existing events are unchanged) |

---

### `events.EventRegistration` (Migration `events/migrations/0021_pre_registration.py`)

| Field | Type | Null / Blank | Default | Purpose |
| ----- | ---- | ------------ | ------- | ------- |
| `needs_partner` | `BooleanField` | no | `False` | `True` for an unpaired `DOUBLES` entry (*Looking for a partner*) stored with `member` set and `team=NULL` |
| `requested_partner_name` | `CharField(150)` | `blank=True` | `""` | Optional typed partner name kept for staff reference when not yet paired |

**Constraints & interactions**:
- Existing `CheckConstraint` (`registration_exactly_one_of_member_or_team`) stays unchanged — `needs_partner=True` uses the `member` slot!
- Existing partial `UniqueConstraint` (`unique_active_solo_registration_per_category`) guarantees the same person cannot appear twice as unpaired in the same category.
- Add `CheckConstraint`: `Q(needs_partner=False) | Q(member__isnull=False)` (`needs_partner_requires_member`).
- Add partial index on `(category, needs_partner)` where `needs_partner=True` for fast *Looking for a partner* lookups.
- In `draws.py` / `brackets.py`: `active_entries_for_draw(category)` filters `needs_partner=False` so unpaired entries never occupy bracket slots; `unpaired_count(category)` counts active `needs_partner=True` rows and warns organizers before building/locking brackets.

---

## 2. New Model: `events.RegistrationRequest` (Migration `events/migrations/0021_pre_registration.py`)

Client-generatable UUIDv4 PK with monotonic `version` and `field_updated_at` (Constitution I).

| Field | Type | Null / Blank | Default | Notes |
| ----- | ---- | ------------ | ------- | ----- |
| `id` | `UUIDField(primary_key=True, editable=False)` | no | `uuid.uuid4` | Supports client-generated UUIDs |
| `festival` | `ForeignKey(Festival, CASCADE)` | no | — | `related_name="registration_requests"` |
| `reference_code` | `CharField(12, unique=True)` | no | generated | Format `REG-XXXXXX` using unambiguous `CLAIM_ALPHABET` |
| `request_type` | `CharField(16)` | no | `"NEW"` | Choices: `NEW`, `ADD_EVENTS`, `CORRECTION` |
| `status` | `CharField(16)` | no | `"WAITING"` | Choices: `WAITING`, `AUTO_ADDED`, `APPROVED`, `MERGED`, `REJECTED`, `UNDONE` |
| `full_name` | `CharField(150)` | no | — | Verbatim EN/HI |
| `father_or_spouse_name` | `CharField(150)` | `blank=True` | `""` | Staff/members-only |
| `gender` | `CharField(24)` | `blank=True` | `""` | `MemberProfile.Gender.choices` |
| `date_of_birth` | `DateField` | `null=True, blank=True` | `None` | Strictly validated calendar date `<= today` |
| `approx_age` | `PositiveSmallIntegerField` | `null=True, blank=True` | `None` | `1..120` when DOB unknown |
| `village_unit` | `CharField(120)` | `blank=True` | `""` | Public on event lists once approved/auto-added |
| `district` | `CharField(120)` | `blank=True` | `""` | Staff/members-only |
| `phone` | `CharField(20)` | `blank=True` | `""` | Normalized E.164 when valid; never public |
| `phone_raw` | `CharField(40)` | `blank=True` | `""` | Original typed phone if invalid/incomplete so staff can fix typos |
| `is_on_behalf` | `BooleanField` | no | `False` | `True` when parent/relative submitted for someone else |
| `submitted_by_name` | `CharField(150)` | `blank=True` | `""` | Staff-only |
| `submitted_by_phone` | `CharField(20)` | `blank=True` | `""` | Normalized E.164 when valid; staff-only |
| `submitted_by_phone_raw` | `CharField(40)` | `blank=True` | `""` | Original typed submitter phone if invalid; staff-only |
| `items` | `JSONField` | `blank=True` | `list` | See JSON shape below |
| `correction_note` | `TextField(max_length=1000)` | `blank=True` | `""` | Free-text note for missing name / fix / extra info |
| `warnings` | `JSONField` | `blank=True` | `list` | Structured warning codes (see below) |
| `matched_member` | `ForeignKey(MemberProfile, SET_NULL)` | `null=True, blank=True` | `None` | Linked on `AUTO_ADDED`, `APPROVED`, `MERGED`, or applied `CORRECTION` |
| `created_registration_ids` | `JSONField` | `blank=True` | `list` | UUID strings of registrations created by this request (used for clean `UNDONE`) |
| `idempotency_key` | `CharField(64)` | `blank=True` | `""` | Prevents double-tap/retry duplicates per `(festival, idempotency_key)` |
| `reviewed_by` | `ForeignKey(MemberProfile, SET_NULL)` | `null=True, blank=True` | `None` | Acting staff member |
| `reviewed_at` | `DateTimeField` | `null=True, blank=True` | `None` | Timestamp of review action |
| `review_note` | `CharField(300)` | `blank=True` | `""` | Optional note (safe to display on receipt status check if rejected — staff cautioned not to include private info) |
| `version` | `PositiveIntegerField` | no | `1` | Monotonic optimistic-lock / sync version |
| `field_updated_at` | `JSONField` | `blank=True` | `dict` | Field-level LWW timestamps |
| `created_at` | `DateTimeField(auto_now_add=True)` | no | auto | Ordering default `-created_at` |
| `updated_at` | `DateTimeField(auto_now=True)` | no | auto | Delta sync cursor |

**Indexes & Constraints**:
- Index `(festival, status, -created_at)` for fast Requests inbox tabs.
- Partial `UniqueConstraint` on `(festival, idempotency_key)` where `idempotency_key != ""` (`unique_intake_idempotency_per_festival`) — prevents simultaneous double-tap races; `submit_intake()` catches `IntegrityError` and replays the existing receipt (`200`).
- `CheckConstraint`: `approx_age IS NULL OR (approx_age >= 1 AND approx_age <= 120)`.
- **Text normalization**: Both duplicate matching (`intake.find_member_matches()`) and Excel import (`member_import.py`) reuse the shared Unicode NFC + lowercase + whitespace-collapse helper (`_key()`) so mixed Devanagari and English inputs match consistently without altering stored verbatim text.
- **Phone-conflict import safety**: Import rows flagged `phone_conflict` (matching `full_name` + `village_unit` or `father_or_spouse_name` with a different phone) do **not** auto-overwrite the existing stored phone during `save()`; staff must confirm or update explicitly.
- **Doubles partner creation rules**:
  - When `partner_mode == "NAMED"`, non-empty `partner_name` is required (`400 partner_name_required`). During `AUTO_ADDED`, creates a `Team` + `TeamMember(member=participant)` + `TeamMember(guest_name=partner_name)`; `partner_phone` stays strictly inside `RegistrationRequest.items` (staff-only, never copied to `Team` or public views).
  - `CategoryPairCreateView` checks both active `TeamMember` rows **and** active `needs_partner=True` solo registrations for `member_a_id`/`member_b_id` so the same player can never be listed both as unpaired and inside a pair simultaneously.

### `items` JSON Element Schema
```json
{
  "category_id": "uuid-string",
  "module_label": "Table Tennis",
  "category_label": "Women's Doubles",
  "partner_mode": "NONE | NAMED | LOOKING",
  "partner_name": "Optional partner name",
  "partner_phone": "Optional partner phone (staff-only, never public)",
  "partner_phone_raw": "Optional invalid raw phone (staff-only)",
  "performance_title": "Optional song/poem/topic title",
  "warnings": ["missing_dob", "age_mismatch", "gender_mismatch", "bracket_locked", "partner_phone_invalid"]
}
```

### Top-Level `warnings` JSON Element Schema
```json
[
  {"code": "possible_duplicate", "count": 1},
  {"code": "invalid_phone", "field": "phone"},
  {"code": "missing_dob", "category_id": "uuid-string"},
  {"code": "age_mismatch", "category_id": "uuid-string"},
  {"code": "gender_mismatch", "category_id": "uuid-string"},
  {"code": "bracket_locked", "category_id": "uuid-string"},
  {"code": "partner_phone_invalid", "category_id": "uuid-string"}
]
```

---

## 3. State Transitions (`RegistrationRequest.status`)

```text
[public submit]
  ├── (request_type == NEW && zero warnings && unlocked brackets) ──► AUTO_ADDED
  └── (otherwise: duplicate / warning / ADD_EVENTS / CORRECTION) ───► WAITING

WAITING ──(Approve as new)──────► APPROVED   (creates MemberProfile guest + EventRegistrations)
WAITING ──(Merge into existing)─► MERGED     (explicit field-choice merge + adds missing EventRegistrations)
WAITING ──(Apply correction)────► APPROVED   (updates chosen fields / entries on matched MemberProfile; locked-bracket guard)
WAITING ──(Reject)──────────────► REJECTED   (records review_note)

AUTO_ADDED ──(Undo / Remove)────► UNDONE     (deletes created_registration_ids if none are in a locked bracket; soft-deletes auto-created guest if unused elsewhere)
AUTO_ADDED ──(Merge into existing)─► MERGED  (reassigns created registrations to existing member, resolves field diffs, retires auto-created guest)
```

All transitions run inside `transaction.atomic()` with `select_for_update()` on the `RegistrationRequest` row. Attempting a transition from a finalized state (`APPROVED`, `MERGED`, `REJECTED`, `UNDONE`) returns `409 already_reviewed` (with `{reviewed_by_name, reviewed_at, current_status}`).

---

## 4. Privacy Projection Matrix

| Field | Public (signed-out lists, print, share, receipt status) | Community Directory (signed-in opted-in) | Staff (`ADMIN`, `ORGANIZER`, `MEMBER_MANAGER`) | Self (`/me`) |
| ----- | ------------------------------------------------------ | ---------------------------------------- | ---------------------------------------------- | ------------ |
| `full_name` | Yes | Yes | Yes | Yes |
| `avatar_url` | Yes | Yes | Yes | Yes |
| `age_group` | Yes | Yes | Yes | Yes |
| `village_unit` | **Yes** (Constitution II v2.2.0) | Yes | Yes | Yes |
| `needs_partner` | Yes (badge only) | Yes | Yes | Yes |
| `father_or_spouse_name` | **No** | Yes (if opted in) | Yes | Yes |
| `district` | **No** | Yes (if opted in) | Yes | Yes |
| `phone` / `phone_raw` | **No** | Yes (if opted in, existing rule) | Yes | Yes |
| `submitted_by_name` / `submitted_by_phone` | **No** | **No** | Yes (Requests inbox only) | **No** |
| `partner_phone` | **No** | **No** | Yes (Requests inbox only) | **No** |
| `email` | **No** | **No** | Yes | Yes |
| `address` | **No** | **No** | Yes | Yes |
| `date_of_birth` / `approx_age` | **No** | **No** | Yes | Yes |

*(Note: `SCORER`, `JUDGE`, `EDITOR`, and `TEAM_MANAGER` without `ADMIN`/`ORGANIZER`/`MEMBER_MANAGER` roles do NOT receive private request contact fields.)*

---

## 5. History Audit Actions (`core.HistoryEntry`)

| Action | Trigger | Recorded `changes` |
| ------ | ------- | ------------------ |
| `intake.auto_added` | Clean public submission auto-added | `{reference_code, registrations_count}` (no private values) |
| `intake.approved` | Staff approves waiting request as new | `{reference_code, registrations_count}` |
| `intake.merged` | Staff merges request into existing member | `{reference_code, fields_changed}` (private fields recorded as `"changed"`) |
| `intake.corrected` | Staff applies correction request | `{reference_code, fields_changed}` (private fields recorded as `"changed"`) |
| `intake.rejected` | Staff rejects request | `{reference_code, has_note}` |
| `intake.undone` | Staff undoes an auto-added request | `{reference_code, removed_registrations}` |
| `pair.combined` | Staff pairs two `needs_partner` entries | `{category, member_a, member_b}` |

---

## 6. Dexie Local Schema (`apps/web/src/lib/offline/db.ts` — `version(5)`)

- Add table: `registration_requests: "id, festival_id, status, request_type, reference_code, updated_at"`
- Extend interfaces:
  - `LocalFestivalRecord`: add `public_intake_open?: boolean`
  - `LocalRegistrationRecord`: add `needs_partner?: boolean`, `village_unit?: string`, `requested_partner_name?: string`
  - `LocalMemberRecord`: add `father_or_spouse_name?: string`, `village_unit?: string`, `district?: string`, `approx_age?: number | null`
- New `LocalRegistrationRequestRecord` mirrors `RegistrationRequestStaffSerializer` (only pulled for authorized staff!).
