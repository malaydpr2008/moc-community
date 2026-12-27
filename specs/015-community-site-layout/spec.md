# Feature Specification: The community site's layout (the parent site)

**Feature Branch**: `015-community-site-layout`

**Created**: 2026-12-19 (first draft "Home page and site content"; rewritten the same day after the owner's new
direction)

**Status**: Approved by the owner 2026-12-19 ("approved"); in implementation

**Input**: owner, 2026-12-19: "my purpose is to manage community and its event properly because this is just one
event. we can have same site layout and call this current one as parent while manage events wisely but we want our
audience to see current event for now while they can access past or future event plannings in some section. I dont
really like our website exposing areas like casual directory or whatever. what is the purpose. lets consider current
layout as parent and design proper website layout for it first. plan it and prepare spec and wait before
implementing."

## Clarifications

### Session 2026-12-19

- Q: How should an event sit inside the community site? → A: **An event mini-site**: each event has its own address
  inside the site (`/events/<name>`) with its own cover and its own small menu (Overview, Schedule, Draws, Results,
  Winners, Photos, News); the community site's menu stays around it.
- Q: Which main menu? → A: **Event-first**: Home · *the current event's name* · Events · News · Gallery · About; the
  current event's item disappears when nothing is current. Sign in / My profile on the right; Workspace only for
  staff, inside the profile menu.
- Q: What happens to Casual games and the Directory? → A: Not hidden: **give them meaning**. The Directory becomes
  **"Find samaj people"** (signed-in members find each other). Casual games become a **Stats & rankings** page (owner, later the same day: "we can use casual as stats and ranking page"),
  filled by spec 016 (player records, rankings, game stats).
- Q: How is the current event chosen? → A: **An Organizer marks one event as current**; if none is marked, the live
  event, else the next upcoming one.
- Q: Which pages under About? → A: **About the samaj** only (written by an Admin, English and Hindi).
- Earlier idea of many portals under a parent platform: **replaced** by this structure. The community site is the
  parent; its events are the children.

## Why

The site today is shaped like an events tool, not a community site: the menu shows Home, Events, Casual, Directory,
Profile and Workspace; "Casual" and "Directory" have no clear purpose for visitors; the header says "Sports & Cultural
Portal"; a "Synced" badge shows to every visitor; the home page shows fixed texts and a fixed game list. The owner
wants the samaj's own site, where the **current event** is in front and every other event has its place.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The current event in front (Priority: P1)

A visitor opens the site. The top of the home page is the **current event**: its cover photo, name, dates, place,
and its state in plain words ("Entries open — join by 10 March", "Today — live", "Starts in 12 days"), with buttons to
its sections (Schedule, Draws, Results, Winners, Photos, as they exist). The main menu has the current event's name as
an item. An Organizer chooses which event is current; if none is chosen, the site shows the live event, else the next
upcoming one.

**Why this priority**: the owner's main wish.

**Independent Test**: mark "Holi Milan 2027" as current: the home page and the menu show it; unmark it with another
event live today: the live one shows; with nothing live, the next upcoming shows; with no events, the home page shows
the samaj's cover, name and about text, and the menu has no event item.

**Acceptance Scenarios**:

1. **Given** an Organizer marks an event as current, **When** another event was current, **Then** only the new one is
   current (one at a time).
2. **Given** the current event has ended and is still marked, **Then** it stays current until an Organizer changes it
   (the results and winners stay in front), and Organizers see a hint "Choose the next current event".
3. **Given** an event is a draft (not published), **Then** it can't be marked current.

---

### User Story 2 - Each event is its own mini-site (Priority: P1)

Opening an event shows its own header (cover, name, dates, place, state, Share) and its own menu: **Overview,
Schedule, Draws, Results, Winners, Photos, News, Info**. During the event the Overview becomes the live hub (spec 019). Each item is its own page with its own address
(`/events/holi-milan-2027/winners`), so it can be shared. Items with nothing in them are hidden (an event with no
games shows Overview, Photos and News only). Activities of an event are under Draws and Results
(`/events/holi-milan-2027/activities/carrom`).

**Why this priority**: every event gets the same blueprint; the owner's "child" idea.

**Independent Test**: an event with 2 activities and published winners shows Overview, Schedule, Draws, Results and
Winners; sharing `/events/<name>/winners` opens straight on the winners; an event with no activities shows Overview
only (plus Photos and News once those specs are in).

**Acceptance Scenarios**:

1. **Given** the old address `/events/<name>/<activity>`, **When** opened, **Then** it moves permanently to
   `/events/<name>/activities/<activity>`.
2. **Given** a phone, **Then** the event menu is a row of tabs that scrolls sideways, with the open tab always visible.

