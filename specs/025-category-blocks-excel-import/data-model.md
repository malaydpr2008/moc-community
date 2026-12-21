# Phase 1 Data Model: Modular Category Building Blocks & Forgiving Registration Excel Round-Trip

**Feature**: `025-category-blocks-excel-import`  
**Date**: 2026-12-21  
**Spec**: [spec.md](./spec.md)

## 1. Schema Changes

### 1.1 `events.CategoryModule` (Modified)

Adds optional bilingual display overrides for `GROUP` building blocks so `Men`/`Women`/`Mix` naturally produce `Boys Under 18 Singles`, `Girls Under 18 Doubles`, and `Mixed Doubles` without creating redundant/clashing group rows.

| Field | Type | Default / Null | Constraints & Validation |
|---|---|---|---|
| `youth_name` | `CharField(max_length=120)` | `blank=True, default=""` | Allowed only when `dimension == "GROUP"`. Used instead of `name` when combined with an `AGE_TIER` having `age_max is not None and age_max <= 18`. |
| `youth_name_hi` | `CharField(max_length=120)` | `blank=True, default=""` | Allowed only when `dimension == "GROUP"`. Hindi counterpart of `youth_name`. |
| `doubles_name` | `CharField(max_length=120)` | `blank=True, default=""` | Allowed only when `dimension == "GROUP"`. Used instead of `name` when combined with a `FORMAT` having `entry_type == "DOUBLES"` (when `youth_name` does not apply). |
| `doubles_name_hi` | `CharField(max_length=120)` | `blank=True, default=""` | Allowed only when `dimension == "GROUP"`. Hindi counterpart of `doubles_name`. |

**Validation (`CategoryModule.clean()`):**
- If `dimension != "GROUP"` and any of `youth_name`, `youth_name_hi`, `doubles_name`, `doubles_name_hi` is non-empty → raise `ValidationError`.
- Existing dimension constraints remain unchanged (`FORMAT` requires `entry_type`, no gender/age; `GROUP` allows `gender` + optional youth/doubles labels, no entry_type/age; `AGE_TIER` allows `age_min`/`age_max`/`is_default_neutral`, no entry_type/gender).

**Naming Resolution Rule (`combine_names(format_mod, group_mod, age_mod)`):**
1. Order: **`[Group] [Age tier] [Play format]`** (excluding `age_mod` when `age_mod.is_default_neutral` is `True` and at least one other module is selected; keeping `age_mod` if selected alone).
2. For `group_mod`:
   - If `age_mod is not None and age_mod.age_max is not None and age_mod.age_max <= 18` and `(group_mod.youth_name or group_mod.youth_name_hi)`: use `youth_name` / `youth_name_hi`.
   - Else if `format_mod is not None and format_mod.entry_type == "DOUBLES"` and `(group_mod.doubles_name or group_mod.doubles_name_hi)`: use `doubles_name` / `doubles_name_hi`.
   - Else: use `name` / `name_hi`.
3. Truncate each bilingual output string to 120 chars.

### 1.2 `events.EventRegistration` (Modified)

Adds an optional staff-only notes field for operational remarks digitized from physical sheets or organizer verification.

| Field | Type | Default / Null | Privacy & Sync Rules |
|---|---|---|---|
| `notes` | `TextField` | `blank=True, default=""` | **Strictly staff-only.** Never serialized in `EventRegistrationPublicSerializer`, public bracket/live/TV APIs, or `export_registrations_xlsx(mode="public")`. Validated max length 500 chars at API/import layer. Tracked in `version` / `field_updated_at` on staff mutations; stripped from non-staff sync pulls. |

### 1.3 Starter Library Data (`apps/api/events/starter/library.json` + Data Migration `0025`)

**Active starter `category_modules`:**

| Dimension | Slug | Name (EN) | Name (HI) | Attributes |
|---|---|---|---|---|
| `FORMAT` | `singles` | Singles | एकल | `entry_type="SOLO"`, `display_order=10` |
| `FORMAT` | `doubles` | Doubles | युगल | `entry_type="DOUBLES"`, `display_order=20` |
| `FORMAT` | `team` | Team | टीम | `entry_type="TEAM"`, `display_order=30` |
| `GROUP` | `mix` | Mix | मिश्रित | `gender=""`, `doubles_name="Mixed"`, `doubles_name_hi="मिश्रित"`, `display_order=10` |
| `GROUP` | `men` | Men | पुरुष | `gender="MALE"`, `youth_name="Boys"`, `youth_name_hi="बालक"`, `display_order=20` |
| `GROUP` | `women` | Women | महिलाएँ | `gender="FEMALE"`, `youth_name="Girls"`, `youth_name_hi="बालिकाएँ"`, `display_order=30` |
| `AGE_TIER` | `open` | Open | सभी के लिए | `age_min=None`, `age_max=None`, `is_default_neutral=True`, `display_order=10` |
| `AGE_TIER` | `under-18` | Under 18 | 18 वर्ष से कम | `age_min=None`, `age_max=17`, `is_default_neutral=False`, `display_order=20` |
| `AGE_TIER` | `45-plus` | 45+ | 45 वर्ष और ऊपर | `age_min=45`, `age_max=None`, `is_default_neutral=False`, `display_order=30` |
| `AGE_TIER` | `60-plus` | 60+ | 60 वर्ष और ऊपर | `age_min=60`, `age_max=None`, `is_default_neutral=False`, `display_order=40` |
| `AGE_TIER` | `75-plus` | 75+ | 75 वर्ष और ऊपर | `age_min=75`, `age_max=None`, `is_default_neutral=False`, `display_order=50` |

