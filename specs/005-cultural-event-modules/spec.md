# Feature Specification: Cultural & Other Event Modules (Slice 04)

**Feature Branch**: `005-cultural-event-modules`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "slice 04" — Cultural & Other Event Modules (Singing, Poetry, Speech, and custom cultural/community events with configurable Judge Rubrics, offline-capable multi-judge scoring, Participation showcase mode, and Organizer winner publication).

## Clarifications

### Session 2026-12-18

- Q: When an Organizer explicitly turns on public visibility of individual judge scores for a cultural event, should spectators see anonymous labels ("Judge 1", "Judge 2") or the judges' real names? → A: Anonymous labels only ("Judge 1", "Judge 2", etc.) alongside their numeric criterion scores; Organizers/Admins still see real judge names in the workspace.
- Q: If a Judge scored performances offline and reconnects after an Organizer has already published the final winners for that category, how should the system handle those late-arriving judge scores? → A: Reject the late sync with a clear "Winners already published — ask Organizer to re-open judging" notice, keeping the scores safely queued in the Judge's Sync Drawer for retry if judging is re-opened.
- Q: Should members be able to optionally enter their song, poem, or speech title when registering for a cultural category, or should performance titles be entered only by Organizers when building the stage lineup? → A: Members can optionally enter a song/poem/speech title when registering for a Cultural/Participation category; Organizers can edit or fill it in anytime on the stage lineup.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Cultural Module Setup, Rubric Presets & Stage Lineup (Priority: P1)

An Admin or Festival Organizer sets up cultural and community showcase events inside a festival—such as Singing, Poetry, Speech, Dance, or an open-mic showcase—using built-in starter presets or custom judging criteria, creates Solo or Group categories, assigns Judges to the module, and builds the stage performance lineup with performance order and song/poem/speech titles for registered participants (including Guest/Offline walk-ins).

**Why this priority**: Without configurable cultural modules, rubric definitions, judge assignments, and a stage lineup, Judges cannot score performances and audiences cannot see who is performing.

**Independent Test**: Can be fully tested by creating a Singing module from the Singing starter preset inside a festival, customizing a criterion's label and maximum score, adding an Under-16 Solo category, registering three participants (including one Guest participant), ordering them `#1`, `#2`, `#3` with song titles, and confirming the lineup appears in the Organizer workspace and public festival view.

**Acceptance Scenarios**:

1. **Given** an Admin or Festival Organizer is managing a festival, **When** they add a new Cultural or Other module and choose a starter preset (Singing, Poetry, Speech, or Custom Cultural Event) with Judge Rubric mode, **Then** the module is created with editable judging criteria (each having a display label, maximum score, and weight) and defaults to keeping individual judge scores private from the public showcase.
2. **Given** an Admin or Organizer opens an existing Cultural module's configuration, **When** they add, edit, reorder, or remove rubric criteria (or toggle whether individual judge scores are publicly visible), **Then** the updated rubric is saved and immediately reflected on the Judge scoring sheet for that module.
3. **Given** a Cultural category has registered Solo or Group participants (including Guest/Offline walk-ins), **When** an Organizer creates or updates performance entries with stage sequence numbers (`order_number`), performance titles/topics, and stage status (`SCHEDULED`, `PERFORMING`, `COMPLETED`, `ABSENT`), **Then** the lineup is saved in sequence order and can be reordered at any time before publication.
4. **Given** an Organizer assigns a community member the Judge role scoped to a specific Cultural module (or festival), **When** that member opens their workspace, **Then** they see the assigned Cultural categories ready for judging, while unassigned members cannot access the Judge scoring sheet.

---

### User Story 2 - Offline-Capable Judge Rubric Scoring & Strict Judge Isolation (Priority: P1)

An assigned Judge opens their mobile phone or laptop backstage during a cultural competition (even with zero internet connectivity after downloading the festival for offline use), switches quickly between performers in stage order, enters scores for each rubric criterion and optional private remarks, sees the auto-calculated total score update immediately, saves drafts or submits scores locally first, and syncs seamlessly when connectivity returns—while being strictly isolated from viewing or editing any other Judge's scores.

**Why this priority**: Multi-judge offline scoring on separate phones with strict judge independence is the core operational workflow of Slice 04 and a non-negotiable privacy and offline-first requirement.

**Independent Test**: Can be fully tested by assigning two separate Judges (Judge A and Judge B) to a Singing category, taking Judge A's device offline, scoring three performers with half-point values and remarks, reloading the app offline to verify persistence, reconnecting to sync, and verifying that Judge A can only ever see and edit Judge A's own scores while Judge B sees a clean sheet for Judge B.

