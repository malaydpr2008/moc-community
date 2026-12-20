# Implementation Plan: Bracket templates and placing players

**Branch**: `012-bracket-templates` (parts: `-b`, `-c`, `-d`) | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

## Summary

A group gets a **draw**: choose a template (shape), place entries into slots by hand, by seeding or by drawing lots,
keep it as a private draft, then **lock** it to create the matches. Built in four parts, each live when ready:

| Part | Stories | What goes live |
|---|---|---|
| A | US1, US2 (+ 3rd-place match) | Templates, the draw editor, lots, draft, lock / unlock, swaps after the lock, quick button |
| B | US5 | Bilingual round names on the public bracket, 3rd place, share link with preview image, print view |
| C | US3 | Groups, then knockout: group tables, confirm, crossover into the knockout |
| D | US4 | Admins copy and edit templates (places, 3rd place, groups, how many go through, round names en/hi) |

A and B before the event on 2–3 January 2027; C and D may follow.

## Technical Context

- Django + DRF (`apps/api`), Next.js + next-intl (`apps/web`). No new dependencies (Part B uses Next.js
  `ImageResponse`, part of Next).
- Today: `events/services/brackets.py` makes a knockout (standard seed order, BYEs, auto-advance through
  `next_match` / `next_match_slot`) or a league (circle method). `winners.py` reads places from the final and semis.
  Public trees: `BracketTreeDesktop`, `BracketTabsMobile`.
