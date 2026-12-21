# Phase 1 Data Model: Public Source-of-Truth Participant Sheet, Edit Suggestions & Member Feedback

**Feature**: `026-public-participant-sheet-feedback`  
**Date**: 2026-12-21  
**Spec**: [spec.md](./spec.md)

## 1. New Schema Models (`apps/api/events/models.py`, Migration `0026`)

### 1.1 `events.RegistrationEditSuggestion`

Stores a structured, organizer-reviewed change request targeting an existing `EventRegistration` (never mutating the official list until approved).

| Field | Type | Default / Null | Constraints & Notes |
|---|---|---|---|
| `id` | `UUIDField(primary_key=True)` | `uuid.uuid4` | Client/server-safe UUIDv4 |
| `reference_code` | `CharField(max_length=20, unique=True)` | Generated `EDT-XXXXXX` | Human-readable confirmation code shown to submitter |
| `festival` | `ForeignKey(Festival, CASCADE)` | Required | Indexed for festival review inbox |
| `registration` | `ForeignKey(EventRegistration, CASCADE)` | Required | Target source-of-truth registration |
| `target_member` | `ForeignKey(accounts.MemberProfile, SET_NULL)` | `null=True, blank=True` | Specific member on a Doubles/Team row (defaults to `registration.member` on solo rows) |
| `status` | `CharField(max_length=16)` | `"PENDING"` | Choices: `PENDING`, `APPROVED`, `REJECTED` |
| `submitted_by_member` | `ForeignKey(accounts.MemberProfile, SET_NULL)` | `null=True, blank=True` | Auto-linked when submitter is signed in |
| `submitter_name` | `CharField(max_length=150)` | `blank=True, default=""` | Optional guest submitter name (staff-only) |
| `submitter_phone` | `CharField(max_length=20)` | `blank=True, default=""` | Optional normalized guest callback phone (**strictly staff-only**) |
| `before_snapshot` | `JSONField` | `dict` | Immutable snapshot of target's public/relevant values at submission time for side-by-side diff |
| `proposed_changes` | `JSONField` | `dict` | Validated map of requested changes (see allowed keys below) |
| `reason_note` | `TextField(max_length=500)` | `blank=True, default=""` | Plain-language reason from submitter |
| `reviewed_by` | `ForeignKey(accounts.MemberProfile, SET_NULL)` | `null=True, blank=True` | Organizer/Admin who approved or rejected |
| `reviewed_at` | `DateTimeField` | `null=True, blank=True` | Timestamp of decision |
| `review_note` | `CharField(max_length=300)` | `blank=True, default=""` | Optional staff note / rejection reason |
| `created_at` | `DateTimeField(auto_now_add=True)` | — | Ordered `-created_at` |
| `updated_at` | `DateTimeField(auto_now=True)` | — | — |

**Allowed Keys in `proposed_changes` (strictly validated at serializer/service layer; at least one change OR non-empty `reason_note` required):**
- **Public / Entry fields**:
  - `full_name`: `str` (max 150) — fixes player's display name spelling
  - `village_unit`: `str` (max 120) — fixes village/unit locality
  - `category_id`: `UUID` (string) — move entry to another unlocked category within the same festival
  - `partner_name`: `str` (max 150) — updates `requested_partner_name` on unpaired Doubles, or notes requested partner change for paired Doubles/Team
  - `withdraw`: `bool` — requests withdrawing this registration (`status -> WITHDRAWN`)
- **Blind Private fields (submitted without exposing current values; visible strictly to Staff/Admins)**:
  - `phone`: `str` (normalized to Indian mobile `+91XXXXXXXXXX`)
  - `date_of_birth`: `ISO date YYYY-MM-DD` (within 1–125 years)
  - `approx_age`: `int` (`1..120`)
  - `gender`: `MALE | FEMALE | OTHER | PREFER_NOT_TO_SAY`
  - `father_or_spouse_name`: `str` (max 150)
  - `district`: `str` (max 120)

**Indexes**:
- `idx_edit_sugg_fest_status` on `(festival, status, -created_at)`
- `idx_edit_sugg_reg_status` on `(registration, status)`