**Acceptance Scenarios**:

1. **Given** an assigned Judge has downloaded a festival for offline use and their device loses network connectivity, **When** they open the Judge Rubric Sheet for a category, switch between performers via the numbered performer strip, enter criterion scores (including half-point increments such as `8.5`) and optional remarks, and tap **Save Draft** or **Submit Score**, **Then** the scores and auto-calculated total are saved locally immediately, survive a full offline page reload, and display a pending sync indicator.
2. **Given** a Judge has saved offline scores and their device regains internet connectivity, **When** sync runs automatically or via **Sync Now**, **Then** each judge score is transmitted idempotently to the server without duplicates and the pending indicator clears.
3. **Given** Judge A and Judge B are both assigned to the same cultural category and Judge A has already submitted scores and remarks, **When** Judge B opens the same category, **Then** Judge B sees only their own score inputs and cannot view, infer, or modify Judge A's criterion scores, totals, or remarks.
4. **Given** a Judge has submitted a score for a performer and final winners have not yet been published, **When** the Judge unlocks and updates a criterion score before publication, **Then** the revised score and updated total are saved and synced cleanly.
5. **Given** a Judge enters a criterion score outside the allowed range (less than `0` or greater than the criterion's `max_score`), **When** they attempt to save or submit, **Then** the system rejects the invalid score with a clear bilingual validation message.

---

### User Story 3 - Score Aggregation, Tie Review & Organizer Winner Publication (Priority: P1)

Once Judges submit and sync their rubric sheets, a Festival Organizer or Admin reviews the aggregated tally across all Judges—seeing each Judge's submitted scores alongside the automatically computed aggregate total and suggested rankings—resolves any ties, optionally assigns special award labels (such as *1st Prize*, *Best Voice*, or *Special Mention*), and publishes the final winners so they appear on the public event showcase.

**Why this priority**: Without centralized aggregation, tie handling, and controlled publication, multi-judge scores cannot become official community results.

**Independent Test**: Can be fully tested by having two Judges submit scores for three performers (including a tie for 2nd place), opening the Organizer's Cultural Results & Publication view to inspect individual judge totals and the aggregated average, assigning final ranks (1st, 2nd, 3rd) and a *Special Mention* label, publishing winners, and verifying the public **Final Winners** tab updates immediately.

**Acceptance Scenarios**:

1. **Given** two or more Judges have submitted scores for performers in a `JUDGE_RUBRIC` category, **When** an Organizer or Admin views the category's judging summary, **Then** the system displays each performer's submitted judge count, each Judge's individual breakdown (visible only to Organizers/Admins), the automatically computed aggregate score (mean of submitted judges' weighted totals), and suggested rankings ordered from highest to lowest score.
2. **Given** two performers have identical computed aggregate scores (a tie), **When** the Organizer reviews the suggested rankings, **Then** the tie is clearly highlighted and the Organizer can either assign a shared rank (e.g., both 2nd) or manually break the tie before publishing.
3. **Given** an Organizer confirms the final ranks (`1`, `2`, `3`, etc.) and optional award labels (e.g., *1st Prize*, *Best Voice*, *Special Mention*), **When** they trigger **Publish Winners**, **Then** the published rankings and awards become visible on the public **Final Winners** tab of the module, and Judge score sheets for that category lock against further routine edits unless an Organizer explicitly unpublishes/re-opens judging.
4. **Given** a Judge only saved a draft score (not yet submitted), **When** the system computes the performer's aggregate score, **Then** unsubmitted drafts are excluded from the official aggregate total and flagged to the Organizer as pending/draft.

---

### User Story 4 - Non-Scored Showcase & Participation Events (Priority: P2)

An Organizer runs non-competitive community or cultural activities—such as open-mic sessions, felicitation ceremonies, workshops, or friendly group showcases—using the `PARTICIPATION` template mode, tracking participant/group lineup order, topics or performance titles, attendance/stage completion status, and optional appreciation or award labels without requiring numeric judging.

**Why this priority**: Many community festival sessions are celebratory showcases rather than scored competitions; supporting them through the same modular system avoids workarounds and keeps all festival schedules unified.

**Independent Test**: Can be fully tested by creating an "Open Mic & Felicitation" module with `PARTICIPATION` mode, adding a category, building a lineup of four performers/groups with topics, marking stage attendance/completion, assigning a *Crowd Favorite* appreciation label to one entry, and verifying the public module page displays the lineup and appreciation awards without numeric score columns.

