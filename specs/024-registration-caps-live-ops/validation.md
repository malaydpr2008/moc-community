# Spec 024 Validation Report: Registration Caps, Excel Round-Trip & Parallel Live Operations

**Feature**: `024-registration-caps-live-ops`  
**Verified**: 2026-12-21  
**Status**: Automated verification **GREEN** (Waves 1 & 2); manual live browser walkthrough pending `just migrate` on the running dev stack.

## Automated Checks Passed

| Gate | Command / Scope | Result |
| ---- | --------------- | ------ |
| Fixed names (Constitution III) | `bash scripts/check-fixed-names.sh` (Git Bash) | **PASS** (exit 0 — `No fixed samaj names in the code.`) |
| Backend lint | `apps/api`: `uv run ruff check .` | **PASS** (All checks passed) |
| Backend format | `apps/api`: `uv run ruff format --check .` | **PASS** (`141 files already formatted`) |
| Migrations check | `DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py makemigrations --check --dry-run` | **PASS** (`No changes detected`) |
| Backend tests | `apps/api`: `uv run pytest -q` | **PASS** (**220 / 220 passed**) |
| API client typecheck | `pnpm --filter @moc-community/api-client typecheck` | **PASS** (exit 0; OpenAPI regenerated with 0 errors, 2 pre-existing warnings) |
| Bilingual parity | `pnpm --filter web check:i18n` | **PASS** (**2297** keys match identically between `en.json` and `hi.json`) |
| Web lint | `pnpm --filter web lint` | **PASS** (exit 0) |
| Web typecheck | `pnpm --filter web typecheck` | **PASS** (exit 0) |
| Web unit tests | `pnpm --filter web test` | **PASS** (**82 / 82 passed**, 0 fail, 0 skipped) |
| Web production build | `pnpm --filter web build` | **PASS** (exit 0; `/schedule` 8.85 kB, `/tv` 9.7 kB, `/work/events/[slug]` 40.6 kB) |

## Spec 024 Test Suites Added

1. [`apps/api/events/tests/test_caps_and_lifecycle.py`](../../apps/api/events/tests/test_caps_and_lifecycle.py) (**10 tests**):
   - Sport-vs-cultural classification (`is_cultural_module`) and `intake/options/` cap fields.
   - Q1: A multi-category same sport (Singles + Doubles = 1 distinct sport), single-form `400 entry_limit_exceeded` for 3rd sport and 2nd cultural event.
   - Repeat-submission anti-bypass routing to `WAITING` (both matched existing member and pending `WAITING` request) with zero PII leak in public receipt.
   - Namesake isolation (same `full_name`, distinct father + village, no phone match).
   - Member self-join (`CategoryJoinCheckView` + `CategoryRegistrationListCreateView`, `400`, no override), staff manual/pair/bulk (`409` + `override_cap=True` audit), and `EventRegistrationSyncHandler`.
   - Staff review (`approve_request`, `merge_request`, `apply_correction`) `409` + `override_cap=True` audit + atomic swap-removal.
   - Custom (`3`/`2`) and unlimited (`null`/`null`) caps via `PATCH /api/v1/festivals/{slug}/`.
   - Bulk Excel import (`member_import.py`) `entry_limit_exceeded` preview warnings.
   - `POST /api/v1/festivals/{slug}/registration-state/` open/close transitions, draft publish behavior, waiting/unpaired counts, RBAC (`403`), `HistoryEntry` audit, and `FestivalSyncHandler` offline push (including `is_published: true`).
   - `GET /api/v1/festivals/{slug}/exports/registrations.xlsx`: `mode=public` strict zero-PII columns + `village_unit` + `Looking for a partner`; `mode=staff` full staff columns; RBAC (`403`/`401`); `category_id` filter.
2. [`apps/api/events/tests/test_bracket_excel.py`](../../apps/api/events/tests/test_bracket_excel.py) (**3 tests**):
   - Single-category and multi-sheet bracket export (draft + locked `Match` rows, sanitized unique sheet names ≤ 31 chars, zero PII, RBAC).
   - Draw template (`Bracket` + `Registered Entries` sheets), `KNOCKOUT` import round-trip with Devanagari names, BYE, power-of-2 padding warning, unplaced entries warning, unknown/duplicate/unpaired entry errors, doubles pairs, `lock_draw=true`, and `409 draw_locked` guard.
   - `LEAGUE` single-entry import and `GROUPS_KNOCKOUT` `Group`-column import/export round-trip.
