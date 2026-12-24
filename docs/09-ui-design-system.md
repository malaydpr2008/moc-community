# 09 — UI Design System & Screen Blueprints

> **Changed on 2026-12-24:** the site works online only ([ADR 0022](adr/0022-online-only.md)). Where this page says that something is saved
> on the phone first, works offline or is sent later, that is no longer so.

This document defines the visual design system, `shadcn/ui` component foundation, responsive Desktop Web + Mobile PWA layouts, and screen-by-screen blueprints for **Community Hub (`community.malayonlineclasses.in`)**.

---

## 1. Visual Identity & Design Tokens

**Direction:** *Vibrant Community & Sports* — warm, energetic, and welcoming for family/community festivals, while remaining crisp and glare-readable outdoors on mobile phones during courtside scoring.

### 1.1 Color Palette

| Role | Token / Tailwind | Light Mode (Default) | Dark Mode (Optional) | Usage |
|---|---|---|---|---|
| **Primary Brand** | `--primary` / `orange-600` | `#EA580C` (hover `#C2410C`) | `#F97316` (hover `#FB923C`) | Primary CTAs, active nav tabs, festival highlights, Game module accents |
| **Primary Soft** | `orange-50` / `orange-950/40` | `#FFF7ED` | `#431407` | Subtle badges, active tab pills, selected score cells |
| **Sports / Win Accent** | `--success` / `emerald-600` | `#059669` | `#10B981` | Winners, completed matches, Online/Synced indicator, Round-Robin leaders |
| **Cultural Accent** | `indigo-600` / `indigo-400` | `#4F46E5` | `#818CF8` | Cultural modules (Singing, Poetry, Speech), Judge rubric headers |
| **Page Canvas** | `--background` / `stone-50` | `#FAFAF9` | `#0C0A09` | Main viewport background (warm stone reduces harsh glare) |
| **Surface / Card** | `--card` / `white` | `#FFFFFF` | `#1C1917` | Match cards, festival cards, tables, modals, drawers |
| **Border / Divider** | `--border` / `stone-200` | `#E7E5E4` | `#292524` | Card outlines, bracket connectors, table rules |
| **Primary Ink** | `--foreground` / `stone-900` | `#1C1917` | `#FAFAF9` | Headings, scores, participant names |
| **Muted Ink** | `--muted-foreground` / `stone-600` | `#57534E` | `#A8A29E` | Timestamps, venue subtitles, helper copy |
| **Warning / Pending** | `--warning` / `amber-500` | `#D97706` | `#F59E0B` | Pending offline sync (`N`), draft judge sheets, walkover warnings |
| **Offline Neutral** | `stone-500` | `#78716C` | `#A8A29E` | Offline mode status pill & banner |
| **Danger / Conflict** | `--destructive` / `rose-600` | `#E11D48` | `#FB7185` | Admin `SyncConflict` badge, disqualified state, destructive actions |

> [!TIP]
> **Color Coding by Activity Kind:** Throughout the app, **Sports/Games** use warm **Marigold/Emerald** accents (`orange-600` / `emerald-600`) and **Cultural/Stage Events** use **Royal Indigo** (`indigo-600`), letting visitors and organizers distinguish them instantaneously.

### 1.2 Typography (Bilingual `en` + `hi`)

- **Headings:** `Plus Jakarta Sans` (700/600) — energetic, modern geometric warmth.
- **Body & Tables:** `Inter` (400/500/600) — crisp legibility at small sizes.
- **Hindi / Devanagari Fallback:** `Noto Sans Devanagari` loaded via `next/font/google` so Hindi labels (`/hi/*`) render crisply without system-font mismatches.
  - Apply `leading-relaxed` (`line-height: 1.6`) on Hindi copy and buttons so Devanagari vowel matras (`ि`, `ी`, `ु`, `ू`) never clip vertically.
- **Numeric Scores & Tables:** Always apply `tabular-nums` (`font-variant-numeric: tabular-nums`) on match scores, set counters, cricket overs, judge totals, and standings tables so digits align cleanly.

