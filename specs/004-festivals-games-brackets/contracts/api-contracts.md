# API & Sync Contracts: Slice 03 — Festivals, Game Modules, Scoring & Brackets

All endpoints live under `/api/v1/`, are documented via `drf-spectacular`, and generate typed TypeScript definitions in `packages/api-client/src/schema.d.ts`.

## 1. Public & Festival Browsing Endpoints

| Method | Path | Auth / Scope | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/module-presets/` | Public | Returns starter game presets (`carrom`, `badminton`, `table_tennis`, `chess`, `cricket`, `generic`) with default `template_type` & `template_config`. |
| `GET` | `/api/v1/festivals/` | Public (published only) / Admin+Org (with `?include_drafts=true`) | List formal festivals (`is_casual_bucket=False`). |
| `POST` | `/api/v1/festivals/` | Global Admin or Organizer | Create a new festival. |
| `GET` | `/api/v1/festivals/{slug}/` | Public if `is_published` else scoped Admin/Org/Scorer | Festival detail with nested module summaries. |
| `PATCH` | `/api/v1/festivals/{slug}/` | Global Admin or Festival Organizer | Update festival details, status, or `is_published`. |
| `GET` | `/api/v1/festivals/{slug}/offline-bundle/` | Public if `is_published` else scoped Admin/Org/Scorer | Single-payload download of `festival`, `modules`, `categories`, privacy-safe `registrations`, and `matches` for "Make Available Offline". |

## 2. Activity Modules & Event Categories

| Method | Path | Auth / Scope | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/festivals/{slug}/modules/` | Global Admin or Festival Organizer | Create a game module (from preset or custom `template_type` + `template_config`). |
| `GET` | `/api/v1/festivals/{slug}/modules/{module_slug}/` | Public if festival published else scoped | Module detail with categories. |
| `PATCH` | `/api/v1/modules/{module_id}/` | Global Admin or Festival Organizer | Update module name, `template_config`, `rules_summary`, `display_order`. |
| `DELETE` | `/api/v1/modules/{module_id}/` | Global Admin or Festival Organizer | Delete module (blocked if recorded matches exist). |
| `POST` | `/api/v1/modules/{module_id}/categories/` | Global Admin or Festival Organizer | Create an `EventCategory` (`SOLO`/`DOUBLES`/`TEAM`, `MANUAL`/`KNOCKOUT`/`ROUND_ROBIN`). |
| `GET` | `/api/v1/categories/{category_id}/` | Public if festival published else scoped | Category detail including `registrations` (privacy-safe), `matches`, and computed `standings` (for `ROUND_ROBIN`). |
| `PATCH` | `/api/v1/categories/{category_id}/` | Global Admin or Festival Organizer | Update category settings or `registration_open`. |

## 3. Registrations & Teams

| Method | Path | Auth / Scope | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/categories/{category_id}/registrations/` | Public (display fields only) / Scoped Organizer+Scorer | List registrations in category (never returns phone/email/address/DOB/claim_code). |
| `POST` | `/api/v1/categories/{category_id}/registrations/` | Authenticated Member (self Solo or own Team) or Scoped Organizer/Scorer (any Member/Guest/Team) | Create registration (supports `member_id` for Solo, or `team_name` + `teammates: [{member_id?, guest_name?, role_label?}]` for Doubles/Team). |
| `PATCH` | `/api/v1/registrations/{registration_id}/` | Scoped Organizer/Scorer (or self to withdraw) | Update `status` (`CHECKED_IN`, `WITHDRAWN`, `DISQUALIFIED`), `seed_number`, or team roster. |

## 4. Fixture Generation & Match Scoring

| Method | Path | Auth / Scope | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/categories/{category_id}/generate-bracket/` | Global Admin or Festival Organizer | Generate Knockout bracket (`checked_in_only: bool = false`, `confirm_replace: bool = false`). Returns generated matches or `409` if started matches exist / confirmation needed. |
| `POST` | `/api/v1/categories/{category_id}/generate-round-robin/` | Global Admin or Festival Organizer | Generate Round-Robin schedule (`checked_in_only: bool = false`, `confirm_replace: bool = false`). |
| `GET` | `/api/v1/categories/{category_id}/standings/` | Public if published else scoped | Computed Round-Robin standings rows (`registration_id`, `display_name`, `played`, `won`, `drawn`, `lost`, `score_for`, `score_against`, `score_diff`, `points`). |
| `POST` | `/api/v1/categories/{category_id}/matches/` | Scoped Organizer or Scorer | Create a Manual match (picking `side_a_registration_id`, `side_b_registration_id`, `round_label`, `court_or_table`, `scheduled_at`). |
| `GET` | `/api/v1/matches/{match_id}/` | Public if published else scoped | Match detail with module template metadata and privacy-safe side summaries. |
| `PATCH` | `/api/v1/matches/{match_id}/` | Scoped Organizer/Scorer (or Casual creator) | Update `score_payload`, `status`, `winner_side`, `is_draw`, `court_or_table`, `notes`. Triggers Knockout winner auto-advance on `COMPLETED`/`WALKOVER`. |
| `GET` | `/api/v1/work/assignments/` | Authenticated Scorer/Organizer/Admin | Returns assigned festivals, modules, and active/upcoming matches for `/work` dashboard. |

## 5. Casual Matches

| Method | Path | Auth / Scope | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/casual/matches/` | Public | List recent casual matches from the system Casual bucket (filterable by `?template=` or `?game=`, zero PII). |
| `POST` | `/api/v1/casual/matches/` | Authenticated Member | Log a casual match (`game_preset` or `template_type`, `opponent_member_id` [must be directory-opted-in] OR `opponent_name`, `score_payload`, `winner_side`, `is_draw`, `status`, `notes`). |
| `PATCH` | `/api/v1/casual/matches/{match_id}/` | Creator or Admin/Organizer | Edit or cancel a casual match. |

## 6. Offline Sync Extensions (`POST /api/v1/sync/push/`, `GET /api/v1/sync/pull/`)

- `POST /api/v1/sync/push/` accepts `entity_type` in `{"MemberProfile", "Match", "EventRegistration"}`.
- `GET /api/v1/sync/pull/` returns:
  - `server_time`, `open_conflicts_count`, `self_profile`, `directory_members`, `guests` (existing)
  - `festivals`, `modules`, `categories`, `registrations`, `matches` (new — delta-filtered by `updated_at >= since`, strictly privacy-projected).
