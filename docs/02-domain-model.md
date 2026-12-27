# 02 — Domain Model

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.

All primary keys are client-generatable **UUIDv4** values so records created offline in IndexedDB can be synced to PostgreSQL without ID collisions. Every mutable domain entity includes `version` (monotonic integer) and `field_updated_at` (JSONB map of field name → ISO timestamp) to support offline-first sync and conflict detection.

## Entity Relationship Diagram

```mermaid
erDiagram
    User ||--o| MemberProfile : "owns"
    MemberProfile ||--o{ RoleAssignment : "assigned"
    MemberProfile ||--o{ TeamMember : "joins"
    Team ||--o{ TeamMember : "has"
    Festival ||--o{ ActivityModule : "contains"
    ActivityModule ||--o{ EventCategory : "has"
    EventCategory ||--o{ EventRegistration : "receives"
    EventCategory ||--o{ Match : "game matches"
    EventCategory ||--o{ PerformanceEntry : "cultural entries"
    PerformanceEntry ||--o{ JudgeScore : "scored by"
    MemberProfile ||--o{ EventRegistration : "registers"
    Team ||--o{ EventRegistration : "registers"
    SyncMutationLog ||--o{ SyncConflict : "may raise"
```

## Core Entities

### 1. Accounts & Members

#### `User` (Auth Identity)
- `id` (UUID, PK)
- `email` (unique, case-insensitive)
- `is_active`, `is_staff`, `date_joined`
- Signed in through the main site's shared account (`django-allauth` OpenID Connect, provider `moc`); linked by the account number (`SocialAccount.uid`), never by email (spec 007).

#### `MemberProfile`
Represents any community participant — both signed-up users and Organizer-created Guest/Offline members.
- `id` (UUID, PK)
- `user_id` (UUID, FK → `User`, nullable for Guest profiles)
- `full_name` (string, required)
- `phone` (string, E.164 validated, optional)
- `email` (string, optional for Guest profiles; synced with `User.email` when linked)
- `avatar` (image path, optional)
- `date_of_birth` (date, optional)
- `age_group` (enum/string: `UNDER_12`, `UNDER_16`, `UNDER_19`, `OPEN`, `SENIOR_45_PLUS`, etc.; auto-derived from DOB if present or set manually)
- `gender` (enum: `MALE`, `FEMALE`, `OTHER`, `PREFER_NOT_TO_SAY`)
- `address` (text, optional)
- `work_occupation` (string, optional — e.g., Student, Teacher, Engineer, Business)
- `skills_interests` (JSONB array of tags, e.g., `["Carrom", "Cricket", "Singing"]`)
- `preferred_language` (`en` | `hi`, default `en`)
- `directory_opt_in` (boolean, default `false` — controls whether non-Admin members can see contact/work details in the directory)
- `is_guest_profile` (boolean, default `false`)
- `claim_code` (short unique code, nullable — used to link a Guest profile to a newly signed-up `User`)
- `version`, `field_updated_at`, `created_at`, `updated_at`

#### `RoleAssignment`
- `id` (UUID, PK)
- `member_id` (UUID, FK → `MemberProfile`)
- `role` (`ADMIN`, `ORGANIZER`, `SCORER`, `JUDGE`, `MEMBER`)
- `scope_festival_id` (UUID, nullable — global if null, or scoped to a festival)
- `scope_module_id` (UUID, nullable — scoped to a specific game/cultural module)

---

### 2. Festivals, Modules & Categories

#### `Festival`
Top-level container for a community event season (e.g., *Annual Sports & Cultural Meet 2026*). A special system-created `Festival` with `is_casual_bucket = true` holds standalone casual matches and one-off cultural sessions logged outside formal tournaments.
- `id` (UUID, PK)
- `title` (string)
- `slug` (unique slug for public URLs)
- `description` (text, optional)
- `start_date`, `end_date` (date, nullable for casual bucket)
- `venue` (string, optional)
- `is_published` (boolean — controls public showcase visibility)
- `is_casual_bucket` (boolean, default `false`)
- `status` (`DRAFT`, `OPEN_FOR_REGISTRATION`, `LIVE`, `COMPLETED`, `ARCHIVED`)

#### `ActivityModule`
Represents a specific game or cultural discipline inside a Festival (e.g., *Carrom*, *Cricket*, *Singing*, *Poetry*, or an Admin-added game like *Volleyball*).
- `id` (UUID, PK)
- `festival_id` (UUID, FK → `Festival`)
- `name` (string)
- `slug` (unique per festival)
- `kind` (`GAME` | `CULTURAL` | `OTHER`)
- `template_type`:
  - Games: `SETS_POINTS`, `WIN_DRAW_LOSS`, `CRICKET_INNINGS`, `GENERIC_SCORE`
  - Cultural/Other: `JUDGE_RUBRIC`, `PARTICIPATION`
