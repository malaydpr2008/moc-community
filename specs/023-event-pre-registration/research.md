# Research: Event Pre-Registration, Identity Fields, and Review Inbox

**Feature**: `023-event-pre-registration` | **Date**: 2026-12-20

This file consolidates all technical and architectural decisions for Phase 1 pre-event management so there are zero open unknowns before task generation.

## R1. Smart Intake Routing (`AUTO_ADDED` vs. `WAITING`)

- **Decision**: Route public `NEW` submissions through a single pure evaluation function `evaluate_intake()` inside `apps/api/events/services/intake.py`. Auto-add only when **all** of these hold:
  1. `request_type == "NEW"`.
  2. At least one valid activity item is selected, and every target `EventCategory` exists in the event, has `registration_open=True`, and has **no locked draw** (`Draw(state=LOCKED)`) and no started matches (`draw_made(category)` is False).
  3. Zero probable duplicate matches against active `MemberProfile` rows (same normalized phone OR same normalized `full_name` + matching `father_or_spouse_name` or `village_unit` OR exact same `full_name` when neither `father_or_spouse_name` nor `village_unit` distinguishes them).
  4. Zero phone format warnings (`phone_raw` either empty or normalized cleanly to E.164; same for `submitted_by_phone` and any `partner_phone`).
  5. Zero eligibility warnings: for every selected category with `age_min`/`age_max` or `age_group_filter`, a valid `date_of_birth` or `approx_age` is supplied and fits; for every selected category with a gender rule (`MALE`/`FEMALE`), `gender` is supplied and matches.
  6. For every `NAMED` doubles item, the partner name does not duplicate an existing active participant warning (unlinked partner label is clean; if partner matches an existing active member in the same category, route to `WAITING` for safe linking).
- When all checks pass, execute inside `transaction.atomic()`: create guest `MemberProfile` (`is_guest_profile=True`, `claim_code`), create all `EventRegistration` rows (including `needs_partner=True` entries for `LOOKING` doubles or typed `Team` pairs for `NAMED` doubles), save `RegistrationRequest` with `status="AUTO_ADDED"`, `matched_member`, and `created_registration_ids`, and record `HistoryEntry("intake.auto_added")`.
- Otherwise save `RegistrationRequest` with `status="WAITING"` and structured `warnings` — touching zero `MemberProfile` or `EventRegistration` rows.
- **Rationale**: Implements owner decision **Q1: B** while preventing spam, silent duplicates, wrong age tiers, incomplete phone numbers, or locked-bracket breakage from leaking onto official lists. Storing `created_registration_ids` allows clean one-tap **Undo** on any auto-added item.
- **Alternatives considered**:
  - *Always queue everything (`WAITING`)* — safest, rejected per owner Q1: B because a 1–2 person organizing team benefits from clean entries appearing live immediately.
  - *Auto-add even with missing DOB / soft warnings* — rejected because real tournament sheets (`TT_-2.png`, `Chess_01.png`) repeatedly suffered from `60+` ticked on 50+ players and missing DOBs.

## R2. Privacy-Safe Duplicate Pre-Check & Reference-Code Status Lookup

- **Decision**:
  - `POST /api/v1/festivals/{slug}/intake/check-duplicate/` requires non-empty `full_name` (min 3 characters), accepts optional `father_or_spouse_name`, `village_unit`, `phone`, is strictly throttled (`20/minute` per IP), and returns **only** `{"possible_match": bool}`. It never returns matched names, villages, member IDs, or which field matched.
  - `GET /api/v1/festivals/{slug}/intake/status/{reference_code}/` is throttled (`30/minute` per IP), accepts an unguessable short code (`REG-` + 6 unambiguous uppercase chars from `CLAIM_ALPHABET` = $31^6 \approx 887\text{M}$ combinations), and returns only `reference_code`, `request_type`, `status`, `created_at`, `full_name`, `village_unit`, non-private activity labels (`module_label`, `category_label`, `partner_mode`), and `review_note` (if rejected) — never phone, email, address, DOB, `approx_age`, `father_or_spouse_name`, or `district`.
  - No public phone-number or email lookup endpoint exists anywhere.
- **Rationale**: Implements owner decision **Q2: A** strictly — nobody can probe whether a phone number or email is registered on the platform, while genuine submitters still get duplicate warnings before submitting and proof-of-status afterward.
- **Alternatives considered**:
  - *Name + Mobile lookup returning masked phone status* — rejected per owner Q2: A to avoid phone-probing risk.
  - *No duplicate pre-check at all* — rejected because FR-007 requires warning submitters before creating duplicate records.

## R3. Identity Fields & Constitution II Minor Amendment