---

### User Story 3 - All other events in one place (Priority: P1)

**Events** shows **Live now** (every event happening today, the current one first), then **Upcoming** (soonest first)
and **Finished** (newest first, grouped by year), each as a card with cover, name, dates, place and state. Finished
events show "Winners" and "Photos" links on their cards. Live counts ("4 matches live"), search and filters come with
spec 019.

**Independent Test**: with 1 live, 2 upcoming and 3 finished events over two years, the page shows them in that order
and grouping; each card opens its mini-site.

---

### User Story 4 - A clear menu and header (Priority: P1)

Computer header: the samaj's logo and name (from site settings), the menu **Home · <current event> · Events · News ·
Gallery · About**, the language switch (हिं / EN), and **Sign in** or the member's photo with a menu (**My profile, My
entries, Find samaj people, Workspace** for staff, **Sign out**). Phone: a top bar (logo, short name, language, ☰) and
a bottom bar **Home · <current event short name> · Events · Gallery · Me**; ☰ holds News, About, Stats & rankings and Find samaj
people. Without a current event the bottom bar is **Home · Events · News · Gallery · Me**. The "Synced" badge shows
only to staff, and to anyone when something is waiting to be sent or the phone is offline. The dark-mode switch moves
to the footer and the profile menu.

**Why this priority**: the owner disliked the exposed areas; the menu now leads to what visitors want.

**Independent Test**: as a visitor, the header shows no Casual, Directory, Workspace or Synced badge; as a scorer, the
Synced badge and Workspace show; on a phone, every main page is reachable in at most 2 taps from Home.

---

### User Story 5 - Find samaj people (Priority: P2)

Signed-in members open **Find samaj people** (from the profile menu, the ☰ menu and a Home button for members) and
search by name, native village or city. Each result is a card with photo, name, village or city, and only what that
person chose to share; **Call** and **WhatsApp** buttons appear only if they allowed their phone to be seen. A note
tells members how to appear: "Show me to samaj members" on My profile.

**Why this priority**: gives the old Directory a clear purpose; the full member details come with spec 010.

**Independent Test**: two members opted in, one not: a signed-in member finds the two by village; the third never
appears; a visitor is asked to sign in.

**Acceptance Scenarios**:

1. **Given** a member allowed their name and village but not their phone, **Then** their card has no Call or WhatsApp.
2. **Given** the old address `/directory`, **Then** it moves permanently to `/members`.

---

### User Story 6 - Stats & rankings instead of "Casual" (Priority: P2)

**Stats & rankings** (`/stats`; in ☰, and as a Home section when there are results) shows, per game, who leads this year: position,
photo, name, games played, points. Signed-in members tap **Log a friendly game** to record a game played outside an
event (as "Casual" does today). Player records, the ranking rules, game stats and
seeding from rankings come in spec 016 (cricket figures in 018); this spec moves the page, renames it and shows today's
friendly leaderboard per game and year.

**Why this priority**: gives Casual a clear purpose; the full ranking rules come later.

**Independent Test**: log 3 friendly carrom games: Stats & rankings → Carrom → this year shows the players in order; the
old `/casual` address moves permanently to `/stats`.

---

### User Story 7 - Site settings and correct texts (Priority: P1)

An Admin opens **Settings → Site** and sets the samaj's name (English and Hindi), short name, tagline (optional),
logo, cover photo, and the **About the samaj** text (English and Hindi), plus optional contact phone and WhatsApp shown
in the footer. Header, footer, page titles, share previews and the installed app's name use them. Fixed texts go:
"Sports & Cultural Portal", "Annual Sports & Cultural Meet 2026", the fixed game list.

**Independent Test**: change the name and logo: header, footer, the About page and a shared link's preview show the new
ones; a page scan and a code grep find none of the fixed texts.

**Acceptance Scenarios**:

1. **Given** an empty settings record, **Then** neutral defaults show ("Our samaj") and Admins see a "Fill the site
   settings" hint.
2. **Given** the installed app, **When** the name changes, **Then** the app's manifest serves the new name.

---

### User Story 8 - The home page (Priority: P1)

Home, top to bottom on a phone (two columns on a computer: the main column and a side column):
1. **Current event** (US1), or the samaj's cover with name and about line when there is none.
2. **Quick buttons**: the current event's sections that exist; for signed-in members also "Find samaj people" and
   "My entries".
3. **News** (spec 013; hidden until it exists, then the latest posts).
4. **Latest winners** (from published results; photo cards).
5. **Photos** (spec 014; hidden until it exists).
6. **Upcoming events** (next three) and **Past events** (last three), with "All events".
7. **Stats & rankings** (top three per game this year, when there are results).
8. **Footer**: About line, contact (if set), install the app, language, dark mode, © the samaj.