### 1.3 Radius, Elevation & Touch Targets

- **Border Radius:** Cards `rounded-xl` (12px), inputs & buttons `rounded-lg` (8px), status badges & filter pills `rounded-full`.
- **Elevation:** Flat-first (`border border-stone-200 shadow-xs`) on light mode; subtle hover lift (`hover:border-orange-300 hover:shadow-sm`) on interactive cards.
- **Touch Targets (Mobile PWA):**
  - Standard interactive controls: minimum `44×44px` (`min-h-11 min-w-11`).
  - Courtside `+` / `-` score buttons: `56×56px` (`h-14 w-14`) with generous spacing (`gap-3`) to prevent accidental taps while standing courtside.

---

## 2. Component Architecture (`shadcn/ui` + `Lucide`)

Built on **Tailwind CSS + `shadcn/ui` + `lucide-react`** (zero runtime lock-in, accessible Radix primitives, full keyboard & screen-reader support).

### 2.1 Core `shadcn/ui` Primitives
`Button`, `Card`, `Badge`, `Tabs`, `Dialog`, `Sheet` (drawers), `Input`, `Textarea`, `Select`, `Switch`, `Slider`, `Table`, `Avatar`, `DropdownMenu`, `Separator`, `Skeleton`, `Sonner` (toasts).

### 2.2 Custom Domain Components (`apps/web/src/components/domain/`)

| Component | Purpose |
|---|---|
| `SyncStatusPill` | Persistent top-bar pill: Green (`Synced`), Amber (`Pending N`), Gray (`Offline`), plus Red Admin conflict badge. Clicking opens `SyncDrawer`. |
| `SyncDrawer` | Slide-over `Sheet` showing queued `sync_outbox` mutations, last synced time, "Sync Now" CTA, and downloaded offline festivals. |
| `LanguageToggle` | Compact `EN / हिं` segmented button switching `next-intl` locale while preserving the current path. |
| `ModuleCard` | Activity card showing kind badge (Game vs. Cultural), icon, category count, live/completed status, and quick link. |
| `BracketTreeDesktop` | Horizontal knockout bracket tree (`≥ 1024px`) with round columns, SVG/CSS connectors, winner highlight, and `BYE` pills. |
| `BracketTabsMobile` | Mobile (`< 768px`) swipeable round tabs (`R1 → QF → SF → Final`) rendering stacked `MatchCard`s. |
| `TouchScoreStepper` | Large `+` / `-` courtside stepper for `SETS_POINTS` and `GENERIC_SCORE` templates with undo & set selector. |
| `JudgeRubricForm` | Criterion-by-criterion quick-tap `0–10` / slider rubric sheet for `JUDGE_RUBRIC` with live weighted sum. |
| `ConflictDiffCard` | Side-by-side (desktop) / stacked (mobile) comparison of `server_snapshot`, `incoming_payload`, and `merged_snapshot` with Accept/Revert/Edit actions. |
| `PrivacyNoticeBanner` | Clear indicator on `/me` and `/directory` explaining `directory_opt_in = false` default and private fields. |
| `InstallPwaBanner` | Dismissible prompt on mobile/desktop when `beforeinstallprompt` fires (plus iOS Safari "Add to Home Screen" tip). |

---

## 3. App Shell & Responsive Chrome

### Desktop / Laptop (`≥ 1024px`)
- **Top Bar (`h-16`, sticky):** Brand Logo (`Community Hub`) | Main Nav (`Home`, `Events`, `Casual`, `Directory`, `Workspace` if Scorer/Judge/Admin) | Right cluster: `SyncStatusPill`, `LanguageToggle (EN/हिं)`, Theme Toggle (Light/Dark), User Avatar / Sign In button.
- **Workspace Sidebar (`/work/*`, `w-64` collapsible):** `My Assignments`, `Festivals & Modules`, `Members & Guests`, `Sync Conflicts (N)`.
- **Max Content Width:** `max-w-7xl mx-auto px-6 py-6` (brackets and conflict tables may expand full-width within container with horizontal scroll).

