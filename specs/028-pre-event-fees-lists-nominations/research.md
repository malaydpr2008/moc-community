# Research & Design Decisions: Spec 028 — Pre-Event Fees, Printable Lists, Per-Activity Deadlines & Talent Nominations

**Feature**: `028-pre-event-fees-lists-nominations` | **Date**: 2026-12-21

## R1. Per-Game / Per-Entry Payment Granularity & Legacy Spec 027 Compatibility (US1, Q1: A)

- **Decision**:
  - Add `entry_fee_amount = PositiveIntegerField(default=0)` and optional `fee_billing_basis_override` (`"" | "PER_ACTIVITY" | "PER_ENTRY"`) on `ActivityModule`, plus `fee_billing_basis` (default `"PER_ACTIVITY"`) and bilingual `fee_instructions` / `fee_instructions_hi` on `Festival`.
  - Introduce `EntryPaymentStatus` keyed on:
    - `(festival, member, module)` with `registration__isnull=True` under `PER_ACTIVITY` billing (default — playing both Singles and Doubles in the same game = 1 game fee), OR
    - `(festival, member, registration)` with `registration__isnull=False` under `PER_ENTRY` billing.
  - Relax `PaymentReceiptTarget`'s unique constraint from `(receipt, member)` to `(receipt, member, registration)` (plus adding `module` FK) so a single uploaded family/multi-game receipt (e.g., ₹400 for 2 players × 2 games) can explicitly cover multiple games for the same member.
  - Keep Spec 027's `ParticipantPaymentStatus` intact for backward compatibility (read fallback only on legacy festivals with zero `EntryPaymentStatus` rows and zero configured fees), while all Spec 028+ receipts, Participant Sheet rows, and `My Entries & Status` read/write `EntryPaymentStatus` and compute `"FREE"` whenever `effective_fee == 0`.
  - Store a warning guard when switching `fee_billing_basis` after verified `EntryPaymentStatus` records already exist (require explicit confirmation, never silently delete verified records).
- **Rationale**: Directly resolves the real-world policy (*"₹100 is for one game, does not cover all games"*), fixes the Spec 027 flat-member limitation without breaking existing data, and provides the exact foundation Spec 029's Venue Cash Counter Desk will write into.
- **Alternatives considered**:
  - Mutating `ParticipantPaymentStatus` in-place by adding a nullable `module` FK and dropping its existing unique constraint: rejected because migrating live constraints while supporting legacy tests/records is riskier than introducing a clean dedicated `EntryPaymentStatus` table with strict partial unique constraints.
  - Hardcoding ₹100 on all sports modules: rejected as a Constitution III violation (all fees must be organizer-configured data).

## R2. Browser Print-Ready Verification Lists & Staff Clipboard Sheets (US2, Q2: A)

- **Decision**:
  - Build two dedicated print-optimized Next.js views styled with Tailwind `@media print` (`print:hidden`, `break-after-page`, `break-inside-avoid`, clean A4 table borders, self-hosted Noto Sans & Noto Sans Devanagari fonts):
    1. `/[locale]/events/[slug]/participants/print` — **Public Verification List** (query options: `lang=en|hi|both`, `module`, `category`), consuming strictly public-safe `ParticipantSheetResponse` fields (works offline from cached public sheet!). Includes a one-tap **Print / Save as PDF** button and **Copy WhatsApp Verification Notice** helper.
    2. `/[locale]/work/events/[slug]/print-checkin` — **Staff Check-In Clipboard Sheet** (strictly staff-gated; redirects/blocks non-staff if `is_staff_view !== true`), displaying father/spouse name, mobile, per-entry fee due & payment status, and wide blank printable columns (`Cash Receipt No.`, `Present`, `Signature`).
  - Zero server-side PDF engine (no WeasyPrint/Chromium/ReportLab added to the 1.4 GiB home-server container).
- **Rationale**: Matches Q2: A and Constitution VI ("no automated PDF certificate generation in v1"), renders Hindi Devanagari conjuncts/matras with 100% fidelity using browser font shaping, and adds zero memory or Docker image bloat.
- **Alternatives considered**:
  - Server-side WeasyPrint / Headless Chrome PDF generation: rejected due to heavy RAM/image overhead on the home server and Q2: A preference.

## R3. Per-Activity Deadlines, Cap Inclusion Control & Custom Intake Prompts (US3, Q4: A)

- **Decision**:
  - Add on `ActivityModule`:
    - `entries_close_at = DateTimeField(null=True, blank=True)` — evaluated in `events/services/intake.py` using the explicit precedence rule `effective_close_at = module.entries_close_at or festival.entries_close_at` (module deadline overrides festival deadline when set, allowing an evening showcase with a later `entries_close_at` to remain open on 25 Dec after main activities close on 23 Dec). An activity is open for public intake iff `festival.public_intake_open` is `True`, `module.live_status == UPCOMING`, and `effective_close_at` is either `None` or `> now`.
    - `counts_toward_cap = BooleanField(default=True)` — honored in `events/services/caps.py:_split_distinct_modules` so modules with `counts_toward_cap=False` never consume `max_sports_per_person` or `max_cultural_per_person`, while all `counts_toward_cap=True` modules strictly enforce caps.
    - `intake_prompts = JSONField(default=list, blank=True)` — array of up to 10 validated bilingual prompt definitions `{ key, label, label_hi, kind ("text"|"choice"), choices: [{value, label, label_hi}], required: bool, is_public: bool (default False per Q4: A) }`.
    - `rules_declaration_required = BooleanField(default=False)` + `rules_declaration_text` / `rules_declaration_text_hi` (max 300 chars).
  - Add on `EventRegistration`:
    - `custom_intake_responses = JSONField(default=dict, blank=True)`
    - `rules_declaration_accepted_at = DateTimeField(null=True, blank=True)`
  - Validate custom prompt keys, choice values, required fields, max answer length (200 chars), and required rules declaration in `events/services/intake.py` before persisting `RegistrationRequest` items, and propagate them onto `EventRegistration` on auto-add / approve / merge.
  - Project `public_intake_responses` (only prompts with `is_public=True`) on public Participant Sheet rows, and full `custom_intake_responses` strictly inside `staff_fields` and the owner's `my-sheet-status`.