3. [`apps/api/events/tests/test_schedule_and_live.py`](../../apps/api/events/tests/test_schedule_and_live.py) (**4 tests**):
   - `bootstrap_schedule` idempotency, Q2: A extra named court under same activity, multi-day isolation, `FestivalSectionsView` `schedule: true`, `start_event` / `start_track` / `start_break` / `resume_break` / `shift_track` cursor projection accuracy, `Match` completion hook (`mark_linked_blocks_completed()`), and zero-PII public `/schedule`.
   - Unpublished draft schedule `404` for public/members and `C4` draft-schedule isolation in `build_pull_delta()`.
   - Parallel multi-activity `LIVE` toggling, `Festival.status` auto-promotion (`REGISTRATION_CLOSED` → `LIVE`), `FestivalLiveFeedView` `live_modules`, Q3: A edit guards (`409 activity_not_live` for `SCORER`/`JUDGE` on `UPCOMING`/`COMPLETED`, allowed on `LIVE`; Organizer/Admin `409 activity_not_live_confirm_override` + `override_not_live=True` audit), and casual-bucket exemption (`I3`).
   - Offline sync push/pull for `Match` (`C2` `REJECTED_FORBIDDEN` + `override_not_live`), `ActivityModule`, `ScheduleTrack`, `ScheduleBlock`, and `ScheduleBreak` (with RBAC enforcement).

## Wave 1 Bug Caught & Fixed

- **Offline Draft-Open `is_published` drop:** Opening a `DRAFT` festival offline in `event-lifecycle-bar.tsx` sent `is_published: true`, which `FestivalSyncHandler` previously omitted from `FESTIVAL_SYNC_FIELDS` and `enqueueFestivalUpdate` omitted from its TypeScript payload type. Fixed in `apps/api/events/services/sync_handlers.py` and `apps/web/src/lib/offline/sync-client.ts`, and covered by `test_caps_and_lifecycle.py`.

## Diff, Privacy & Accessibility Audit

- **Privacy matrix (Constitution II):**
  - Public registration `.xlsx` (`mode=public`), bracket `.xlsx` exports, public `/events/[slug]/schedule`, public `/events/[slug]/tv`, and `FestivalLiveFeedView` expose zero private contact/identity fields (`phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse_name`, `district`, `claim_code`).
  - Zero PII field references matched in revived `schedule/page.tsx` and `tv/page.tsx`.
  - `build_pull_delta()` restricts schedule tables strictly to `is_published=True` or `can_manage_festival` (`C4`).
- **Baseline N+1 optimizations:** `locked_category_ids_for_festival`, `build_member_match_index`, and `active_categories_by_member` in `intake.py` / `views_intake.py` / `serializers_intake.py` remain intact.
- **Touch targets & typography (Constitution V):** New/revived Wave 1 & Wave 2 interactive controls use `min-h-12` (≥ 48 px; accordion headers `min-h-14`) and `text-base` (16 px) body text. Zero `min-h-9`/`10`/`11` found in `bracket-excel-dialog.tsx`, `schedule-live-tab.tsx`, `schedule/page.tsx`, or `tv/page.tsx`.
- **Minor non-blocking notes:**
  - Pre-existing `apps/web/src/components/domain/CulturalLineupManager.tsx` is unmounted dead code in `apps/web/src` (backend cultural lineup endpoints are guarded by `assert_activity_editable()`).
  - Pre-existing `copyRegisterLink` button inside `entry-settings.tsx` (around line 228) inside the collapsed Advanced disclosure already uses `min-h-12` (≥ 48 px).

## Live Dev Walkthrough Verification (`T047` — Local Dev Stack)

