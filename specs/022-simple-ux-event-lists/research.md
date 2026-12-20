# Research & Architectural Decisions: Spec 022

**Feature**: Simple UX, Modular Event Lists, and Cricket-Only Live Scoreboard  
**Date**: 2026-12-20  
**Spec**: [spec.md](spec.md)

## 1. Modular Category Building Blocks vs. Existing `Division` Model

- **Decision**: Introduce a single `CategoryModule` model with `dimension` (`FORMAT` | `GROUP` | `AGE_TIER`), managed alongside Activities and Event Types in `events/starter/library.json` and `/api/v1/library/category-modules/` (filterable by `dimension`). Keep the existing `Division` model untouched in the database so existing categories and historical events continue working seamlessly, while replacing `Divisions` in the Setup & Library UI with the three modular lists (`Play format`, `Group`, `Age tier`).
- **Rationale**:
  - Satisfies Q1 (Option A): three small, reusable lists (`Play format`, `Group`, `Age tier`) that combine into crisp bilingual categories (*Men's Doubles*, *Women's Singles*, *Under-16 Boys Singles*, *Open Singles*) without duplicating flat combinations.
  - Snapshots the resolved English/Hindi name, `entry_type`, `gender_filter`, `age_min`, and `age_max` directly onto `EventCategory` at creation time, guaranteeing US1 AS4 (editing or disabling a module later never alters past events).
  - Keeps zero risk for live events created under Spec `011`.
- **Alternatives considered**:
  - *Three separate database tables (`PlayFormat`, `GenderGroup`, `AgeTier`)*: Unnecessary schema/serializer/endpoint triplication when all three share `name`, `name_hi`, `slug`, `active`, `display_order`, and one rule payload.
  - *Reusing `Division` plus only `PlayFormat`*: Rejected in Q1 because `Division` bundles age + gender together, forcing duplicate entries for *U-16 Boys* vs. *U-16 Girls*.

## 2. Category Combination Naming (English & Hindi) & Deduplication

- **Decision**: Compute deterministic combined names in a pure shared helper (`events/services/category_modules.py` on API + `apps/web/src/lib/category-modules.ts` on Web) in order `[Age tier] [Group] [Play format]` (omitting neutral defaults like *All Ages* when other parts exist, e.g., `All Ages` + `Men` + `Doubles` → `"Men Doubles"` / `"पुरुष युगल"`, `Under 16` + `Girls` + `Singles` → `"Under 16 Girls Singles"` / `"16 वर्ष से कम बालिका एकल"`). Store a canonical `module_signature` (sorted combination of `format_slug`, `group_slug`, `age_slug`) on `EventCategory` so re-running the combiner skips already-existing combinations cleanly without duplicates (US1 AS3).
- **Rationale**: Pure function makes preview instant in the UI and 100% identical to what the API persists; signature matching avoids brittle string comparisons if an organizer manually polishes a category label later.
- **Alternatives considered**:
  - *Deduplicating purely by display name*: Fragile if an organizer tweaks spelling or Hindi wording after creation.

## 3. Doubles / Pairs List Entries (Two-Member Pairing & Quick Pair Name)

- **Decision**: Reuse the existing `EventRegistration` + `Team` + `TeamMember` data structure already used for `DOUBLES` entries across draws, matches, winners, and `member_medals()`. Add a dedicated convenience path in `POST /api/v1/categories/{category_id}/registrations/` (or `POST /api/v1/categories/{category_id}/pairs/`) that accepts **either**:
  1. Two `member_id`s (or 1 `member_id` + 1 `guest_name`), automatically constructing the pair `Team` name (`"Member A & Member B"`) if `pair_name` is omitted and linking both `TeamMember` rows; **or**
  2. A quick `pair_name` string (e.g., `"Ramesh & Suresh"`), creating a `Team` with that display name and a single guest `TeamMember` row so draws, brackets, and public lists work identically.
- **Rationale**: Zero new registration tables; all downstream systems (`Draw`, `Match`, `BracketPage`, `winners.py`, `member_medals`, offline IndexedDB cache) already read `registration.display_name` (which delegates to `team.name`) and `team.members`.
- **Alternatives considered**:
  - *Adding `partner_member` FK directly on `EventRegistration`*: Would require duplicating member-medal queries, draw serializers, and offline sync schemas across two different pair representations.

## 4. List as Single Source of Truth & Locked-Bracket Protection

- **Decision**:
  - When a category has an unlocked `Draw`, `DrawView` already reads live active `EventRegistration` rows; add cleanup of removed registration IDs from unlocked `Draw.slots` whenever a registration is removed/withdrawn so the draw stays synced automatically.
  - Add `DELETE /api/v1/registrations/{registration_id}/` (staff with event-manage rights):
    - If no locked draw or match references the registration → delete (or mark `WITHDRAWN` if historical) cleanly and prune from any draft `Draw.slots`.
    - If a **locked** `Draw` or `Match` references the registration → return `409 Conflict` with `{"code": "bracket_locked", "match_ids": [...]}` so the UI presents the two explicit choices required by US2 AS4: **Unlock draw** or **Mark walkover**.
- **Rationale**: Protects bracket integrity while keeping pre-lock list editing completely frictionless.
- **Alternatives considered**:
  - *Soft-deleting registrations silently*: Leaves ghost names in locked brackets or breaks knockout advancement.

## 5. Direct Win / Lose / Draw Quick Result Sheet (Offline-First)

