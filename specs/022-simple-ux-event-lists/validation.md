# Validation Report: Spec 022 — Simple UX, Modular Event Lists, and Cricket-Only Live Scoreboard

**Date**: 2026-12-20  
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

---

## Automated Verification Gate (`T051`, `T052`, `SC-006`)

| Check | Command | Result |
|---|---|---|
| No hardcoded samaj / game / starter names | `just names` + `test_no_names_in_code.py` | **PASS** (zero forbidden names; starter `category_modules` verified in `library.json`) |
| Backend lint, format & migrations | `just ci-api` (`ruff check`, `ruff format --check`, `makemigrations --check --dry-run`) | **PASS** (127 files clean, migration `0020_category_modules_podium` up to date) |
| Backend pytest suite | `uv --directory apps/api run pytest -q` | **PASS** (**182/182** tests passing, including `test_category_modules.py`, `test_event_lists_pairs.py`, `test_quick_results_podium.py`, public list privacy, offline `sync/push`, and cricket scorecards) |
| Typed OpenAPI client | `just api-schema` + `pnpm --filter @moc-community/api-client typecheck` | **PASS** (0 schema errors, clean TS compilation) |
| Bilingual parity (`en` / `hi`) | `pnpm --filter web check:i18n` | **PASS** (**1,840 / 1,840** keys match identically; plain words verified across all new namespaces) |
| Web lint & TypeScript | `pnpm --filter web lint` + `pnpm --filter web typecheck` | **PASS** (0 errors, 0 warnings) |
| Web unit tests | `pnpm --filter web test` | **PASS** (**67/67** passing, including `category-modules.test.ts` and simplified `nav.test.ts`) |
| Next.js production build | `pnpm --filter web build` | **PASS** (`/events/[slug]` 190 kB → 178 kB; retired `/work/festivals`, `/setup`, `/draws`, `/results`, `/schedule`, `/tv` all 191 B redirects) |

---

## Scenario Coverage Summary (`quickstart.md`)

- **Scenario A (Modular Category Builder — US1):** Verified by `test_category_modules.py`, `category-modules.test.ts`, `/work/library` 5-tab UI, and `CategoryCombiner`.
- **Scenario B (Event Lists → Bracket Source of Truth — US2):** Verified by `test_event_lists_pairs.py` (Singles, 2-member Doubles, member+guest Doubles, quick pair name, duplicate guard, draft slot pruning, `409 bracket_locked`, Spec 021 Excel import match), `PairEntrySheet`, and `CategoryListPanel`.
- **Scenario C (Direct Win/Lose/Draw + Quick Podium — US3):** Verified by `test_quick_results_podium.py` (knockout auto-advance, `400 draw_not_allowed`, `400 live_innings_only`, `409 next_match_decided`, offline `sync/push`, Round-Robin Draw, Quick Podium + `member_medals`), `QuickResultSheet`, and `QuickPodiumPanel`.
- **Scenario D (Cricket-Only Live Scoreboard — US3):** Verified by `test_quick_results_podium.py` (`has_innings` section flag, `CRICKET_INNINGS`-only `/live/` feed), `test_live_hub.py`, and `LiveCricketBanner` (zero polling when `hasInnings` is false).
- **Scenario E (Simple Public Navigation, Event Page, Privacy & Solo Workspace — US4/US5):** Verified by `nav.test.ts`, `test_public_participant_list_exposes_names_only_never_private_details`, simplified 3-tab `EventMenu`, unified `ModuleDetailClient`, 3-area `/work`, 4-tab `EventManager`, 1-step `/work/events/new`, and retired `/work/festivals` redirect.

---

## Pending Owner Checks (`T054`)

- [ ] `SC-001`: Add a game and combine 6 modular lists on a phone in under 2 minutes.
- [ ] `SC-002`: Enter 16 Singles (or 8 Doubles pairs) and generate a locked bracket in under 3 minutes inside the unified Event Manager.
- [ ] `SC-003`: Record Win / Lose / Draw for an 8-player knockout bracket in under 2 minutes.
- [ ] `SC-004`: First-time visitor on a phone reaches any game's participant list, bracket, or winners in ≤ 3 taps with zero live-hub clutter.
- [ ] `SC-005`: Confirm Live Scoreboard appears on `/events/<slug>` only while a Cricket match is live and vanishes when completed.
