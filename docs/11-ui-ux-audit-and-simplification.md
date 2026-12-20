# 11 — UI/UX Audit & Simplification Plan (Solo / Small-Team Mode)

**Date**: 2026-12-20  
**Trigger**: Owner feedback — the site is hard to navigate for new users, live tracking across parallel games is too heavy for 1 organizer (+ 1–2 helpers max), and event categories/lists need a modular, bracket-ready workflow.

---

## 1. Executive Summary

The application now has strong underlying capabilities (members, Excel import, teams, brackets, cricket scorecards, bilingual text, offline sync). However, adding features spec-by-spec created **two core UX problems**:

1. **Navigation & Page Overload for New Users:** Both the top menu and the public event page repeat links in multiple places and stack live-ops widgets on top of the actual games, lists, and brackets.
2. **Operational Mismatch for a 1–2 Person Team:** The site assumes a full volunteer crew tracking every court/board live every 15 seconds. In reality:
   - **Cricket (single ground/stadium):** Live scoreboard + full scorecard **works well and stays**.
   - **All other games (parallel courts/boards):** Live tracking is dropped. The organizer enters **match details** (participants, time/court if needed) and **direct Win / Lose / Draw results** straight on the bracket—while building a **modular participant list per game first** as the single source of truth for draws.

**Recommendation:** Pause the remaining unbuilt specs (`013` News, `014` Gallery, `016` Stats & Rankings) and execute **Spec 022** now. Those three specs plug into the main menu and event page, so simplifying the shell and event workflow first avoids building new pages on top of confusing navigation.

---

## 2. Screen-by-Screen Audit of Current Pain Points

### 2.1 Top-Level Navigation (`apps/web/src/lib/nav.ts`, `app-shell.tsx`)

| Issue | Current State | Impact on New Users |
|---|---|---|
| Too many overlapping destinations | Desktop header has 6 links (`Home`, *Current Event*, `Events`, `Winners`, `Stats`, `About`) + Profile menu (`Me`, `My entries`, `Members`, `Workspace`). Phone has 5 bottom tabs + `☰ More` repeating `Winners`, `About`, `Stats`, `Members`. | First-time visitors don't know whether to tap the event name, `Events`, `Winners`, or `Stats`. |
| Unfinished destination in main nav | `Stats` sits prominently in both desktop header and phone bottom bar even though Spec `016` is still a draft. | Dead-end / sparse screen right in primary navigation. |
| Redundant event entry points | Both *Current Event* and `Events` appear side-by-side in header and bottom bar, plus hero CTA on Home. | Uses up precious phone bottom-bar real estate. |

### 2.2 Public Event Page (`/events/[slug]`)

Inspecting `events/[slug]/layout.tsx`, `FestivalHubClient.tsx`, `event-menu.tsx`, and `live-hub.tsx` reveals heavy clutter:

1. **Duplicate Navigation Bars:** `EventMenu` renders tabs (`Overview`, `Schedule`, `Draws`, `Results`, `Winners`, `Info`), and then `LiveHub` inside `Overview` renders a **second row of quick-link pills** for the exact same 5 sections.
2. **Wall of Live-Ops Widgets Above the Games:** On `/events/[slug]`, before a visitor ever sees the list of games, the page stacks:
   - Notice Band
   - My Event (Follows)
   - Live Now (15-second auto-polling)
   - Up Next
   - Just Finished
   - Today's Medals
   - Alerts Card ("Notify me" Web Push prompt)
   - Duplicate Quick Links
   - Staff Tools box (TV Mode, Edit Info)
   - Notices Panel
   - "Updated 10 s ago" freshness footer
   - …and **only below all of that** do the Sports & Cultural game cards finally appear.
3. **Split Paths to Brackets & Lists:** Users can reach a bracket either via `Draws` → `/events/[slug]/bracket/[categoryId]` OR via `Overview` → Game Card → `/events/[slug]/activities/[moduleSlug]` → category selector → Bracket tab. The two pages show different controls (only one has participants, only one has Print/Share).

### 2.3 Organizer Workspace (`/work`)

Inspecting `work/page.tsx`, `work/events/[slug]/page.tsx`, `work/events/[slug]/setup/page.tsx`, and `work/festivals/page.tsx`:

