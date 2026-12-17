# Phase 1 Data Model: Slice 01 (Auth, Member Profiles, Guest Profiles & Privacy)

**Feature**: `002-auth-profiles-privacy`  
**Date**: 2026-12-18

All domain primary keys are **UUIDv4** values (`default=uuid.uuid4`, editable for future offline-created records in Slice 02).

---

## 1. `accounts.User` (`AUTH_USER_MODEL`)

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUID` | PK, `uuid4` | Auth identity ID |
| `email` | `EmailField` | Unique (stored lowercased), `USERNAME_FIELD` | Case-insensitive lookup |
| `is_active` | `BooleanField` | Default `True` | Standard Django flag |
| `is_staff` | `BooleanField` | Default `False` | Synced exclusively from global `ADMIN` `RoleAssignment` |
| `is_superuser` | `BooleanField` | Default `False` | Synced exclusively from global `ADMIN` `RoleAssignment` |
| `date_joined` | `DateTimeField` | `auto_now_add=True` | UTC timestamp |

---

## 2. `accounts.MemberProfile`

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUID` | PK, `uuid4` | Canonical member/guest ID |
| `user` | `OneToOneField(User)` | Nullable, `on_delete=SET_NULL`, `related_name="member_profile"` | `NULL` for Guest profiles |
| `full_name` | `CharField(150)` | Required, non-empty | Display name |
| `phone` | `CharField(20)` | Optional, blank, E.164 regex `^\+[1-9]\d{6,14}$` when present | Never public |
| `email` | `EmailField` | Optional, blank; synced with `User.email` when linked | Never public; never in Directory |
| `avatar` | `ImageField` | Optional, `upload_to="avatars/"`, JPEG/PNG/WebP `≤ 2 MB` | Public when participating |
| `date_of_birth` | `DateField` | Optional, nullable | Admins/Organizers & Self only |
| `age_group` | `CharField(32)` | Optional; choices `UNDER_12`, `UNDER_16`, `UNDER_19`, `OPEN`, `SENIOR_45_PLUS` | Auto-derived from `date_of_birth` if blank |
| `gender` | `CharField(24)` | Optional; choices `MALE`, `FEMALE`, `OTHER`, `PREFER_NOT_TO_SAY` | Admins/Organizers & Self only |
| `address` | `TextField` | Optional, blank | Admins/Organizers & Self only |
| `work_occupation` | `CharField(120)` | Optional, blank | Visible in Directory only if `directory_opt_in=True` |
| `skills_interests` | `JSONField` | Default `list` (array of short strings, max 20 tags) | Visible in Directory only if `directory_opt_in=True` |
| `preferred_language` | `CharField(5)` | Choices `en`, `hi`; default `"en"` | Syncs with UI locale |
| `directory_opt_in` | `BooleanField` | Default `False` | Strict Privacy by Default |
| `is_guest_profile` | `BooleanField` | Default `False` | `True` for Organizer/Scorer walk-ins |
| `claim_code` | `CharField(16)` | Nullable, unique (`MOC-XXXX`) | Cleared on claim/merge |
| `version` | `PositiveIntegerField` | Default `1` | Monotonic sync version (Slice 02 ready) |
| `field_updated_at` | `JSONField` | Default `dict` (`{field_name: iso_timestamp}`) | Per-field LWW timestamps (Slice 02 ready) |
| `created_at` | `DateTimeField` | `auto_now_add=True` | UTC |
| `updated_at` | `DateTimeField` | `auto_now=True` | UTC |

**Invariants:**
- Guest profiles MUST have `user=None`, `is_guest_profile=True`, `directory_opt_in=False`, and non-null `claim_code`.
- Linked accounts MUST have `user!=None`, `is_guest_profile=False`, and `claim_code=None`.

---

## 3. `accounts.RoleAssignment`

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUID` | PK, `uuid4` | Role grant ID |
| `member` | `ForeignKey(MemberProfile)` | Required, `on_delete=CASCADE`, `related_name="role_assignments"` | Target member |
| `role` | `CharField(16)` | Required; choices `ADMIN`, `ORGANIZER`, `SCORER`, `JUDGE`, `MEMBER` | Canonical roles |
| `scope_festival_id` | `UUIDField` | Nullable | `NULL` = global; links to `Festival` in Slice 03 |
| `scope_module_id` | `UUIDField` | Nullable | `NULL` = festival/global; links to `ActivityModule` in Slice 03 |
| `created_at` | `DateTimeField` | `auto_now_add=True` | UTC |

**Constraints:**
- Unique constraint on `(member, role, scope_festival_id, scope_module_id)` (treating nulls as distinct via partial/coalesced uniqueness in Postgres + service-level `get_or_create` guard).
- Revoking the last global `ADMIN` (`role="ADMIN"`, `scope_festival_id=None`, `scope_module_id=None`) MUST fail with a validation error.

---

## 4. `accounts.EmailOTPCode`

| Field | Type | Constraints / Default | Notes |
|---|---|---|---|
| `id` | `UUID` | PK, `uuid4` | OTP record ID |
| `email` | `EmailField` | Indexed, lowercased | Target email |
| `code_hash` | `CharField(64)` | Required | SHA-256 hex digest of 6-digit code + salt/secret |
| `expires_at` | `DateTimeField` | Required (`created_at + 10 minutes`) | Strict 10-min TTL |
| `attempts` | `PositiveSmallIntegerField` | Default `0` (max `5`) | Invalidates code after 5 wrong tries |
| `is_used` | `BooleanField` | Default `False` | Single-use enforcement |
| `created_at` | `DateTimeField` | `auto_now_add=True` | UTC |