**Superseded starter slugs automatically deactivated (`active=False`, never deleted) by Migration `0025` & `sync_starter_category_modules()`:**
- `("FORMAT", "mixed-doubles")`
- `("GROUP", "open")`, `("GROUP", "boys")`, `("GROUP", "girls")`
- `("AGE_TIER", "all-ages")`, `("AGE_TIER", "under-12")`, `("AGE_TIER", "under-16")`, `("AGE_TIER", "under-19")`

*(Existing `EventCategory` records linked to superseded modules remain untouched. If `("AGE_TIER", "senior-45")` exists from an earlier starter load, migrate/deactivate `senior-45` or keep `45-plus` clean: specifically deactivate `("AGE_TIER", "senior-45")` too if `45-plus` is created so there are never two `45+` chips! Let's include `("AGE_TIER", "senior-45")` in the superseded deactivation list!)*

## 2. Database Migrations

1. **`events/migrations/0024_category_module_labels_and_registration_notes.py`** (Schema):
   - Add `youth_name`, `youth_name_hi`, `doubles_name`, `doubles_name_hi` to `CategoryModule`.
   - Add `notes` to `EventRegistration`.
2. **`events/migrations/0025_update_starter_category_modules.py`** (Data):
   - Idempotently creates/activates the 11 starter `category_modules` from `library.json`, populates blank `youth_name`/`youth_name_hi`/`doubles_name`/`doubles_name_hi` on existing `men`/`women`/`mix`, and sets `active=False` on superseded starter slugs (`FORMAT:mixed-doubles`, `GROUP:open`, `GROUP:boys`, `GROUP:girls`, `AGE_TIER:all-ages`, `AGE_TIER:under-12`, `AGE_TIER:under-16`, `AGE_TIER:under-19`, `AGE_TIER:senior-45`).

## 3. Participant Identity & Registration Import Resolution Model (Transient)

Used by `events/services/registration_excel.py` (and shared family-phone matching in `accounts/services/member_import.py`):

### 3.1 Member Matching Order (Family-Safe — Shared Phone Allowed)
1. **Exact `(normalized_phone, normalized_full_name)`**: Match existing `MemberProfile` (same person).
2. **Exact `(normalized_email)`** (only if `normalized_full_name` matches or email uniquely identifies an account-linked member with no conflicting different name): Match existing `MemberProfile`.
3. **Exact `(normalized_full_name, normalized_father_or_spouse_name, normalized_village_unit)`** (when at least one of `father_or_spouse_name` or `village_unit` is non-empty and matches): Match existing `MemberProfile`.
4. **Same `normalized_full_name` with insufficient/differing secondary details**: Do **not** auto-merge; mark as `new` with non-blocking warning `possible_duplicate` (listing matched existing member summary or earlier row number) so organizer can confirm *Keep separate* or *Skip*.
5. **Same `normalized_phone` with DIFFERENT `normalized_full_name`**: Allowed with **zero error** (family members sharing one phone) — creates/matches each person independently!

### 3.2 Row Expansion & Pairing State Machine
```text
Raw Spreadsheet Row
  ├─ Tick columns (Singles ✓, Doubles ✓) ──▶ Expand into 1 LogicalEntry per ticked format
  ├─ Combined name ("Jay + Deepak Dixit") on DOUBLES ──▶ Split into (Player A, Player B) paired entry
  │    • Carry last token of B as surname for A if A is single-word and B has ≥2 words
  │    • Reuse matching profile/row for A and B if present in sheet or directory
  ├─ Trailing "+" on name ("Prabhat+") on DOUBLES ──▶ Strip "+", set needs_partner=True
  ├─ Blank / "TBD" / "Looking for partner" partner on DOUBLES ──▶ Set needs_partner=True
  └─ Named partner on DOUBLES ──▶
       • If another row in same category reciprocates (or shares pair label): auto-link into 1 Team (2 TeamMembers) + 1 EventRegistration
       • Else: create unpaired EventRegistration with needs_partner=True, requested_partner_name=<partner>
```

### 3.3 Registration Upsert State Transitions (Strictly Additive / Update-Only)
- Existing `(Member, Category)` or `(Team containing Member, Category)` found:
  - Update `status` (e.g., `REGISTERED` ↔ `CHECKED_IN` ↔ `WITHDRAWN`), `notes`, `requested_partner_name`, `needs_partner` (and bump `version` + `field_updated_at`).
  - Never create a second active registration for the same `(Member, Category)`.
- Not found:
  - Create `EventRegistration` (and `Team` + `TeamMember`s if paired Doubles or Team) with `status` (default `REGISTERED`), `notes`, `needs_partner`, `requested_partner_name`.
- Registrations in the database **not present** in the uploaded file:
  - **Never modified, deleted, or withdrawn** (safe for partial unit uploads).