**Independent Test**: with no events, the home page shows the cover card and the footer only (and the hint for Admins);
with one current event and published winners, it shows sections 1, 2, 4 and 6 in order; Lighthouse on a phone profile:
performance ≥ 90, accessibility ≥ 95, SEO ≥ 95.

### Edge Cases

- A very long event name in the menu: shortened with "…" (full name on hover and in the event header); the phone
  bottom bar uses the event's **short name** (a new optional field; else the first word).
- Two events live on the same day and none marked current: the one that started first is shown; the other is first in
  Upcoming / live list on Events.
- Hindi pages: menu items and buttons in Hindi; event and samaj names as typed (constitution V).
- Old addresses (`/casual`, `/directory`, `/events/<name>/<activity>`) keep working by permanent redirects.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Events MUST have an Organizer-set "current" flag (at most one event), a cover photo, a short name and a
  place; the current event MUST be resolved as: the flagged published event, else the event live today, else the next
  upcoming published event, else none. An API endpoint MUST return it with its section counts.
- **FR-002**: Each event MUST have a mini-site at `/events/<slug>` with sub-pages `schedule`, `draws`, `results`,
  `winners`, `photos`, `news`, `info` and `activities/<activity>`, each hidden when empty and each with its own title and share
  preview; old `/events/<slug>/<activity>` addresses MUST redirect permanently.
- **FR-003**: `/events` MUST list live now (current first), upcoming (soonest first) and finished (newest first, by year)
  published events.
- **FR-004**: The header, phone top bar, phone bottom bar, profile menu and ☰ menu MUST follow US4 exactly; Workspace
  MUST appear only to members with a staff role.
- **FR-005**: The sync badge MUST show to staff always, and to others only when changes are waiting or the device is
  offline (constitution IV amended in 2.1.0).
- **FR-006**: `/members` ("Find samaj people") MUST be for signed-in members, list only members who opted in, search by
  name, native village and city, and show only the details each member allowed; `/directory` MUST redirect.
- **FR-007**: `/stats` MUST show per game and year the friendly leaderboard of today's casual matches, with "Log a
  friendly game" for signed-in members; `/casual` → `/stats` and `/casual/new` → `/stats/log` MUST redirect.
- **FR-008**: A single SiteSettings record MUST hold name (en, hi), short name, tagline (en, hi, optional), logo, cover,
  about text (en, hi), contact phone and WhatsApp (optional); only Admins may change it; header, footer, metadata, share
  previews and a server-made web app manifest MUST read it. It is the website's own name and logo; those of the
  organization belong to its event ([0029](../../docs/adr/0029-the-website-and-the-organization-of-an-event.md)).
- **FR-009**: `/about` MUST show the About text, the logo and the cover; the footer shows contact details only if set.
- **FR-010**: The home page MUST follow US8, each section hidden when empty, cached briefly and refreshed when the
  current event, results or settings change.
- **FR-011**: The code MUST contain no samaj name and no fixed event text (CI grep test; the neutral defaults
  excepted). Game names leave the code with the activity library in spec 011, which extends the same check.
- **FR-012**: Every screen MUST follow the plan's ease rules (plan 10 § 5) in English and Hindi.

### Key Entities

- **SiteSettings** (new, one record): as FR-008.
- **Festival** (exists, shown as "Event"): gains `is_current`, `cover`, `short_name`; uses its existing `venue`, dates,
  status and publishing.
- **MemberProfile** (exists): `directory_opt_in` is shown as "Show me to samaj members"; native village comes from
  spec 010's member details (until then, search by name and city from the address's town field is not possible; the
  page searches by name and occupation).

## Success Criteria *(mandatory)*

- **SC-001**: A visitor reaches the current event's schedule, results or winners in at most 2 taps from Home.
- **SC-002**: As a visitor, no page shows Casual, Directory, Workspace or the Synced badge (test).
- **SC-003**: Lighthouse thresholds (US8) pass in CI on the home page and an event page.
- **SC-004**: The owner approves the layout on a phone and a computer, in English and Hindi, before any later spec
  starts (owner's check).
- **SC-005**: An Organizer changes the current event in under 30 seconds.

## Assumptions

- This spec is built **first**, before 010–014; their sections (news, photos, member details) appear in the layout
  when they are built. Until then those sections and menu items are hidden, except News and Gallery in the menu, which
  show a friendly "coming soon" page only to staff and are hidden from visitors.
- The live site has no events yet, so new fields need no data migration.
- Constitution 2.1.0 (plan 10 § 9) adds the sync-badge change to principle IV.