**Acceptance Scenarios**:

1. **Given** an Admin or Organizer creates a Cultural or Other module with the `PARTICIPATION` template, **When** they configure the module, **Then** no rubric criteria are required and the category does not display numeric Judge scoring controls.
2. **Given** a `PARTICIPATION` category has registered Solo or Group entries, **When** an Organizer sets their performance order, titles/topics, stage status (`SCHEDULED`, `PERFORMING`, `COMPLETED`, `ABSENT`), and optional appreciation labels (e.g., *Special Appreciation*, *Crowd Favorite*), **Then** those details save (including offline) and appear on the public event page without numeric score clutter.

---

### User Story 5 - Public Cultural Showcase, Privacy & Bilingual Support (Priority: P2)

Public visitors and signed-in community members browse published Cultural and Other modules inside a festival on both desktop web and mobile PWA in English or Hindi, viewing the stage **Lineup & Order** and **Final Winners** tabs with rich cultural visual styling, while private personal data and individual judge scores remain strictly protected by default.

**Why this priority**: Families and community members rely on the public showcase to check stage order and celebrate winners; privacy and bilingual parity are core constitutional mandates.

**Independent Test**: Can be fully tested by visiting a published Cultural module page while signed out in both English (`/events/<slug>/<moduleSlug>`) and Hindi (`/hi/events/<slug>/<moduleSlug>`) on mobile and desktop viewports, verifying that the **Lineup & Order** and **Final Winners** tabs render cleanly, individual judge scores are hidden when the visibility toggle is off, and no phone numbers, emails, addresses, or dates of birth appear anywhere in the public response.

**Acceptance Scenarios**:

1. **Given** a festival with a Cultural module is published, **When** an unauthenticated visitor opens the module page on desktop or mobile, **Then** they can switch between category tabs and between **Lineup & Order** (showing stage order number, performer/group display name, avatar, age-group context, song/poem/speech title, and stage status) and **Final Winners** (showing published podium ranks, award labels, and computed total scores for scored events).
2. **Given** a `JUDGE_RUBRIC` module has `show_individual_judge_scores_publicly` set to `false` (the default), **When** an unauthenticated visitor or regular Member views the module, **Then** individual Judge names, per-judge criterion scores, and Judge remarks are completely omitted from both the UI and public data payloads.
3. **Given** an Organizer explicitly sets `show_individual_judge_scores_publicly` to `true` on a `JUDGE_RUBRIC` module and publishes winners, **When** a public visitor views the **Final Winners** tab, **Then** per-judge criterion breakdowns appear under anonymous labels ("Judge 1", "Judge 2", etc.) alongside the computed total score, while real judge names and private judge remarks remain hidden from public visitors.
4. **Given** a user switches the site language between English and Hindi, **When** viewing any public cultural page, the Judge Rubric Sheet, or the Organizer cultural management controls, **Then** all UI labels, rubric template headers, status badges, and validation messages display in the selected language while user-entered performer names, song/poem titles, and remarks render verbatim as typed.

---

### User Story 6 - Offline Sync Conflict Handling & Guest Profile Continuity (Priority: P3)

When concurrent offline edits occur on a performance entry or a Judge's own score sheet (such as a Judge editing the same performer on two offline devices or two Organizers reordering the lineup while offline), syncing preserves data without crashes and logs a reviewable Sync Conflict for Admins. Additionally, when a walk-in Guest cultural participant later signs up and claims or merges their profile, all their past performance entries and cultural awards transfer seamlessly.

**Why this priority**: Completes end-to-end consistency with the existing offline sync engine (Slice 02) and Guest profile claim system (Slice 01).

**Independent Test**: Can be fully tested by simulating two conflicting offline edits to a `PerformanceEntry` (or `JudgeScore`), syncing both to verify a `SyncConflict` record appears in the Admin Conflict Review Log and can be resolved, and by registering a Guest performer with a published 1st Prize award, claiming/merging that Guest into a signed-up member account, and verifying the cultural award appears under the claimed member's profile.

**Acceptance Scenarios**:

1. **Given** two offline devices modify overlapping fields of the same `PerformanceEntry` (e.g., `order_number` or `title_or_topic`) or the same Judge modifies their own `JudgeScore` concurrently on two devices, **When** both devices sync, **Then** the server applies field-level Last-Write-Wins and creates an open `SyncConflict` entry visible in the Admin Conflict Review Log for Accept, Revert, or Manual Edit resolution.
2. **Given** a Guest/Offline participant performed in a Cultural category and received a published rank and award label, **When** that Guest profile is claimed via claim code or merged by an Admin into a signed-up member account, **Then** the performance entry and its published award remain attached to the member's profile without duplication or data loss.