1. **8 Equal-Weight Cards + 2 Queues on `/work`:** `Events`, `Members`, `People/Roles`, `Conflicts`, `Site Settings`, `Teams`, `Library`, and `Bracket Templates` all sit in one flat grid alongside Assigned Judging and Assigned Matches.
2. **Bouncing Across 5 Different Screens for One Event:**
   - `/work/events/[slug]/setup` (5-step setup wizard)
   - `/work/events/[slug]` (Event Dashboard checklist)
   - Clicking **Entries** or **Draws** on the Event Dashboard **redirects back to `/work/festivals`** — a **1,710-line** legacy monolith containing nested event/game/category/entry/match forms!
   - `/work/draw/[categoryId]` (Draw placement screen)
   - `/work/score/[matchId]` (Per-match detailed scoring page)
3. **High Effort to Record Simple Results:** For Carrom, Chess, Badminton, or Table Tennis, recording who won requires opening each match individually on `/work/score/[matchId]` and filling a sets/points or termination form—even when the organizer just wants to mark **Side A won**, **Side B won**, or **Draw** on the bracket.

### 2.4 Rigid Game Category Model (`apps/api/events/models.py`)

- Currently, `ActivityType` stores only **one** `entry_kind` (`SOLO`, `DOUBLES`, or `TEAM`), and `EventCategory` links to only **one** flat `Division` (age + gender).
- Real community events mix **format** (`Singles`, `Doubles`, `Mixed Doubles`, `Team`), **group/gender** (`Open`, `Men`, `Women`, `Boys`, `Girls`), and optional **age tier** (`U-12`, `U-16`, `45+`) within the **same** game (e.g., Badminton or Carrom having *Open Singles*, *Men's Singles*, *Women's Singles*, *Men's Doubles*, *Women's Doubles*).
- Today, the organizer must either invent dozens of redundant flat divisions or manually type each category one by one.

---

## 3. Target UX Architecture (Before → After)

### 3.1 Simplified Site Navigation

| Surface | Before | After |
|---|---|---|
| **Desktop Header** | Home · Current Event · Events · Winners · Stats · About | **Home · Events · Winners · About** *(plus Profile / Sign in; current event featured at top of Home and Events)* |
| **Phone Bottom Bar** | Home · Event · Events · Stats · Me | **Home · Events · Winners · Me** *(4 clear, spacious tabs; zero overlap)* |
| **Phone `☰ More` Drawer** | Winners · About · Stats · Members · Profile items | **About · Find Samaj People · Dark Mode** *(plus Workspace for staff)* |
| **Future Specs (`013`, `014`, `016`)** | — | News & Gallery slot cleanly into the 4-item header later; Stats returns once `016` is actually built. |

### 3.2 Simplified Public Event Page (`/events/[slug]`)

```text
┌─────────────────────────────────────────────────────────────────┐
│  [← All Events]                                                 │
│  Event Header: Title · Dates · Venue · [Share]                  │
├─────────────────────────────────────────────────────────────────┤
│  (ONLY if a Cricket/innings match is live right now)            │
│  🔴 LIVE SCOREBOARD: Team A 84/3 (9.2 ov) vs Team B [Scorecard] │
├─────────────────────────────────────────────────────────────────┤
│  Tabs:  [ Games & Lists ]   [ Winners ]   [ Info ]              │
└─────────────────────────────────────────────────────────────────┘
```

1. **Games & Lists (Default Tab):**
   - Clean grid of **Game Cards** (showing game name, category count, total entries).
   - Tapping a game opens one unified **Game View** with category pills at the top (e.g., *Open Singles*, *Men's Doubles*, *Women's Singles*).
   - Inside a category, 3 clean sub-tabs: **Bracket / Matches** (with Print & WhatsApp Share), **Participants List**, and **Results / Standings**.
   - **No duplicate `/draws` vs `/activities` confusion** — direct bracket share links (`/events/[slug]/bracket/[categoryId]`) still work cleanly for WhatsApp sharing and printing.
2. **Winners Tab:**
   - Event podiums (1st / 2nd / 3rd with photos) + Cricket awards/leaders if present + WhatsApp Share.
3. **Info Tab** *(shown only when filled)*:
   - Venue & map link, timings/schedule notes, organizer contacts, and static organizer notices.