### Mobile Web & Installed PWA (`< 768px`)
- **Compact Top Bar (`h-14`, sticky):** Compact logo/page title on left | `SyncStatusPill` + `EN/हिं` toggle on right.
- **Sticky Bottom Tab Bar (`h-16` + `pb-[env(safe-area-inset-bottom)]`):**
  1. **Home** (`/`)
  2. **Events** (`/events`)
  3. **Score / Play** (`/work` for Scorers/Judges/Organizers, or `/casual` for regular Members/Visitors)
  4. **Directory** (`/directory`)
  5. **Me** (`/me`)
- **Safe Area & Standalone PWA:** `viewport-fit=cover`, `display: standalone`, orange theme-color (`#EA580C`).

---

## 4. Screen-by-Screen Blueprints

### Screen 1: Community Home (`/`)
- **Hero Banner:** Active or upcoming flagship Festival card (e.g., *Annual Sports & Cultural Meet 2026*) with status badge (`LIVE` / `OPEN`), dates, venue, primary CTA (**View Festival**), and secondary CTA (**Log Casual Match**).
- **Live & Recent Activity Strip:** Horizontal scroll (mobile) / 3-column grid (desktop) of live/latest matches and cultural winners with instant WhatsApp Share button.
- **Quick Modules Strip:** Filterable chips for popular games & cultural disciplines (Carrom, Chess, Badminton, TT, Cricket, Singing, Poetry, Speech).
- **Install App Callout:** Subtle dismissible banner explaining offline-first PWA installability.