- **Rationale**: Fully template-driven (Constitution III), supports staggered deadlines (`23 Dec` vs `25 Dec`) cleanly with zero special cases, preserves mandatory caps (`cap is must`), and honors Q4: A privacy-by-default for free-text prompt answers.
- **Alternatives considered**:
  - Separate relational `ActivityIntakePrompt` + `RegistrationPromptAnswer` tables: rejected as over-normalized for small JSON schemas (≤ 10 prompts per activity) and inconsistent with existing `ActivityModule.template_config` and `RegistrationRequest.items` JSONB conventions.

## R4. Talent Felicitation Nominations & Private Proof Storage (US4, Q3: A)

- **Decision**:
  - Add festival configuration fields (`nominations_open`, `nominations_close_at`, `nomination_instructions`, `nomination_instructions_hi`, `nomination_categories` JSONB list `[{slug, name, name_hi}]`) on `Festival`.
  - Add `TalentNomination` model (`NOM-XXXXXX` unique reference code) storing nominee EN/HI name, father/spouse name, village/unit EN/HI, private nominee phone, recognition category, achievement title & summary, optional sanitized private proof photo under `private/nominations/<festival_id>/<uuid>.jpg`, self vs. third-party nominator name/phone, `status` (`PENDING | SHORTLISTED | APPROVED | REJECTED`), `is_published_to_honors` (default `False` per Q3: A), `ceremony_order`, optional `linked_member` & `linked_award` (`EventAward`), and review/audit metadata.
  - Reuse a shared in-memory Pillow sanitizer (`sanitize_private_image`, extracted from `payment_receipts.py`) so proof photos have all EXIF/GPS/XMP metadata stripped in memory before touching disk and inherit the existing hard `/media/private/*` `404` blocks in `Caddyfile.prod` and Django `config/urls.py`!
  - Stream proof photos strictly via `GET /api/v1/talent-nominations/<uuid>/proof/` (`IsAuthenticatedMember`, gated by `_can_review_intake` OR `actor == submitted_by_member`, `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`).
  - Explicit publish step (`POST /api/v1/talent-nominations/<uuid>/publish/` & `/unpublish/`): when an organizer explicitly publishes an `APPROVED` nomination, upsert/toggle a linked `EventAward(published=True)` containing strictly public-safe fields (`title` = category/achievement title, `name` = nominee display name, `note` = village/unit & brief public citation) — **never** phone numbers or proof images.
  - Add `"nominee_phone"`, `"nominator_phone"`, `"nominator_name"` to `core/history.py:PRIVATE_FIELDS`.
  - Add a 5th sub-tab **Talent Nominations** to `IntakeRequestsTab` and aggregate its pending count into `EventManager`'s Requests badge, plus a print-ready **Ceremony Calling Sheet** (`/work/events/[slug]/print-honors`).
- **Rationale**: Reuses the battle-tested Spec 027 private-media isolation and Requests inbox patterns, guarantees Q3: A privacy defaults, and requires zero new Docker volumes or production secrets.
- **Alternatives considered**:
  - Reusing `RegistrationRequest` for talent nominations: rejected because nominations have completely different fields (nominee vs. nominator, achievement summary, private proof photo, ceremony ordering, Honors publishing) and don't produce `EventRegistration` rows.

## R5. Official Numbered Circulars & Activity-Linked Coordinators (US5)

- **Decision**:
  - Extend `EventNotice` additively with `circular_number` (`CharField(max_length=40, blank=True, default="")`), `title` (`CharField(max_length=160, blank=True, default="")`), `title_hi` (`CharField(max_length=160, blank=True, default="")`), and widen `text` & `text_hi` from `CharField(max_length=500)` to `TextField(max_length=3000, blank=True, default="")`. Keep `EventNoticeSerializer` and `EventNoticeWriteSerializer` 100% backward-compatible (short live notices continue working with empty title/circular_number).
  - Extend `EventInfo.contacts[]` items additively with optional `village_unit`, `village_unit_hi`, and `module_ids: list[str]` (UUIDs of linked `ActivityModule`s; empty = festival-wide). Strictly enforce existing `show_phone` opt-in stripping in `EventInfoSerializer` and new activity coordinator projections so phone numbers NEVER appear publicly unless `show_phone=True`.
  - Expose filtered activity coordinators on festival/module detail and intake options so activity pages and registration cards show the exact right coordinator(s) with one-tap `tel:` and `https://wa.me/<digits>` buttons strictly when `show_phone` is `True`.
- **Rationale**: Zero breaking schema changes, reuses existing `EventNotice` and `EventInfo` RBAC (`can_post_notice` / `can_edit_event_info`), and satisfies Constitution II & III cleanly.
- **Alternatives considered**:
  - Creating a separate `OfficialCircular` table: rejected because unifying circulars and live notices in `EventNotice` keeps one notice board, one editor permissions check, and one chronological feed.