**State Transitions**:
```text
PENDING ──▶ APPROVED (atomic apply to MemberProfile + EventRegistration; bumps version & field_updated_at; writes HistoryEntry)
PENDING ──▶ REJECTED (records review_note & reviewer; leaves official list untouched; writes HistoryEntry)
```
- Submitting or approving is **refused (`409 category_locked_for_draw`)** if `registration.category` has `Draw(state="LOCKED")` or `registration.category.module.live_status in ("LIVE", "COMPLETED")` (or if moving to a target `category_id` that is locked).

---

### 1.2 `events.EventFeedbackNote`

Stores signed-in community member comments, critiques, questions, and improvement suggestions with official organizer replies and moderation.

| Field | Type | Default / Null | Constraints & Notes |
|---|---|---|---|
| `id` | `UUIDField(primary_key=True)` | `uuid.uuid4` | UUIDv4 |
| `festival` | `ForeignKey(Festival, CASCADE)` | Required | Target festival |
| `module` | `ForeignKey(ActivityModule, CASCADE)` | `null=True, blank=True` | Optional activity scope (`null` = general event note) |
| `author` | `ForeignKey(accounts.MemberProfile, CASCADE)` | Required | Must be a signed-in member (`author.user_id is not None`) |
| `topic` | `CharField(max_length=16)` | `"IMPROVEMENT"` | Choices: `IMPROVEMENT`, `QUESTION`, `CRITIQUE`, `APPRECIATION` |
| `body` | `TextField(max_length=1000)` | Required | Plain text, stripped length `5..1000` chars |
| `status` | `CharField(max_length=16)` | `"VISIBLE"` | Choices: `VISIBLE`, `HIDDEN` |
| `organizer_reply` | `TextField(max_length=1000)` | `blank=True, default=""` | Official reply from Festival Organizer/Admin |
| `replied_by` | `ForeignKey(accounts.MemberProfile, SET_NULL)` | `null=True, blank=True` | Staff member who replied |
| `replied_at` | `DateTimeField` | `null=True, blank=True` | Timestamp of latest organizer reply |
| `moderated_by` | `ForeignKey(accounts.MemberProfile, SET_NULL)` | `null=True, blank=True` | Staff member who hid/restored the note |
| `moderated_at` | `DateTimeField` | `null=True, blank=True` | Moderation timestamp |
| `moderation_reason` | `CharField(max_length=300)` | `blank=True, default=""` | Staff-only moderation reason |
| `edited_at` | `DateTimeField` | `null=True, blank=True` | Set when author edits their note |
| `created_at` | `DateTimeField(auto_now_add=True)` | — | Ordered `-created_at` |
| `updated_at` | `DateTimeField(auto_now=True)` | — | — |

**Indexes**:
- `idx_feedback_fest_status` on `(festival, status, -created_at)`
- `idx_feedback_mod_status` on `(module, status, -created_at)`

**Privacy Rules**:
- Public/member serialization exposes ONLY `author.full_name` and `author.village_unit` (matching Constitution Principle II v2.2.0) — **NEVER** `phone`, `email`, `date_of_birth`, `district`, `father_or_spouse_name`, or `moderation_reason`.
- `HIDDEN` notes are excluded from public and non-staff member responses (returned only when an authorized organizer requests `include_hidden=1`).

---

## 2. Database Migration

- **`events/migrations/0026_registration_edit_suggestions_and_feedback.py`** (Additive schema migration — zero destructive changes, zero data loss, safe for online zero-downtime deploy & rollback check).

## 3. Existing Entities Reused (No Schema Changes Needed)

- `events.EventRegistration`, `events.EventCategory`, `events.ActivityModule`, `events.Draw`, `events.Team`, `events.TeamMember`: Single source of truth for both the Participant Sheet and locked tournament draws.
- `accounts.MemberProfile`: Updated in place (with `version += 1` + `field_updated_at`) when staff approves a member-field edit suggestion.
- `core.HistoryEntry`: Records `event.edit_suggestion.approved`, `event.edit_suggestion.rejected`, `event.feedback.replied`, and `event.feedback.moderated`.