---

### Edge Cases

- **Rubric edited after Judges have started scoring**: If an Organizer modifies rubric criteria (e.g., changes a criterion's `max_score` or adds/removes a criterion) after some Judges have already saved scores, existing submitted scores remain preserved without data loss, the Organizer sees a clear warning before altering criteria on a module with existing scores, and totals recompute safely using valid matching criteria.
- **Performer marked `ABSENT`**: An Organizer marks a performer `ABSENT`; the performer remains visible in the lineup as Absent, is excluded from automatic winner ranking suggestions, and Judges see an "Absent" indicator on the performer strip so they do not waste time scoring them.
- **Partial judge coverage**: If 3 Judges are assigned to a category but only 2 Judges submit a score for a specific performer (e.g., one Judge recused themselves or had a device issue), the computed aggregate score averages the 2 submitted scores rather than counting the missing judge as zero, and the Organizer's tally clearly displays the judge count (`2 / 3 Judges`) so the Organizer can decide whether to wait or publish.
- **Late offline Judge sync after winners are published**: If a Judge recorded scores offline and reconnects after an Organizer has already published final winners for that category, the server rejects the late `JudgeScore` sync with a clear bilingual error ("Winners already published — ask Organizer to re-open judging"), while the client preserves the scores in the Judge's Sync Drawer (marked Rejected) so they are never lost and can be retried if the Organizer re-opens judging.
- **Session expiry while Judge is offline**: If a Judge's authentication session expires while scoring backstage offline, attempting to sync prompts the Judge to sign in again while preserving all unsynced `JudgeScore` mutations intact until re-authenticated.
- **Unassigned Judge or Scorer attempting to submit a JudgeScore**: Even if a user has the `SCORER` role for a Sports module or `JUDGE` role for a different Cultural module, attempting to submit or sync a `JudgeScore` for an unassigned Cultural category is rejected by server-side role verification.
- **Zero-criteria or invalid rubric configuration**: Creating or updating a `JUDGE_RUBRIC` module with an empty criteria list, non-positive `max_score`, or non-positive `weight` is rejected with a clear bilingual validation error.
- **Empty lineup on a newly created category**: Opening a Cultural module or Judge Rubric Sheet before any performance entries are added displays a clear bilingual empty state with a next-step prompt for Organizers (e.g., "Build lineup from registered participants").

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST support `CULTURAL` and `OTHER` activity modules inside any festival using two distinct templates: `JUDGE_RUBRIC` (scored competitions) and `PARTICIPATION` (non-scored showcases and ceremonies).
- **FR-002**: System MUST provide Admin-editable starter presets for Cultural modules: **Singing** (Sur / Pitch, Taal / Rhythm, Expression & Confidence), **Poetry** (Content & Originality, Delivery & Voice Modulation, Expression), **Speech** (Content & Structure, Clarity & Delivery, Stage Presence & Time Adherence), **Custom Cultural Event** (`JUDGE_RUBRIC`), and **Showcase / Participation** (`PARTICIPATION`).
- **FR-003**: For `JUDGE_RUBRIC` modules, Admins and Organizers MUST be able to configure an ordered list of rubric criteria—each with a unique key, display label, positive maximum score, and positive numeric weight—as well as a boolean `show_individual_judge_scores_publicly` setting defaulting to `false`.
- **FR-004**: System MUST allow Organizers and Admins to create, edit, reorder, and manage `PerformanceEntry` records for registered Solo or Group participants (including Guest/Offline walk-ins) in a cultural category, capturing stage `order_number`, optional `title_or_topic` (song/poem/speech title), `status` (`SCHEDULED`, `PERFORMING`, `COMPLETED`, `ABSENT`), optional `award_label`, and optional Organizer `remarks`. Members registering for a Cultural or Participation category MUST also be able to optionally provide their initial `title_or_topic` during registration, which pre-fills the entry and remains editable by Organizers/Admins.
- **FR-005**: Organizers and Admins MUST be able to populate a category's initial performance lineup in one action from its active (`REGISTERED` and `CHECKED_IN`) registrations—carrying over any member-submitted `title_or_topic`—while also supporting manual additions, edits, and sequence reordering.
- **FR-006**: System MUST allow assigned Judges (via scoped `RoleAssignment` with `JUDGE` role for the festival or cultural module, as well as Festival Organizers/Admins if explicitly judging) to create, save as draft, submit, and edit their own `JudgeScore` for each `PerformanceEntry` in an assigned `JUDGE_RUBRIC` category.
- **FR-007**: System MUST enforce strict Judge isolation: a Judge MUST ONLY be able to view, create, and edit their own `JudgeScore` records and MUST NEVER see or modify another Judge's criterion scores, totals, or remarks.
- **FR-008**: Each `JudgeScore` MUST be unique per `(performance entry, judge)` pair, MUST validate every criterion score to be within `[0, max_score]` (supporting half-point `0.5` increments), and MUST automatically compute its `total_score` from the configured criterion scores and weights.
- **FR-009**: Both `PerformanceEntry` edits (by Organizers/Admins) and `JudgeScore` edits (by assigned Judges) MUST work completely offline-first—saving locally immediately, surviving page reloads while offline, displaying live sync status, and synchronizing idempotently upon reconnection.
- **FR-010**: Downloading a festival for offline use MUST include all `PerformanceEntry` records for its Cultural/Other categories and, when the signed-in user is an assigned Judge (or Organizer/Admin), the user's own `JudgeScore` records (never other Judges' scores for a Judge role).
- **FR-011**: System MUST automatically compute each `PerformanceEntry`'s `computed_total_score` as the arithmetic mean of all *submitted* (`is_submitted = true`) `JudgeScore` totals for that entry, excluding unsubmitted drafts and absent entries from winner ranking suggestions.
- **FR-012**: Organizers and Admins MUST have a dedicated Cultural Results & Winner Publication view showing every performer's submitted judge count, per-judge score breakdown (restricted to Organizers/Admins), computed aggregate score, tie indicators, editable final rank (`1`, `2`, `3`, etc., supporting shared tie ranks), and optional award labels.
- **FR-013**: Organizers and Admins MUST be able to publish final winners for a category (making `final_rank`, `award_label`, and `computed_total_score` visible on the public **Final Winners** tab and locking Judge edits for that category) and MUST be able to unpublish/re-open judging if a late correction or late-syncing judge sheet requires review. Any late offline `JudgeScore` sync arriving while winners are published MUST be rejected with a clear bilingual notice ("Winners already published — ask Organizer to re-open judging") while preserving the queued score locally in the Judge's Sync Drawer for retry once judging is re-opened.
- **FR-014**: For `PARTICIPATION` modules, Organizers and Admins MUST be able to manage lineup order, titles/topics, stage status, and optional appreciation/award labels (e.g., *Special Appreciation*, *Crowd Favorite*) without numeric scores or Judge Rubric sheets.
- **FR-015**: The Judge Rubric Sheet MUST adapt cleanly to both mobile PWA (`< 768px`: horizontal scrollable performer strip, touch-friendly quick-tap score controls with `0.5` step precision, live total readout, sticky Save Draft / Submit Score footer) and desktop web (`≥ 1024px`: wide rubric scoring panel with performer overview sidebar).
- **FR-016**: Public cultural module pages MUST display two tabs—**Lineup & Order** and **Final Winners** (or **Lineup & Highlights** for `PARTICIPATION` modules)—using distinct cultural visual styling, and MUST NEVER expose private member fields (phone, email, address, date of birth) or Judge private remarks.
- **FR-017**: Individual judge score breakdowns MUST remain hidden from public visitors and non-Organizer members whenever `show_individual_judge_scores_publicly` is `false`; when explicitly enabled (`true`) and winners are published, only numeric per-judge criterion scores under anonymous labels ("Judge 1", "Judge 2", etc.)—never real judge names or private judge remarks—may be displayed publicly (while Organizers/Admins continue to see real judge names in the workspace).
- **FR-018**: Concurrent offline mutations affecting overlapping fields on `PerformanceEntry` or `JudgeScore` MUST be reconciled using field-level Last-Write-Wins and generate a reviewable `SyncConflict` entry resolvable in the Admin Conflict Review Log.
- **FR-019**: Claiming or merging a Guest/Offline member profile MUST seamlessly preserve all associated `PerformanceEntry` records (via their registrations/teams) and published cultural awards, as well as any `JudgeScore` records if applicable.
- **FR-020**: All new UI screens, rubric presets, status labels, empty states, and validation messages MUST have 100% English (`en`) and Hindi (`hi`) translation parity, while user-entered performer names, song/poem/speech titles, award labels, and remarks render verbatim as typed.