### Screen 2: Festival Hub (`/events/[slug]`) & Module View (`/events/[slug]/[moduleSlug]`)
- **Festival Header:** Title, date range, venue, status pill, and **"Make Available Offline"** button (downloads festival tree into IndexedDB with progress state → turns into `Available Offline ✓`).
- **Module Grid:** Two clear sections — **Sports & Games** (Marigold/Emerald cards) and **Cultural & Stage Events** (Royal Indigo cards).
- **Module Detail View:**
  - Category selector tabs (e.g., *Open Men's Singles*, *Under-16 Solo*, *Mixed Doubles*).
  - Sub-views depending on module `kind` and `format`:
    - Games: `Bracket` / `Standings` / `Matches` tabs.
    - Cultural: `Lineup & Order` / `Final Winners` tabs (individual judge scores hidden unless `show_individual_judge_scores_publicly = true`).

### Screen 3: Tournament Brackets & Standings
- **Knockout — Desktop (`≥ 1024px`):** Horizontal columns (`Round 1` → `Quarter-Final` → `Semi-Final` → `Final`) connected by subtle `stone-300` bracket lines. Each match box shows Seed #, Side A vs. Side B, set/score summary, court/board badge, and Emerald left-border on the advancing winner. `BYE` slots render muted.
- **Knockout — Mobile (`< 768px`):** Segmented round tabs at top (`R1`, `QF`, `SF`, `Final`) so the user never has to pinch-zoom a huge tree. Each match renders as a full-width card with clear score badges and a **"Score Match"** button (visible to assigned Scorers).
- **Round-Robin Points Table:** Sticky first column (Player/Team Name) on mobile horizontal scroll; columns: `P`, `W`, `D`, `L`, `Diff`, `Pts` (all `tabular-nums`, top 2 highlighted).

### Screen 4: Offline-Capable Touch Match Scorer (`/work/score/[matchId]`)
- **Top Strip:** Back button, Match title & round (`Badminton • Men's Singles • SF`), Court/Board chip, and live `SyncStatusPill`.
- **Adaptive Scoring Body (driven by `ActivityModule.template_type`):**
  - **`SETS_POINTS` (Carrom / Badminton / TT):**
    - Set/Board tabs (`Set 1`, `Set 2`, `Set 3`, `+ Add Set`).
    - Two large side-by-side (or stacked on narrow phones) Side A & Side B cards with huge `tabular-nums` score readout and `56×56px` **`-`** and **`+`** buttons.
    - Optional Carrom **Queen** toggle if `track_queen = true`.
  - **`WIN_DRAW_LOSS` (Chess):**
    - Three large segmented outcome buttons: `1 – 0 (White)`, `½ – ½ (Draw)`, `0 – 1 (Black)`, plus Termination chips (`Checkmate`, `Resignation`, `Timeout`, `Stalemate`).
  - **`CRICKET_INNINGS` (Cricket):**
    - Two clean Innings cards (Side A / Side B) with numeric inputs for `Runs`, `Wickets`, `Overs`, Toss selector, auto-computed Result text, Player of the Match picker, and quick "+ Add Top Performer" rows.
  - **`GENERIC_SCORE` (Admin-added games):**
    - Large Side A / Side B numeric inputs labeled with `template_config.score_unit`.
- **Sticky Bottom Action Bar:**
  - `Save Draft` (keeps `IN_PROGRESS`) and **`Complete Match`** (sets `COMPLETED`, confirms winner, auto-advances Knockout bracket).
  - Writes immediately to IndexedDB + `sync_outbox` and shows non-blocking toast: *"Saved locally • Pending sync"*.

### Screen 5: Offline-Capable Judge Rubric Sheet (`/work/judge/[categoryId]`)
- **Header:** Indigo cultural accent bar, Event & Category name (e.g., *Singing — Under-16 Solo*), Judge name, progress pill (`3 / 12 Scored`).
- **Performer Strip:** Horizontally scrollable numbered pills (`#1 Aarav ✓`, `#2 Meera ✓`, `#3 Rohan •`, `#4 Kavya`) — tapping switches performer instantly from local IndexedDB.
- **Rubric Card:**
  - Performer name, `title_or_topic` (e.g., song/poem title), and stage status.
  - For each criterion in `template_config.criteria` (e.g., *Sur / Pitch*, *Taal / Rhythm*, *Expression*):
    - Criterion label + max score + live selected value.
    - Touch-friendly `0–10` quick-tap number pills (or half-point `0.5` stepper / slider) for rapid backstage scoring.
  - Auto-calculated **Total Score** (`25.5 / 30`) prominently displayed.
  - Optional private judge remarks textarea.
- **Sticky Footer:** `Save Draft` | **`Submit Score`** (locks & queues sync; Judge can still unlock/edit until Organizer publishes final winners).

### Screen 6: Sync Status Pill & Sync Drawer
- **Status Pill States:**
  - `● Synced` (Emerald) — Online, 0 pending.
  - `● Pending (N)` (Amber) — `N` items in `sync_outbox`.
  - `● Offline` (Stone Gray) — No network; local reads/writes active.
  - `▲ Conflicts (K)` (Rose badge, Admins/Organizers only).
- **Sync Drawer (`Sheet`):**
  - Connection status summary + last synced timestamp + **`Sync Now`** button.
  - **Pending Outbox List:** Each item shows entity badge (`Match`, `JudgeScore`, `GuestProfile`), short summary, local timestamp, and status (`Queued` / `Retrying` / `Rejected`).
  - **Offline Festivals:** List of festivals cached in IndexedDB with size/count and `Refresh` / `Remove Cache` controls.

### Screen 7: Admin Sync Conflict Review Log (`/work/conflicts`)
- **Filter Bar:** Status tabs (`Open (K)`, `Resolved`) + Entity Type filter (`Match`, `JudgeScore`, `MemberProfile`).
- **Desktop Side-by-Side Diff (`≥ 1024px`):**
  - Header: Entity link, conflicting field pills, incoming actor name & timestamp.
  - 3-column comparison grid:
    1. **Previous Server Value** (before merge)
    2. **Incoming Offline Value** (from offline device)
    3. **Merged Current Value** (field-level LWW result, highlighted)
  - Action Bar: **`Accept Merged`**, **`Revert to Server`**, **`Edit Manually`**.
- **Mobile (`< 768px`):** Compact stacked diff cards showing only changed fields with the same 3 action buttons.

---

## 5. Cross-Cutting UX States & Accessibility

- **Offline Reassurance:** When offline, show a slim non-blocking top strip (*"Offline mode — viewing cached events; scores & edits save locally"*). Never replace cached screens with a browser error page.
- **Auth Expiry While Offline:** If sync fails with `401`, show an Amber banner (*"Session expired — sign in to sync N saved edits"*). Never clear `sync_outbox`.
- **Privacy Indicators:** On `/me`, display a lock icon next to private fields (`Phone`, `Address`, `DOB`) and a clear toggle for `directory_opt_in` explaining exactly which fields become visible to other signed-in members.
- **Empty & Loading States:** Bilingual (`en`/`hi`) empty state illustrations/icons with a clear next action (e.g., *"No matches scheduled yet — Add Match"*); skeleton cards for initial online loads.
- **Contrast & Accessibility:** All text meets WCAG 2.1 AA (`≥ 4.5:1` contrast); full keyboard navigation and ARIA labels on desktop brackets, tables, and dialogs.

---

## 6. UI-to-API Contract Map (Reference for Spec Kit Slices)

| UI Screen | Primary Endpoints / Sync Contracts Needed | Target Slice |
|---|---|---|
| App Shell, Health, Locale | `GET /api/v1/health/`, `manifest.webmanifest` | Slice 00 |
| Login, `/me`, `/directory`, Guest Claim | `/accounts/*` (`django-allauth`), `GET/PATCH /api/v1/me/`, `GET /api/v1/directory/`, `POST /api/v1/guests/`, `POST /api/v1/me/claim-profile/` | Slice 01 |
| Sync Pill, Sync Drawer, `/work/conflicts` | `POST /api/v1/sync/push`, `GET /api/v1/sync/pull`, `GET /api/v1/conflicts/`, `POST /api/v1/conflicts/{id}/resolve/` | Slice 02 |
| Festivals, Modules, Brackets, Touch Scorer, Casual | `GET/POST /api/v1/festivals/`, `GET/POST /api/v1/modules/`, `POST /api/v1/categories/{id}/generate-bracket/`, `GET/PATCH /api/v1/matches/{id}/` | Slice 03 |
| Cultural Lineup, Judge Rubric Sheet, Winners | `GET/POST /api/v1/performances/`, `PUT /api/v1/performances/{id}/judge-score/`, `POST /api/v1/categories/{id}/publish-winners/` | Slice 04 |
| Public Showcase & OG Sharing | Public read-only endpoints for published festivals, brackets, leaderboards, and OG metadata | Slice 05 |

---

## 7. Planned: the new home page and the ease rules (spec 015, plan 10)

**Home page (phone, top to bottom; computer: feed left, the rest in a right column):** Now / Next card (live event
with a red "Live" mark and today's schedule, or the next event with a countdown and Join, or a pinned announcement,
or the cover photo with the samaj's name) → quick buttons (Events, Winners, Gallery, Members) → latest winners (photo
cards with gold, silver, bronze marks) → news feed (photo first, title, two lines, date, Share) → latest albums →
upcoming events → footer (about, call / WhatsApp, install, language). Empty sections hide themselves.

**Visual additions:** a large cover photo with a soft dark gradient for white text; photo-first cards; status marks
Live (rose), Upcoming (orange), Past (stone); medal colours gold `#D4A017`, silver `#A8A9AD`, bronze `#CD7F32` used
with text labels (never colour alone); Hindi `leading-relaxed` everywhere.

**Ease rules for every screen** (checked in each spec's validation): plain words; Hindi everywhere; one job per
screen, longer jobs as step-by-step helpers; touch targets ≥ 48 px and text ≥ 16 px; cards, not tables, on phones;
ask before delete and offer Undo; faces with names; Share on everything worth sharing; empty states that say the next
step; light pages for cheap phones. Full list: [plan 10 § 5](10-community-solution-plan.md).