- **Decision**:
  - Keep `PATCH /api/v1/matches/{match_id}/` and `POST /api/v1/sync/push` (`MATCH` entity) as the single offline-first write path (Constitution I).
  - For all non-`CRICKET_INNINGS` matches, allow quick-result payloads `{"quick": true, "summary": "<optional short note>"}` alongside `winner_side` (`"A"` | `"B"` | `""`), `is_draw` (`true` | `false`), `status` (`"COMPLETED"` | `"WALKOVER"` | `"SCHEDULED"`), `scheduled_at`, and `court_or_table`.
  - Enforce domain rules cleanly in both backend validation and UI:
    - `is_draw = true` is rejected on `KNOCKOUT` / `THIRD` matches (someone must advance); allowed on `ROUND_ROBIN`, `GROUP` stage, and `MANUAL` matches.
    - Non-`CRICKET_INNINGS` matches cannot be set to `status = "IN_PROGRESS"` via the quick-result sheet (and `live.py` filters live items strictly to `CRICKET_INNINGS`).
  - Re-trigger existing knockout auto-advance (`advance_knockout_winner`) and league standings recalculation automatically on both direct API calls and `sync/push`.
- **Rationale**: Zero changes to Dexie outbox schema or conflict resolution; works identically offline on a phone and online on a laptop.
- **Alternatives considered**:
  - *Adding a separate `/quick-result/` endpoint bypassing `sync/push`*: Violates Constitution I (offline-first writes must go through IndexedDB + `sync_outbox`).

## 6. Quick Podium Publishing (1st / 2nd / 3rd Without Match Scores)

- **Decision**: Add a lightweight `CategoryPodium` model (`category`, `rank` 1..3, `registration`, `published_at`) plus `PUT /api/v1/categories/{category_id}/podium/` (and `DELETE` to clear). In `events/services/winners.py`, `category_podium()` returns explicit published `CategoryPodium` entries first when present, otherwise falls back to computed knockout/league/stage podiums.
- **Rationale**: Lets a solo organizer directly pick 1st / 2nd / 3rd from the category's participant list in 15 seconds, and those winners automatically appear on the event **Winners** tab, global `/winners`, and `member_medals()`.
- **Alternatives considered**:
  - *Storing podium in a JSON field on `EventCategory`*: Loses FK integrity to `EventRegistration` and complicates `member_medals()` joins.

## 7. Cricket-Only Live Scoreboard & Retiring Live-Hub Clutter

- **Decision**:
  - Restrict `FestivalLiveFeedView` (`events/services/live.py`) and `HomeView` live counts so `live` returns **only** `Match` rows where `category.module.template_type == CRICKET_INNINGS` and `status == IN_PROGRESS`.
  - Replace `<LiveHub>` on the public event page with a tiny, self-contained `<LiveCricketBanner>` component that renders **nothing** (`null`) when zero innings-style matches are live, and polls lightly (every 20s while tab is visible) **only** when the event contains at least one `CRICKET_INNINGS` activity!
  - Remove `Follow` stars, `MyEvent`, `AlertsCard` ("Notify me"), `TvMode` staff links, and duplicate quick-link bars from the public event page. Keep backend models/endpoints (`Follow`, `PushSubscription`, `EventNotice`) intact so existing migrations and tests stay safe and reversible.
  - Redirect legacy public routes `/events/[slug]/schedule`, `/events/[slug]/draws`, and `/events/[slug]/results` to `/events/[slug]` (or `/events/[slug]/info` for schedule if info exists), keep `/events/[slug]/bracket/[categoryId]` working unchanged (with updated back link to the game view), and disable `/events/[slug]/tv` (redirect to `/events/[slug]`).
- **Rationale**: Satisfies Q5 (Option A) and SC-005 cleanly with zero data loss and zero unnecessary background polling on non-cricket events.

## 8. Simplified Navigation & Unified Organizer Workspace (Retiring `/work/festivals`)

- **Decision**:
  - **Public Nav (`apps/web/src/lib/nav.ts`):**
    - Desktop: `Home`, `Events`, `Winners`, `About` (plus Profile / Sign in).
    - Phone bottom bar: `Home`, `Events`, `Winners`, `Me / Sign in` (4 tabs, ≥ 48 px height).
    - Remove `Stats` and duplicate `Current Event` from the top bar; keep current event featured as the hero on Home and pinned at the top of `/events`.
  - **Public Event Tabs (`event-menu.tsx`):** `Games & Lists` (`/events/[slug]`), `Winners` (`/events/[slug]/winners`, when winners/awards exist), `Info` (`/events/[slug]/info`, when info or active notices exist).
  - **Unified Public Game View (`/events/[slug]/activities/[moduleSlug]`):** Category pills at top; per-category sub-tabs: **Bracket & Matches** (with Print + WhatsApp Share), **Participants List** (public display names + photos only; optional Join button only if `festival.who_can_join == MEMBERS`), **Results / Standings** (only when standings or results exist).
  - **Organizer Workspace (`/work`):** 3 top-level cards (`Events`, `People & Teams`, `Setup & Library`) + conditional Sync Conflicts alert banner (shown only when `openConflictsCount > 0`) + role-scoped scorer/judge quick links.
  - **Unified Event Manager (`/work/events/[slug]`):** Single 4-tab screen (`Details`, `Lists`, `Brackets & Results`, `Winners`) replacing both the old dashboard-to-`/work/festivals` bounce and the legacy 1,710-line `/work/festivals` page (which redirects cleanly to `/work/events` or `/work/events/[slug]`).
- **Rationale**: Cuts organizer navigation hops from 5+ screens down to 1 unified screen and eliminates the 1,710-line maintenance bottleneck.