- **Decision**: Add four optional fields directly onto `accounts.MemberProfile` (migration `0006_identity_fields.py`):
  - `father_or_spouse_name` (`CharField(max_length=150, blank=True, default="")`) — members & staff only
  - `village_unit` (`CharField(max_length=120, blank=True, default="")`) — **public** on published event lists alongside display name & photo
  - `district` (`CharField(max_length=120, blank=True, default="")`) — members & staff only
  - `approx_age` (`PositiveSmallIntegerField(null=True, blank=True)`) — members & staff only (validated `1..120`; used by `eligibility.fits()` only when `date_of_birth` is null)
  - Update `.specify/memory/constitution.md` Principle II (`2.1.0` → `2.2.0`) as part of implementation to record `village_unit` as explicitly permitted public locality context on published event pages, keeping `phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, and `district` strictly non-public.
- **Rationale**: Matches owner decision **Q3: A** and keeps the implementation minimal and fast before the 2–3 January 2027 event (instead of building the full dynamic `MemberDetail` schema engine from Draft Spec 010, which would add significant UI/migration/sync overhead). Existing `MemberProfile` sync, guest merge (`accounts/services/guests.py`), and Excel import (`accounts/services/member_import.py`) extend cleanly in place.
- **Alternatives considered**:
  - *Implement Spec 010's generic `MemberDetail` EAV/JSONB engine first* — rejected for Phase 1 because it requires a full admin schema builder UI, dynamic import column mapping, and visibility filters for every custom key, delaying pre-registration past the upcoming event. Revisit after the tournament if more custom fields are needed.

## R4. Modeling Doubles “Looking for a Partner” Without Breaking Existing Constraints

- **Decision**: Keep `EventRegistration`'s existing `CheckConstraint` (`exactly one of member or team`) intact. Add two fields on `EventRegistration`:
  - `needs_partner` (`BooleanField(default=False)`) — allowed when `category.entry_type == "DOUBLES"` and `member` is set (`team` is NULL).
  - `requested_partner_name` (`CharField(max_length=150, blank=True, default="")`) — optional note shown to staff when a partner name wasn't matched to an existing account.
  - Exclude `needs_partner=True` rows from `draws.active_entries()` and `brackets.py` slot placement so unpaired entries can never accidentally enter a bracket as a solo slot; return `unpaired_count` in category detail/draw summaries so the UI warns organizers before building/locking brackets.
  - Add `POST /api/v1/categories/{category_id}/pairs/combine/` which atomically combines two active `needs_partner=True` registrations (`registration_a_id`, `registration_b_id`) into one `Team` + `EventRegistration(team=team, needs_partner=False)` and removes the two placeholder unpaired registrations (recording a `HistoryEntry`).
- **Rationale**: Zero breaking changes to existing `Team`, `TeamMember`, `Match`, `BracketTreeDesktop`, or `unique_active_solo_registration_per_category` constraints (a member still cannot be listed twice as unpaired in the same category!).
- **Alternatives considered**:
  - *Create a 1-person `Team` with `name = "Name (Needs Partner)"`* — rejected because 1-person teams look like real pairs inside draw builders, pollute bracket slot counts, and rely on brittle string parsing instead of a structured boolean flag.

## R5. Zero-Friction Abuse Protection (No CAPTCHA)

- **Decision**: Protect public intake endpoints using three lightweight, zero-friction layers:
  1. **DRF `ScopedRateThrottle`** backed by `CACHES["default"]` (Redis in dev/prod, `LocMemCache` in tests):
     - `intake_submit`: `15/minute` per IP
     - `intake_duplicate_check`: `20/minute` per IP
     - `intake_status`: `30/minute` per IP
  2. **Hidden honeypot field** (`website`): ordinary users never see or fill it; bots filling it receive a harmless dummy 201 response without writing to the database.
  3. **Client `idempotency_key`** (UUID per form session): retries/double-taps within 24 hours return the already-created receipt (HTTP 200) instead of creating duplicate entries or requests.
- **Rationale**: Satisfies FR-013 and keeps the form effortless for elders and parents on phones (no CAPTCHA challenges, no login wall). Works using existing Redis cache with zero new infrastructure (Constitution VI).
- **Alternatives considered**:
  - *Third-party CAPTCHA* — rejected because it adds external dependency, hurts accessibility for non-technical/elder users, and adds setup friction.

## R6. Safe Offline-First Staff Review & Double-Approval Prevention

- **Decision**:
  - Every staff review endpoint (`approve`, `merge`, `apply-correction`, `reject`, `undo`) locks the `RegistrationRequest` row with `select_for_update()` inside `transaction.atomic()` and validates current status (`WAITING` for approve/merge/apply-correction/reject; `AUTO_ADDED` for undo) plus optional `base_version`, returning HTTP `409 already_reviewed` (including reviewer name and timestamp) if another helper handled it first.
  - Register `RegistrationRequestSyncHandler` (`entity_type = "RegistrationRequest"`) in `apps/api/sync_engine/handlers.py` so staff review actions can also be queued in `sync_outbox` offline and pushed on reconnect via existing `POST /api/v1/sync/push/`.
  - Extend `build_pull_delta()` in `apps/api/sync_engine/services.py` to include `registration_requests` **only** when the caller is `is_global_admin_or_organizer` / scoped event Organizer / `MEMBER_MANAGER` (strictly omitted for regular members and scoped Scorers/Judges).
  - Bump Dexie `CommunityLocalDB` from `version(4)` to **`version(5)`** adding `registration_requests` table and updating cached record interfaces.
- **Rationale**: Full compliance with Constitution I (offline-first writes, conflict audit) and Constitution II (private request details never pulled to unauthorized clients).
- **Alternatives considered**:
  - *Online-only staff review* — rejected because community venues frequently drop signal while organizers triage last-minute additions/corrections on phones.

## R7. Excel/CSV Import Upgrade (Identity Fields, Date Guard, Phone Conflict, Sensitive Column Skip)

- **Decision**: Extend existing `apps/api/accounts/services/member_import.py` instead of creating a parallel importer:
  - Add `father_or_spouse_name`, `village_unit`, `district`, `approx_age`, and `partner` columns (with English and Hindi header aliases) and switch sample column sizing from fixed `"ABCDEFGH"` to `openpyxl.utils.get_column_letter()`.
  - Keep strict `datetime.strptime` validation so impossible dates (`31-09-2000`, `29-02-2021`) stay rejected as `problem` with code `date`.
  - Detect **sensitive ignored columns** (normalized header matching `aadhaar`, `aadhar`, `uid`, `आधार`, `pan`, `passport`) and return them separately under `columns.ignored_sensitive` so preview explicitly notes they are ignored and never stored.
  - Detect **phone conflicts** when `(full_name + village_unit)` or `(full_name + father_or_spouse_name)` matches an existing active participant whose stored phone differs from the sheet's phone — flagging a row warning `phone_conflict` (not auto-overwriting!). Also flag `possible_duplicate` when `full_name` matches another row or existing participant with distinguishing village/father context.
  - Support Doubles entries in `Entries`: `"Game - Group (Looking for partner)"` / `"Game - Group (Partner needed)"` / `"Game - Group (जोड़ीदार चाहिए)"` OR a dedicated `Partner` column when entering a single doubles game, creating `EventRegistration(needs_partner=True)` cleanly instead of rejecting with `team_group`.
- **Rationale**: Reuses Spec 021/010's proven single-transaction preview/save importer so the owner can digitize `D:\Bhattmewara_event` cleanly in one upload.

## R8. Pre-Event Verification Summary & Privacy-Safe Share Text

- **Decision**: Add `GET /api/v1/festivals/{slug}/verification-summary/` (staff-only: event Organizers / Admins / `MEMBER_MANAGER`) returning:
  - Totals: `approved_entries`, `waiting_requests`, `auto_added_requests`, `unpaired_doubles`, `missing_dob_count`, `missing_phone_count`, `missing_village_count`.
  - Grouped views: `by_activity` (each module/category with entry count, unpaired count, public display entries `{display_name, village_unit, needs_partner, team_members}`) and `by_village` (village/unit label or `"Unspecified"` with member count and public display names + activity labels).
  - Never includes phone, email, address, DOB, `approx_age`, `father_or_spouse_name`, or `district` in the public printable view or generated WhatsApp copy text — only `display_name`, `village_unit`, activity names, and direct links to `/events/[slug]` and `/events/[slug]/register`.
- **Rationale**: Directly replaces photographing printed notebook sheets and asking people to reply inside WhatsApp groups, while enforcing SC-005 zero-leak privacy.

## R9. Public Intake Link Placement & Compatibility with Spec 022 Simplified UX

- **Decision**: Keep Spec 022's clean 3-tab event page (`Games & Lists`, `Winners`, `Info`) and 4-item navigation intact:
  - When `festival.public_intake_open` is `true`, show **one clean action button** inside the event header / top of `Games & Lists` (and above the Participants List in `ModuleDetailClient`): **Register / Add Event / Fix Details** linking to `/events/[slug]/register`.
  - Keep `/events/[slug]/register` and `/events/[slug]/register/status` as focused single-job screens outside the main nav bar.
  - Inside Workspace `EventManager` (`/work/events/[slug]`), add **one new tab** `Requests` (with waiting count badge: `Details`, `Lists`, `Requests`, `Brackets & Results`, `Winners`), and put the `public_intake_open` switch inside `EntrySettings` on `Details`, plus a **Verification Summary** button/drawer on `Lists` and `Requests`.
- **Rationale**: Zero nav clutter for casual spectators (preserving Spec 022 `SC-004`), while giving organizers and incoming registrants unmistakable one-tap access.