### Key Entities *(include if feature involves data)*

- **PerformanceEntry**: Represents a registered Solo participant or Group's scheduled stage appearance within a Cultural or Other `EventCategory`. Attributes include category reference, registration reference, `title_or_topic` (song, poem, or speech title), `order_number` (stage sequence), `status` (`SCHEDULED`, `PERFORMING`, `COMPLETED`, `ABSENT`), `computed_total_score` (aggregated from submitted judge scores), `final_rank`, `award_label`, Organizer `remarks`, publication state, and offline sync version metadata.
- **JudgeScore**: Represents a single assigned Judge's rubric evaluation of a specific `PerformanceEntry`. Attributes include performance entry reference, judge member reference (unique together with performance entry), `criterion_scores` (score per configured rubric criterion), auto-computed `total_score`, optional private `comment`, `is_submitted` flag, and offline sync version metadata.
- **Cultural Rubric Configuration** (stored on `ActivityModule`): Defines the cultural evaluation rules for `JUDGE_RUBRIC` modules—ordered list of criteria (`key`, `label`, `max_score`, `weight`) and public visibility flag (`show_individual_judge_scores_publicly`, default `false`).
- **Category Winner Publication State** (stored on `EventCategory`): Tracks whether final cultural winners for a category have been published (`winners_published` / timestamp), governing public winner visibility and Judge edit locking.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An Organizer can create a new Cultural module from a starter preset (Singing, Poetry, or Speech), customize its rubric criteria, and generate a stage lineup for 10 registered participants in under 3 minutes.
- **SC-002**: An assigned Judge can score a performer across 3 rubric criteria and submit the score in under 20 seconds per performer on a mobile touchscreen, both online and completely offline.
- **SC-003**: 100% of offline `JudgeScore` and `PerformanceEntry` edits survive a full browser/PWA reload while disconnected and synchronize cleanly with zero duplicate records upon reconnection.
- **SC-004**: 100% of Judge isolation checks pass: an assigned Judge receives zero data from any other Judge's `JudgeScore` records across both online views and offline downloads.
- **SC-005**: 100% of privacy checks pass: public cultural showcase views expose zero private member fields (phone, email, address, date of birth), zero private judge remarks, and zero individual judge scores unless `show_individual_judge_scores_publicly` is explicitly enabled.
- **SC-006**: When 3 Judges score 5 performers offline on separate devices and reconnect, the Organizer sees accurate auto-calculated aggregate totals, clear tie indicators, and can publish final 1st/2nd/3rd rankings in under 1 minute.
- **SC-007**: 100% of Cultural and Judge UI labels, preset names, statuses, and validation messages are translated in both English and Hindi with zero missing translation keys.
- **SC-008**: All cultural event screens render cleanly without horizontal overflow or inaccessible controls on both mobile viewports (`375px` width) and desktop viewports (`1280px+` width).