- Permission: `can_manage_festival` (global Admin/Organizer, the event's Organizers) for draws; Admin for templates.
- History: `core/history.record()` for lock, unlock and swaps after the lock (FR-006).
- Testing: pytest (every starter template for 2–64 entries: SC-002), web unit tests for slot helpers, tsc, eslint,
  i18n parity, build, a local run in headless Chrome on a phone size.

## Data

- **BracketTemplate** (new): `name`, `name_hi`, `kind` (`KNOCKOUT`, `LEAGUE`, `GROUPS_KNOCKOUT`), `structure` JSON,
  `is_starter`, `active`, `display_order`, `created_by`.
  - `structure`: `places` (null = fits any number: the next power of two, 2–64), `min_entries`, `max_entries`,
    `third_place` (bool), `groups` (count), `advance` (per group), `crossover` (e.g. `[["A1","B2"],["B1","A2"]]`),
    `round_names` (from the final backwards: `[{en: "Final", hi: "फ़ाइनल"}, {en: "Semi-final", hi: "सेमीफ़ाइनल"}, …]`).
  - Starter templates by data migration: Knockout; Knockout with 3rd place; League; 2 groups then semi-finals and
    final; 4 groups then quarter-finals. Starters are copyable, not editable by Organizers (FR-002).
- **Draw** (new, one per group): `category` (one-to-one), `template` (FK, set null), `structure` (copy, FR-002),
  `places`, `slots` JSON (list; each `registration id | "BYE" | null`), `groups` JSON (Part C:
  `{"A": [ids], "B": [ids]}`), `fills` JSON (log: `{how: hand | seeding | lots, by, at, order}`), `state`
  (`DRAFT`, `LOCKED`), `locked_by`, `locked_at`, `version`.
- **Match** (exists) gains: `draw` (FK, null), `stage` (`""`, `GROUP`, `KNOCKOUT`, `THIRD`), `group_label` (`"A"`),
  `round_label_hi`.
- **EventCategory.Format** gains `GROUPS_KNOCKOUT` (Part C).

## Design

### Templates that fit (US1)

`GET /api/v1/categories/{id}/draw/templates/` lists active templates with, for this group's entry count: `fits`,
`reason` (e.g. "needs at least 8 entries"), `places`, `byes`, `matches` (knockout `places - 1` (+1 with 3rd place);
league `n(n-1)/2`; groups: group leagues + knockout). Judges' marks and taking-part activities get none
(US1 scenario 2).

### The draw (US2)

- `GET /categories/{id}/draw/`: the draw (or null), the entries (active registrations with seed and photo), and
  which entries are placed. Only for managers; a draft is never public.
- `POST /categories/{id}/draw/` `{template_id}`: start or restart a draft (refused while locked).
- `PATCH /categories/{id}/draw/` `{slots, version}`: save placements (place, swap, clear, BYE are web-side edits of
  the list); a stale version gets 409 and the current draw. Each entry may appear once; unknown entries are refused.
- `POST /categories/{id}/draw/fill/` `{how: "seeding" | "lots"}`: fills only the empty slots, keeping hand placements.
  BYEs go to the slots facing the top seed positions (standard seed order), so two BYEs never meet. Seeding puts
  seeded entries in seed order, then the rest; lots shuffles with `secrets.SystemRandom` and saves the order, who
  and when in `fills` (US2 scenario 4).
- `POST /categories/{id}/draw/lock/`: checks (every entry placed or left out on purpose, no slot with a withdrawn
  entry, no first-round match of two BYEs), replaces unstarted matches, creates the tree from the slot order
  (slot 1 v 2, 3 v 4 …), links winners onward, adds the 3rd-place match (`stage=THIRD`, fed by the semi-final losers),
  names rounds from `round_names` (en + hi), and advances BYEs. League: the circle method over the placed entries.
  The group's `format` follows the template.
- `POST /categories/{id}/draw/unlock/`: only while no match has started; deletes the draw's matches; back to draft.
- `POST /categories/{id}/draw/swap/` `{a, b}` (locked): swaps two first-round entries whose matches have not
  started; updates the matches; written to the history (FR-006).
- `POST /categories/{id}/draw/quick/`: "Fill all by seeding and lock" with the plain knockout (or league) template
  (FR-008). The old generate endpoints stay for older clients.
- 3rd place: when a semi-final is completed, its loser goes to the `THIRD` match (side by the semi's position).
  `winners.py`: 3rd place comes from that match when it exists, else both semi losers (as today); the final is the
  last-round match that is not `THIRD`.

### Web (Part A)

- Workspace → Events → group: **Make the draw** (opens `/work/draw/[categoryId]`) and **Fill all by seeding and
  lock** (replaces "Generate"). Pair and team groups work the same (slots hold teams).
- `/work/draw/[categoryId]`, phone first:
  1. Template cards (fits / greyed with the reason, matches count, small shape picture).
  2. The draw: first-round matches as cards with two slots each (48 px). Tap a slot → sheet with the unplaced
     entries (search, photos) and BYE. Swap: tap **Swap**, then two slots. Clear one slot or all.
  3. **Fill the rest**: by seeding, or **Draw lots** (names appear one by one, about 0.3 s each, so people present
     can watch); the saved order is shown under the draw.
  4. **Lock the draw** (confirm). Locked: the bracket, **Unlock** while nothing has started, else swaps between
     unplayed first-round matches.
- Autosave of the draft after each change (debounced), with "Saved" shown; Undo for the last change.

### Public bracket and sharing (Part B)

- Round names in the reader's language (`round_label_hi`), the 3rd-place match under the final.
- `/events/[slug]/bracket/[categoryId]`: one group's bracket, with `opengraph-image.tsx` (event, game, group, the
  bracket's top rounds) for WhatsApp previews, and a **Print** view (`?print=1`): 16 places on A4 landscape, 32 on A3,
  black on white.
- Found while building: the preview-image renderer (Next.js `ImageResponse`) cannot shape Devanagari (matras and
  conjuncts break), so the picture uses English text only and leaves Hindi-only lines out; the link's title and
  description stay in the reader's language. Inter is kept as static TTFs in `public/og-fonts/` for the renderer.

### Groups, then knockout (Part C)

- The draw editor shows groups (A, B, …) instead of slots; fill by hand, seeding (snake order) or lots.
- Lock creates each group's league (`stage=GROUP`, `group_label`) and the knockout skeleton with side labels
  ("A1", "B2"). Group tables use `compute_category_standings` limited to that group's matches (the activity's tie
  rules) and are shown live.
- When all group matches are done, **Move to the knockout** (confirm, FR-005) fills the skeleton by `crossover`.

### Own templates (Part D)

- `/work/brackets` (Admin): list, **Copy**, edit name (en/hi), places (or fits any), 3rd place, groups, how many go
  through, round names (en/hi); hide a template. Starters cannot be edited, only copied.
- API: `GET/POST /api/v1/bracket-templates/`, `PATCH/DELETE /api/v1/bracket-templates/{id}/` (Admin; a template in
  use is hidden, not deleted).

## Ease rules (plan § 5)

Plain words ("Make the draw", "Draw lots", "Lock the draw"), English and Hindi, 48 px targets, no tables on phones
(cards per match), ask before lock / unlock / restart, Undo for placement changes.

## Risks

- Changing the bracket after play starts: limited to unplayed first-round swaps; everything else needs unlock (only
  before any match starts).
- Offline: the draw editor needs the network (it is done once, before play); matches still sync for scoring.

## Part C notes (as built)

- Group places = groups × ceil(entries / groups); filling goes in snake order (A B, B A, ...) so seeds spread
  evenly. Empty places are allowed; each group needs at least max(2, advance) players to lock.
- Lock makes each group's league (stage GROUP, `group_label`, "Group A · Round r" / "समूह A · राउंड r") and an
  empty knockout whose first-round sides carry the crossover codes ("A1", "B2") until **Move to the knockout**.
- Moving fills the first round from the group tables (current tie order: points, score difference, wins, name);
  the row placed above another on equal points carries `tie_break` so the table shows why.
- Group matches may end level; knockout matches need a winner (`needs_winner`).

## Part D notes (as built)

- API: `GET/POST /api/v1/bracket-templates/` (list all, copy with `copy_from`), `PATCH/DELETE /{id}/` — global Admin
  only. Starters answer 409 `starter` to change or delete. Delete of a copy a draw came from hides it instead.
- Editable: names (en/hi), hidden or not, places (knockout: any, 4–64), fewest/most entries (tightened to what the
  shape can hold), 3rd place, groups (2/4/8) and how many go through (1/2/4) — the crossover is made again so two
  players from one group never meet in the first round — and up to six round names counted back from the final.
- A draw keeps its own copy of the shape, so changing a template never changes a draw already made.
- Web: `/work/brackets` (card on the Workspace page for Admins).

## Part E notes (owner's changes)

- Codes like "A1" stay stored on the match (the API does not know the reader's language); the web shows them as
  words through `sideName(name, locale)` in `lib/draw.ts`: bracket tree and tabs, bracket page, schedule, live cards,
  live hub, TV mode, event page, Workspace and the share picture (English). Alerts need no change: a match with
  only codes has no players to alert.
