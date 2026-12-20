# API & UI Contracts: Spec 022

**Feature**: `022-simple-ux-event-lists`  
**Date**: 2026-12-20  
**Data Model**: [data-model.md](../data-model.md)

All API endpoints are published under `/api/v1/` and exported via `drf-spectacular` so `packages/api-client` stays fully typed (Constitution VI).

---

## 1. Category Module Library API

### `GET /api/v1/library/category-modules/`
- **Auth**: Public (active only); Admins may pass `?all=1` to include inactive modules. Optional `?dimension=FORMAT|GROUP|AGE_TIER`.
- **Response `200`**: Array of `CategoryModule` objects:
  ```json
  [
    {
      "id": "uuid",
      "dimension": "FORMAT",
      "name": "Doubles",
      "name_hi": "युगल",
      "slug": "doubles",
      "entry_type": "DOUBLES",
      "gender": "",
      "age_min": null,
      "age_max": null,
      "is_default_neutral": false,
      "active": true,
      "display_order": 20,
      "uses": 4
    }
  ]
  ```

### `POST /api/v1/library/category-modules/`
- **Auth**: Global Admin (`ADMIN`).
- **Body**: `{ dimension, name, name_hi, entry_type?, gender?, age_min?, age_max?, is_default_neutral?, display_order? }`
- **Response `201`**: Created `CategoryModule`.
- **Errors**: `400` on invalid dimension rules (e.g., `age_min > age_max`, missing `entry_type` for `FORMAT`, missing both `name` and `name_hi`).

### `PATCH /api/v1/library/category-modules/{id}/` & `DELETE /api/v1/library/category-modules/{id}/`
- **Auth**: Global Admin (`ADMIN`).
- **`DELETE` behavior**: Returns `204` if `uses == 0`; returns `409 Conflict` with `{"detail": "in_use"}` (matching existing `views_library.py` error format) if referenced by any event category (UI offers switching `active: false` instead).

### `POST /api/v1/library/starter/` *(existing, extended)*
- **Auth**: Global Admin (`ADMIN`).
- **Behavior**: Idempotently seeds missing `category_modules` from `events/starter/library.json` alongside `activities`, `divisions`, and `event_types`; returns counts including `"category_modules": <n>`.

---

## 2. Event Category Combination API

### `POST /api/v1/modules/{module_id}/combine-categories/`
Creates multiple `EventCategory` records on an event's game from selected combinations of `CategoryModule` IDs, skipping duplicates by `module_signature`.

- **Auth**: Event Organizer / Admin (`manage_festival` permission).
- **Request Body**:
  ```json
  {
    "combinations": [
      {
        "format_id": "uuid-or-null",
        "group_id": "uuid-or-null",
        "age_tier_id": "uuid-or-null",
        "name": "Men Doubles",
        "name_hi": "पुरुष युगल",
        "format": "KNOCKOUT"
      }
    ]
  }
  ```