### 3.3 Live Tracking vs. Result Feeding Matrix

| Feature | Cricket (`CRICKET_INNINGS`, single ground) | All Other Games (parallel courts/boards) |
|---|---|---|
| **Live Scoreboard on Event Page** | **Yes** (shown only when a match is in progress; auto-refreshes gently) | **No** (hidden; no 15-second live feed) |
| **Full Scorecard & Points Table / NRR** | **Yes** (Spec `018` kept in full) | Not needed |
| **Match Info (participants, time, court/board)** | **Yes** | **Yes** |
| **Direct Bracket Win / Lose / Draw Entry** | Optional fallback | **Primary mode** (2 taps right on the bracket/match list + optional short score note) |
| **Direct 1st / 2nd / 3rd Winner Entry** | Optional fallback | **Yes** (when organizer only has final winners) |
| **Push Alerts (`Notify me`), Follow Stars, TV Mode** | Hidden from default UI *(backend kept intact, not shown to regular users)* | Hidden from default UI |

### 3.4 Modular Event Lists → Bracket Source of Truth (Organizer Workflow)

```text
Step 1: Pick Event Games
        (e.g., Badminton, Carrom, Chess, Cricket)
           │
           ▼
Step 2: Combine Category Modules (Matrix Builder)
        Format:  [✓] Singles  [✓] Doubles  [ ] Mixed Doubles  [ ] Team
        Group:   [✓] Open     [✓] Men      [✓] Women          [ ] Boys/Girls
        Age:     [✓] All Ages [ ] U-16     [ ] 45+
        → Preview & untick unwanted combos → Generates event's Category Lists
           │
           ▼
Step 3: Fill Each Category's Participant List (Single Source of Truth)
        - Singles: Tick members in bulk / search / quick walk-in / Excel import
        - Doubles: Pick 2 members OR quick-type a pair name in one step
        - Team:    Pick lasting teams (existing Spec 017 flow)
        → Lock list when entries close
           │
           ▼
Step 4: One-Click "Build Bracket from List"
        - Uses the list directly (with existing Spec 012 templates, BYEs, draw lots, manual swap)
        - If list changes before locking draw, bracket stays in sync
           │
           ▼
Step 5: Feed Results (Solo-Friendly)
        - Parallel games: Tap match right on the bracket → [A Won] [B Won] [Draw] (+ optional note)
          OR jump straight to [Set 1st / 2nd / 3rd Winners]
        - Cricket: Open Live Scoreboard / Full Scorecard
```

### 3.5 Simplified Organizer Workspace (`/work`)

Collapse 8 scattered cards + `/work/festivals` into **3 clear sections**:

1. **Events** → Tap an event to open **one unified Event Manager** with 4 tabs:
   - **Details** (title, dates, venue, cover, publish toggle, info desk & notices)
   - **Lists** (add games, combine category modules, manage participant/pair/team lists)
   - **Brackets & Results** (generate/edit draw from list, tap Win/Lose/Draw inline, or open Cricket Live Scoreboard)
   - **Winners** (publish podiums & awards)
   - *Retires the 1,710-line `/work/festivals` page once complete.*
2. **People & Teams** → Member register, Excel import, lasting teams, and helper roles.
3. **Setup & Library** → Site settings, Games library, Category modules (Play format / Group / Age), Bracket templates. *(Sync conflicts appear only as an alert banner when conflicts actually exist.)*

---

## 4. Recommended Roadmap Order

1. **Now — Spec `022` (Simple UX, Modular Event Lists & Cricket-Only Live Scoreboard)**
   - **Part A:** Modular category building blocks + Event List builder (Singles, Doubles pairing, Teams) as source of truth.
   - **Part B:** One-click Bracket from List + inline Win/Lose/Draw result entry + Cricket-only Live Scoreboard.
   - **Part C:** Simplified public Event Page (3 tabs, no live-ops clutter) & trimmed Site Navigation.
   - **Part D:** Unified Organizer Workspace (3 sections + 4-tab Event Manager) & retire `/work/festivals`.
2. **Next (after real-event check):** Spec `013` News Feed → Spec `014` Gallery → Spec `016` Stats & Rankings.
