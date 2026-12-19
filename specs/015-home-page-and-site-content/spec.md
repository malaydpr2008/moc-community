# Feature Specification: Home page and site content

**Feature Branch**: `015-home-page-and-site-content`

**Created**: 2026-12-19

**Status**: Draft (waits for the owner's yes on [the plan](../../docs/10-community-solution-plan.md))

**Input**: owner, 2026-12-19: "want to design a great looking home page as well as correct site content and layout
… we want all our members to easily access current events, all event info and winners."

## Why

The home page today shows texts written into the code ("Annual Sports & Cultural Meet 2026", a fixed list of 8 games)
while the site has no events. The samaj's name, tagline and texts can't be changed without a programmer, and the
menu (Home, Events, Casual, Directory, Profile) doesn't lead to news, winners or photos.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Site settings (Priority: P1)

An Admin opens **Settings → Site** and sets: the samaj's name (English and Hindi), a short name, a tagline, the logo,
one or more cover photos, an "About the samaj" text, contact phone and WhatsApp number, address, and social links.
The header, the home page, the About page, the share previews, the browser tab and the installed app's name use them.

**Why this priority**: removes every fixed text; the samaj describes itself.

**Independent Test**: change the tagline and the logo: the header, the home page and a shared link's preview show the
new ones within a minute; nothing in the code names the samaj (grep test, except the default for an empty site).

**Acceptance Scenarios**:

1. **Given** a new, empty site, **Then** neutral defaults show ("Our community") with a note for Admins to fill the
   settings.
2. **Given** the installed app, **When** the name changes, **Then** the app's manifest serves the new name (installed
   copies may keep the old name until reinstalled; this is said on the settings screen).

---

### User Story 2 - The new home page (Priority: P1)

The home page, top to bottom on a phone (two columns on a computer: the feed on the left, the rest on the right):

1. **Now / Next**: if an event is live, a large card with a red "Live" mark, today's schedule and buttons Results,
   Draws, Photos; else the next upcoming event with the date, a countdown and **Join**; else a pinned announcement;
   else the cover photo with the samaj's name and tagline.
2. **Quick buttons**: Events, Winners, Gallery, Members (big icons with labels).
3. **Latest winners**: a row of cards with photo, name, activity, group and event; "All winners".
4. **News**: the feed from spec 013 (pinned first), "More news".
5. **Photos**: the latest albums from spec 014.
6. **Upcoming events**: the next three.
7. **Footer**: About the samaj, contact (tap to call or WhatsApp), Install the app, language.

Every section hides itself when empty, except News, which tells staff how to write the first post.

**Why this priority**: the owner's main wish.

**Independent Test**: with one live event, 2 winners' groups published, 12 posts and 2 albums, the home page shows
each section in order; with an empty site it shows only the cover card and the News hint; it scores at least 90 on
Lighthouse performance and accessibility on a phone profile.

---

### User Story 3 - Menu and layout that lead to what members want (Priority: P1)

The phone's bottom menu becomes **Home, Events, Winners, Gallery, Me**. "Members" (the member list) and "Friendly
games" (the casual games) move into the top menu and Me. Staff see **Workspace** in the top menu and on Me. The
computer's top menu shows the same.

**Independent Test**: from the home page, a member reaches today's schedule, the latest winners and the newest album in
at most 2 taps each.

---

### User Story 4 - Correct texts and pages (Priority: P1)

Every page's title, description and share preview come from real content or site settings; wrong or fixed texts
are gone ("Sports & Cultural Portal", the fixed game list, "Annual Meet 2026"). An **About** page shows the samaj's
text, contact and address. All texts are checked in English and Hindi by the owner.

**Independent Test**: no page shows a fixed event or game name (grep test and a page scan); the About page shows the
settings' text.

---

### User Story 5 - A great look (Priority: P2)

The design keeps the warm colours of the current design system (doc 09) and adds: a large cover photo with a soft
gradient, cards with photos first, clear Live / Upcoming / Past marks, medal colours for winners (gold, silver,
bronze), Hindi text with enough line height, and a dark mode that keeps photos readable.

**Independent Test**: the owner's check on a phone and a computer, in English and Hindi, light and dark.

### Edge Cases

- No logo set: a round badge with the short name's first letters (as today).
- A very long samaj name in Hindi: the header shows the short name on phones.
- Live and upcoming events at the same time: Now shows the live one; Upcoming lists the rest.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A single **SiteSettings** record MUST hold name (en, hi), short name, tagline (en, hi), logo, cover
  photos, about text (en, hi), contact phone, WhatsApp number, address, social links; only Admins may change it.
- **FR-002**: Header, footer, page metadata, share previews and the web app manifest MUST read site settings (the
  manifest from a server route, not a fixed file).
- **FR-003**: The home page MUST be built from content as in US2, each section hidden when empty, cached for a short
  time and refreshed when content changes.
- **FR-004**: Navigation MUST be Home, Events, Winners, Gallery, Me (phone) and the same plus Members, Friendly games
  and Workspace (computer, staff).
- **FR-005**: No samaj, event or game name MUST be in the code (CI grep test, shared with spec 011).
- **FR-006**: An About page MUST show the settings' about text, contact and address.
- **FR-007**: Lighthouse on the home page (phone profile): performance ≥ 90, accessibility ≥ 95, SEO ≥ 95.

### Key Entities

- **SiteSettings** (new, one record): as FR-001, plus "automatic news posts publish by themselves" (spec 013).

## Success Criteria *(mandatory)*

- **SC-001**: The owner changes the samaj's texts and logo without help.
- **SC-002**: Lighthouse thresholds in FR-007 pass in CI.
- **SC-003**: From the home page: today's schedule, latest winners, newest album, each in ≤ 2 taps.
- **SC-004**: The owner approves the look on a phone and a computer, in both languages (owner's check).

## Assumptions

- Specs 011, 013 and 014 are done first (live events, winners, news, albums feed the home page); the settings and the
  text corrections (US1, US4) could be done earlier if the owner wants the wrong texts gone sooner.