- **Migration applied on local PostgreSQL 17:** `events.0023_caps_live_and_schedule` applied cleanly (`OK`).
- **Live bugs caught & fixed during Chrome walkthrough (`http://localhost:8090`, event `demo-meet-2027`):**
  1. `apps/web/src/app/[locale]/events/[slug]/tv/page.tsx`: Fixed React SSR/client hydration mismatch on live clock (`new Date().toISOString()` initialized in `useState` produced UTC on SSR vs IST on client) by initializing `clockIso` to `""` and setting it inside `useEffect`.
  2. `apps/web/src/app/[locale]/events/[slug]/register/page.tsx`: Adjusted sticky cap counter offset (`top-2` → `top-[4.5rem]`) so the sticky `Sports / Cultural` pill bar stays cleanly visible below the fixed top site navbar when scrolling on `375 px` mobile.
- **Signed-out live browser verification (`375×812` mobile EN + `/hi` & `1280×800` desktop):**
  - `/events/demo-meet-2027`: **Live Schedule** & **Register** links present, zero console/API errors.
  - `/events/demo-meet-2027/register` (EN & `/hi`): Collapsible accordion cards (`Sport` / `Cultural` pills, group counts, selected badges), Q1: A multi-group same sport (`2` groups in Board Game = `Sports: 1 / 2`), Cultural cap (`1 / 1` amber at-cap pill + helper text), zero console/API errors, zero missing Hindi keys.
  - `/events/demo-meet-2027/schedule` & `/events/demo-meet-2027/tv`: Both revived pages render cleanly with zero private contact data and zero 4xx/5xx errors.

## Remaining Owner Manual Checks (`quickstart.md` T047)

1. Run signed-in organizer flows in Workspace (`/work/events/<slug>`): Open/Close Registration modal counts, downloaded Public-Safe/Staff registration `.xlsx` & bracket `.xlsx` round-trip in Excel/LibreOffice, **Schedule & Live** (`Start Event` / `Start Lunch` / `Resume` / `Shift`), **Mark Live** Scorer lock vs Organizer override, and offline reconnect sync.
2. When deploying to the Linux home server, run `just migrate-prod` to apply `events/0023_caps_live_and_schedule.py`.

## Phase 10 Convergence Verification (`T048`–`T089`)

**Status**: Automated verification **GREEN** across backend, schema, i18n, frontend, and production build.

| Gate | Command / Scope | Result |
| ---- | --------------- | ------ |
| Fixed names (Constitution III) | `bash scripts/check-fixed-names.sh` (Git Bash) | **PASS** (exit 0 — `No fixed samaj names in the code.`) |
| Backend lint | `apps/api`: `uv run ruff check .` | **PASS** (exit 0 — `All checks passed!`) |
| Backend format | `apps/api`: `uv run ruff format --check .` | **PASS** (exit 0 — `141 files already formatted`) |
| Migrations check | `DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py makemigrations --check --dry-run` | **PASS** (exit 0 — `No changes detected`) |
| Backend tests | `apps/api`: `uv run pytest -q` | **PASS** (**236 / 236 passed**, exit 0) |
| API client typecheck | `pnpm --filter @moc-community/api-client typecheck` | **PASS** (exit 0) |
| Bilingual parity | `pnpm --filter web check:i18n` | **PASS** (**2337** keys match identically between `en.json` and `hi.json`) |
| Web lint | `pnpm --filter web lint` | **PASS** (exit 0) |
| Web typecheck | `pnpm --filter web typecheck` | **PASS** (exit 0) |
| Web unit tests | `pnpm --filter web test` | **PASS** (**87 / 87 passed**, 0 fail, 0 skipped) |
| Web production build | `pnpm --filter web build` | **PASS** (exit 0; `/schedule` 7.85 kB, `/tv` 8.94 kB, `/work/events/[slug]` 43.8 kB) |

### Regression Tests Added & Legacy Fixtures Updated