## Assumptions

- **Existing Foundations Reused**: Slice 04 builds directly on `Festival`, `ActivityModule` (which already supports `CULTURAL` / `OTHER` kinds and `JUDGE_RUBRIC` / `PARTICIPATION` templates), `EventCategory`, `EventRegistration`, `Team`, `RoleAssignment` (`JUDGE` role already exists), Guest profile claim/merge (Slice 01), and the offline sync engine + offline festival download infrastructure (Slices 02–03).
- **Default Aggregation Formula**: Each Judge's `total_score` is computed as the weighted sum of their criterion scores (`sum(score * weight)`), and a performer's `computed_total_score` across multiple Judges is the arithmetic mean of all *submitted* Judge `total_score` values (rounded to 2 decimal places). Unsubmitted drafts are excluded until submitted.
- **Default Publication & Locking Behavior**: Publishing winners for a category locks `JudgeScore` edits for that category so published results do not silently drift; Organizers/Admins can explicitly unpublish/re-open judging to accept late offline judge sheets or revisions and then re-publish.
- **Lineup Ownership**: Members registering for a Cultural or Participation category may optionally enter their song, poem, or speech title (`title_or_topic`) during registration; Organizers/Admins own stage sequence ordering (`order_number`), stage status (`status`), and may fill in or edit any performer's `title_or_topic` at any time.
- **Scope Boundaries**: WhatsApp Open Graph rich share cards and production server deployment/hardening remain bounded to Slice 05; automated PDF certificate generation and audio/video recording uploads remain out of scope for v1 per the Constitution.