- `template_config` (JSONB — template parameters, e.g., `best_of: 3`, `points_per_set: 21`, or `rubric_criteria: [{key, label, max_score, weight}]`)
- `rules_summary` (text, optional)
- `display_order` (int)

#### `EventCategory`
Subdivides a module by age, gender, or team format (e.g., *Badminton — Open Men's Singles*, *Carrom — Mixed Doubles*, *Singing — Under-16 Solo*).
- `id` (UUID, PK)
- `module_id` (UUID, FK → `ActivityModule`)
- `name` (string)
- `entry_type` (`SOLO`, `DOUBLES`, `TEAM`, `GROUP`)
- `format` (`MANUAL`, `KNOCKOUT`, `ROUND_ROBIN`)
- `age_group_filter` (string, optional)
- `gender_filter` (string, optional)
- `max_participants` (int, nullable)
- `registration_open` (boolean)

#### `Team` & `TeamMember`
Used for Doubles (Carrom, Badminton, TT), Team sports (Cricket), and Group cultural performances (Group Singing, Skit).
- `Team`: `id`, `category_id`, `name`, `captain_member_id` (nullable)
- `TeamMember`: `id`, `team_id`, `member_id`, `role_label` (e.g., Captain, Wicketkeeper, Vocalist)

#### `EventRegistration`
- `id` (UUID, PK)
- `category_id` (UUID, FK → `EventCategory`)
- `member_id` (UUID, nullable — set for `SOLO`)
- `team_id` (UUID, nullable — set for `DOUBLES`/`TEAM`/`GROUP`)
- `status` (`REGISTERED`, `CHECKED_IN`, `WITHDRAWN`, `DISQUALIFIED`)
- `seed_number` (int, nullable — optional seeding for Knockout brackets)
- `registered_by_id` (UUID, FK → `MemberProfile` — self or Organizer)

---

### 3. Game Matches & Cultural Performances

#### `Match` (For `kind = GAME`)
- `id` (UUID, PK)
- `category_id` (UUID, FK → `EventCategory`)
- `round_label` (string — e.g., `Round 1`, `Quarter-Final`, `Semi-Final`, `Final`, `League Match 3`, `Casual`)
- `bracket_position` (int, nullable — links matches in auto-generated Knockout trees)
- `next_match_id` (UUID, nullable — advances winner in Knockout trees)
- `scheduled_at` (timestamp, nullable)
- `court_or_table` (string, nullable — e.g., `Board 2`, `Court A`)
- `side_a_registration_id` (UUID, FK → `EventRegistration`, nullable until bracket advances)
- `side_b_registration_id` (UUID, FK → `EventRegistration`, nullable)
- `score_payload` (JSONB — validated against `ActivityModule.template_type`)
- `winner_registration_id` (UUID, nullable)
- `is_draw` (boolean, default `false`)
- `status` (`SCHEDULED`, `IN_PROGRESS`, `COMPLETED`, `WALKOVER`, `CANCELLED`)
- `notes` (text, optional)
- `recorded_by_id` (UUID, FK → `MemberProfile`)
- `version`, `field_updated_at`, `updated_at`

#### `PerformanceEntry` (For `kind = CULTURAL | OTHER`)
- `id` (UUID, PK)
- `category_id` (UUID, FK → `EventCategory`)
- `registration_id` (UUID, FK → `EventRegistration`)
- `title_or_topic` (string — e.g., song title, poem name, speech topic)
- `order_number` (int — stage performance sequence)
- `status` (`SCHEDULED`, `PERFORMING`, `COMPLETED`, `ABSENT`)
- `computed_total_score` (decimal, nullable — aggregated from `JudgeScore`s)
- `final_rank` (int, nullable — 1, 2, 3, or null)
- `award_label` (string, optional — e.g., `1st Prize`, `Special Mention`, `Best Voice`)
- `remarks` (text, optional)
- `version`, `field_updated_at`, `updated_at`

#### `JudgeScore`
- `id` (UUID, PK)
- `entry_id` (UUID, FK → `PerformanceEntry`)
- `judge_member_id` (UUID, FK → `MemberProfile`)
- `criterion_scores` (JSONB — e.g., `{"pitch": 8.5, "rhythm": 9.0, "expression": 8.0}`)
- `total_score` (decimal — computed from `criterion_scores` and rubric weights)
- `comment` (text, optional)
- `is_submitted` (boolean)
- `version`, `field_updated_at`, `updated_at`
- Unique constraint: `(entry_id, judge_member_id)`

---

### 4. Offline Sync Audit & Conflict Records

#### `SyncMutationLog`
Append-only idempotency log of applied client mutations.
- `mutation_id` (UUID, PK)
- `actor_member_id` (UUID, FK → `MemberProfile`)
- `entity_type` (string)
- `entity_id` (UUID)
- `applied_at` (timestamp)

#### `SyncConflict`
Created whenever an incoming offline mutation has `base_version < current_server_version` and modifies overlapping fields.
- `id` (UUID, PK)
- `entity_type` (string — e.g., `Match`, `JudgeScore`)
- `entity_id` (UUID)
- `incoming_actor_id` (UUID, FK → `MemberProfile`)
- `server_snapshot` (JSONB — state before merge)
- `incoming_payload` (JSONB — offline payload)
- `merged_snapshot` (JSONB — resulting LWW state)
- `conflicting_fields` (JSONB array of field names)
- `resolution_status` (`OPEN`, `ACCEPTED`, `REVERTED`, `MANUALLY_EDITED`)
- `reviewed_by_id` (UUID, nullable)
- `reviewed_at` (timestamp, nullable)

## Planned entities (plan 10, specs 010–015; draft)

| Entity | Spec | Purpose |
|---|---|---|
| `MemberDetail` | 010 | An Admin-defined member detail (text, number, date, choice) with visibility public / members / staff |
| `MemberProfile.extra`, `added_by`, `deleted_at` | 010 | Values of member details; who added the card; soft delete (restorable 30 days) |
| `Family`, `FamilyMember` | 010 | Optional household: name, head, shared address; relation per member |
| `HistoryEntry` | 010 | Who changed what and when (members, roles, imports, links, draws) |
| `RoleAssignment.Role` + `MEMBER_MANAGER`, `EDITOR` | 010 | New roles (constitution 2.1.0) |
| `ActivityType` | 011 | The activity library: name (en, hi), icon, colour, result style, default rules, entry kind |
| `Division` | 011 | A group: name (en, hi), age range, gender; replaces the fixed `MemberProfile.AgeGroup` list |
| `EventType` | 011 | Kind of event (sports meet, meeting, puja, …), admin-defined |
| `Festival` + type, cover, map link, contact, entry window | 011 | Shown as "Event"; may have no activities |
| `ActivityModule.activity_type`, `EventCategory.division` | 011 | Links to the library; rules are copied into the event |
| `BracketTemplate` | 012 | Bracket shapes as data (knockout, league, groups then knockout; places, 3rd place, round names) |
| `Draw`, `DrawGroup`, `Match.draw` | 012 | A group's draw: placements, how filled (hand, seeding, lots), draft or locked |
| `NewsPost`, `NewsPhoto`, `PunchLine` | 013, 080 | News of an event: what it is about (match, winners, performance, participant, game or day), ready line, headline and text in two languages, which of them the site wrote, state, on top until; its photos after the first one; and the ready lines in two languages |
| `EntryPhoto`, `PhotoStop` | 064 | Public photos of the entries of stage programmes; and where, or by whom, none may be added |
| `Album`, `Photo`, `AlbumVideo` | 014 | Gallery: albums with visibility, resized photos, YouTube links |
| `SiteSettings` | 015 | One record: name, short name, tagline, logo, cover, about, contact |
| `Festival.is_current`, `cover`, `short_name` | 015 | The current event (one at a time) and its mini-site header |
| `Festival.organizer_name`, `organizer_logo` | 032, ADR 0029 | Whose event it is: at the top of its page and of all its papers. The website has its own name and logo in `SiteSettings` |
| `RankingRule`, `PlayerGameStats` | 016 | Points rules per activity; computed player records per game and season |
| `Team` (lasting), `TeamPlayer`, `EntrySquad`, `MatchLineup` | 017 | Teams across events, squads with team roles, squad at entry, playing lineup per match |
| `RoleAssignment.Role` + `TEAM_MANAGER` (team scope) | 017 | Manages one team (constitution 2.1.0) |
| `Match.score_payload` cricket: `batting`, `bowling`, `extras`, `fall_of_wickets` | 018 | Full scorecards; quick totals stay possible |
| `EventNotice`, `EventPlace`, `EventInfo` | 019 | Live notices, courts / stages / grounds, the event's info desk |
| `Follow`, `PushSubscription`, `TvScreenSetting` | 019 | Follow players and teams, opt-in web push alerts, TV mode screens |
| `CricketPlayerStats`, `EventAward` | 018 | Computed cricket figures; tournament awards |