- **Behavior**:
  - Resolves `entry_type` from `format_id` (falling back to the module's `activity_type.entry_kind` or `SOLO`), `gender_filter` from `group_id`, and `age_min`/`age_max` from `age_tier_id`.
  - Computes canonical `module_signature`; if a category with that signature already exists on `module_id`, skips it instead of duplicating.
  - Snapshots `name`, `name_hi`, `entry_type`, `gender_filter`, `age_min`, `age_max`, and links `source_modules`.
- **Response `200`**:
  ```json
  {
    "created": [ /* EventCategoryDetail[] */ ],
    "skipped": 1
  }
  ```

---

## 3. Unified List Entries & Pair Convenience API

### `POST /api/v1/categories/{category_id}/pairs/`
Convenience endpoint for adding a Doubles/Pairs entry to a `DOUBLES` category list in one step.

- **Auth**: Event Organizer / Admin / Scorer (for that module) / Member Manager.
- **Request Body** (either two members/guests OR quick pair name):
  ```json
  {
    "member_a_id": "uuid-or-null",
    "guest_a_name": "optional string",
    "member_b_id": "uuid-or-null",
    "guest_b_name": "optional string",
    "pair_name": "optional override or quick pair label (e.g. Ramesh & Suresh)"
  }
  ```
- **Validation**:
  - Category must have `entry_type == DOUBLES`.
  - Requires either a non-empty `pair_name` OR at least one side (`member_a_id`/`guest_a_name`) and another (`member_b_id`/`guest_b_name`).
  - If `pair_name` is omitted, auto-builds `"<Name A> & <Name B>"`.
  - Rejects duplicate member already entered in the same `DOUBLES` category (`409 already_entered`).
- **Response `201`**: Created `EventRegistration` (with nested `team` and `members` + optional eligibility `misfits` warnings for staff).

### `DELETE /api/v1/registrations/{registration_id}/`
Removes a participant/pair/team from a category's list.

- **Auth**: Event Organizer / Admin / Member Manager.
- **Behavior**:
  - If the category has a **locked** `Draw` or any `Match` referencing this registration → returns `409 Conflict`:
    ```json
    { "code": "bracket_locked", "match_ids": ["uuid"] }
    ```
  - Otherwise removes the registration and prunes its ID from any unlocked draft `Draw.slots`, returning `204 No Content`.

---

## 4. Direct Win / Lose / Draw Result & Quick Podium API

### `PATCH /api/v1/matches/{match_id}/` & `POST /api/v1/sync/push` (`entity_type: "Match"`) *(extended)*
- **Auth**: Event Organizer / Admin / assigned Scorer.
- **Quick Result Payload** (for all non-`CRICKET_INNINGS` matches):
  ```json
  {
    "status": "COMPLETED",
    "winner_side": "A",
    "is_draw": false,
    "score_payload": { "quick": true, "summary": "21-18, 21-15" },
    "scheduled_at": "2027-01-02T10:30:00+05:30",
    "court_or_table": "Court 2",
    "notes": ""
  }
  ```
- **Rules**:
  - `is_draw: true` on `KNOCKOUT` or `THIRD` match → `400 {"code": "draw_not_allowed"}`.
  - `status: "IN_PROGRESS"` on non-`CRICKET_INNINGS` match → `400 {"code": "live_innings_only"}` (only innings-style games can be marked Live).
  - Setting `status: "COMPLETED"` or `"WALKOVER"` with `winner_side` triggers knockout auto-advance and updates league/group standings automatically.
  - Clearing result back to `status: "SCHEDULED"` with `winner_side: ""` and `is_draw: false` is permitted only when the downstream knockout match has not yet been decided (otherwise returns `409 {"code": "next_match_decided"}`).

### `PUT /api/v1/categories/{category_id}/podium/` & `DELETE /api/v1/categories/{category_id}/podium/`
Direct 1st / 2nd / 3rd winner selection from a category's participant list (FR-006).

- **Auth**: Event Organizer / Admin.
- **Request Body (`PUT`)**:
  ```json
  {
    "places": [
      { "rank": 1, "registration_id": "uuid" },
      { "rank": 2, "registration_id": "uuid" },
      { "rank": 3, "registration_id": "uuid" }
    ],
    "publish": true
  }
  ```
- **Validation**:
  - Every `registration_id` must belong to `category_id`; no duplicate registration across ranks; at most one rank `1`, one rank `2`, and up to two rank `3`.
- **Response `200`**: Saved podium rows (`[{ rank, registration_id, name, avatar_url }]`) + `winners_published: true|false`.

---

## 5. Cricket-Only Live Feed & Simplified Event Sections API

### `GET /api/v1/festivals/{slug}/live/` *(refined)*
- `live` array MUST include **only** matches where `category.module.template_type == "CRICKET_INNINGS"` and `status == "IN_PROGRESS"`.
- `HomeView` (`GET /api/v1/home/`) `current.live.matches_live` counts **only** in-progress `CRICKET_INNINGS` matches (`performances_live = 0`).

### `GET /api/v1/festivals/{slug}/sections/` *(refined, additive)*
Extends existing section flags additively (preserving legacy boolean keys for backward compatibility) with simplified 3-tab visibility flags:
- `games`: always `true` (default tab: **Games & Lists**)
- `winners`: `true` when `festival_winners` or published `EventAward`s exist
- `info`: `true` when `EventInfo.has_content` OR active `EventNotice`s exist
- `has_innings`: `true` when the festival has at least one `CRICKET_INNINGS` module (tells the web client whether to check for a Live Scoreboard at all — zero live-feed requests when `false`).

---

## 6. UI Route & Navigation Contract

### Public Routes
| Route | Behavior |
|---|---|
| `/` | Home: Hero (Current Event or Samaj cover), Latest Winners, Upcoming & Past Events. No `Stats` link in top menu. |
| `/events` | Events index: Current/Upcoming/Past events cleanly grouped. |
| `/events/[slug]` | **Games & Lists** (default tab) + optional **Live Scoreboard** banner (only if a `CRICKET_INNINGS` match is live). Zero `LiveHub` widgets, push cards, follow stars, or TV buttons. |
| `/events/[slug]/activities/[moduleSlug]` | Unified **Game View**: category pills at top; sub-tabs for **Bracket & Matches** (Print + Share), **Participants List** (public names + photos; Join button shown only if `who_can_join == MEMBERS`), **Results / Standings**. |
| `/events/[slug]/bracket/[categoryId]` | Direct shareable/printable bracket link (preserved for WhatsApp sharing); back link returns to the game view. |
| `/events/[slug]/winners` | **Winners** tab: podiums + published awards + WhatsApp Share. |
| `/events/[slug]/info` | **Info** tab: venue, map, timings, contacts, Q&A, static organizer notices. |
| `/events/[slug]/schedule`, `/draws`, `/results`, `/tv` | Server redirect (`307`/`308`) to `/events/[slug]` (or `/events/[slug]/info` for `/schedule` if info exists). TV Mode disabled. |

### Organizer Workspace Routes
| Route | Behavior |
|---|---|
| `/work` | 3 cards (**Events**, **People & Teams**, **Setup & Library**) + conditional Sync Conflicts banner (only if `openConflictsCount > 0`) + role-scoped assigned cricket/judging shortcuts. |
| `/work/events/new` | Fast 1-step **Create Event** form (Title, Event type, Dates, Venue) that creates the draft (`who_can_join: "STAFF"`) and lands directly on `/work/events/[slug]?tab=lists`. |
| `/work/events/[slug]` | Unified 4-tab **Event Manager**: **Details** · **Lists** · **Brackets & Results** · **Winners**. |
| `/work/events/[slug]/setup` | Redirects cleanly to `/work/events/[slug]?tab=details`. |
| `/work/festivals` | Retired: redirects to `/work/events` (or `/work/events/[slug]` when `?event=<slug>` is present). |
| `/work/library` | Tabs: **Games & Programmes**, **Play formats**, **Groups**, **Age tiers**, **Event types**. |