- [`apps/api/events/tests/test_schedule_and_live.py`](../../apps/api/events/tests/test_schedule_and_live.py) (**11 total**, +7 new): `T048` (`transaction=True` spy asserting `connection.in_atomic_block is True` inside every `select_for_update()`), `T049` & `T070` (scoped Festival A organizer isolation + `schedule_*_ids` snapshots with future `since`), `T056` (`ScheduleBreakSyncHandler` day-scoped pause/resume + create-as-ACTIVE), `T057` (`day_active_break`/`day_resumed_break` never overwrite `IN_PROGRESS` cursor or unstarted tracks), `T058` & `T082` (cross-festival FK rejections on create/update + `active_offset_minutes = 0` reset on completion), `T071` (`FestivalLiveFeedView` filters `live` by `live_status == "LIVE"`), and `T072` (manual match/perf create guards, `MatchLineup` guard/`error_code`, `PerformanceDetailUpdateDeleteView`/`CategoryPopulateLineupView` Q3:A, `override_not_live` removed from `PublishWinnerRankItemSerializer`).
- [`apps/api/events/tests/test_bracket_excel.py`](../../apps/api/events/tests/test_bracket_excel.py) (**8 total**, +5 new): `T054` (non-power-of-2 `KNOCKOUT` padded with `draws.BYE`, no `BYE` vs `BYE`, `lock_draw=true` succeeds), `T055` (`"Group A"`/`"Pool B"`/`"group c"` prefixes, `invalid_group` rejections, 3-group `crossover` alignment), `T064` (formula-leading strings neutralized across all 3 `.xlsx` exports, zero `data_type == "f"`), `T066` (duplicate detection on draft/template `LEAGUE` & `GROUPS_KNOCKOUT` rows with `"Side B"` header + `LEAGUE` export→import round-trip), and `T081` (module-scoped `SCORER` excluded from festival-wide bracket export, `is_casual_bucket=False` 404 guards, team `Village / Unit` populated in `Registered Entries`, leading/trailing `'` stripped in `_sanitize_sheet_title`).
- [`apps/api/events/tests/test_caps_and_lifecycle.py`](../../apps/api/events/tests/test_caps_and_lifecycle.py) (**14 total**, +4 new): `T050` & `T052` (reactivation cap check + Organizer-only override w/ audit on HTTP & sync, `SCORER`/`MEMBER_MANAGER` blocked from `override_cap=True`), `T051` (multi-row sheet accumulation with namesake isolation + matching `WAITING` request check in `member_import.py`), `T060` & `T063` (`FestivalDetailView.patch` and `FestivalSyncHandler` state/publish/intake alignment + `COMPLETED`/`ARCHIVED` reopen & `DRAFT` close & casual bucket guards), and `T061` (`enter_team`/`change_entry_squad` per-squad-member cap checks, Organizer-only override w/ audit, casual bucket exemption).
- Legacy fixtures updated for `T071` (`live_status=ActivityModule.LiveStatus.LIVE`): [`apps/api/events/tests/test_live_hub.py`](../../apps/api/events/tests/test_live_hub.py) (`_event_with_matches`, 2 tests) and [`apps/api/events/tests/test_quick_results_podium.py`](../../apps/api/events/tests/test_quick_results_podium.py) (`mod_innings`, 1 test).

### Notes & Caveats

- **Diff & privacy scan**: Zero PII field matches (`phone`, `email`, `address`, `date_of_birth`, `approx_age`, `father_or_spouse`, `district`, `claim_code`) added to `schedule/page.tsx` or `tv/page.tsx`; zero debug statements or leaked secrets in diff.
- **T052 nuance**: On manual `POST /categories/{id}/registrations/`, `MEMBER_MANAGER` is not a `SCORER` (`is_staff_scorer=False`), so they are treated as a regular self-joining member and receive `400` (cannot pass `override_cap` or `member_id`); on `pairs/` and `registrations/bulk/`, both `SCORER` and `MEMBER_MANAGER` receive `403 override_cap_forbidden`.
- **T061 / T070 / T048 caveats**: `T061` is verified at the service layer (`views_teams.py` does not expose an HTTP `override_cap` field); `T070` prunes deleted schedule rows via active `schedule_*_ids` snapshots rather than a dedicated tombstone table; `T048` passed against SQLite with `transaction=True` (`connection.in_atomic_block is True`) and should still be smoke-tested on PostgreSQL during `T047`.
- **Pending manual follow-up**: Signed-in browser walkthrough + `just migrate-prod` (`T047`), and checking off `T048`–`T089` in `tasks.md` after final review.
