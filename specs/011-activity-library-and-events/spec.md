# Feature Specification: Activity library and events

**Feature Branch**: `011-activity-library-and-events`

**Created**: 2026-12-19

**Status**: Draft (waits for the owner's yes on [the plan](../../docs/10-community-solution-plan.md))

**Input**: owner, 2026-12-19: "I dont want to hardcode event naming, games or anything but want to keep things
modular … we want all our members to easily access current events, all event info and winners."

## Why

Game names and their rules are written into the code (`MODULE_PRESETS` in the API, `LOCAL_GAME_PRESETS` in three web
pages), age groups are a fixed list, and the organizer screen is one long page full of technical words. Members have
no single place for "what is on now" or "who won".

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The samaj's own activity library (Priority: P1)

An Admin opens **Settings → Activities** and sees the samaj's list of games and programmes. They add "Tug of war"
with an icon, a colour, its result style (for example "Win / lose"), its usual rules in a few lines, and whether it is
for one person, pairs or teams. They rename "Table Tennis" to "टेबल टेनिस / Table Tennis", or switch an activity off.
A starter list can be loaded once and then changed or deleted.

**Why this priority**: every event and the casual games use this list; nothing about games stays in code.

**Independent Test**: on an empty site, load the starter list, delete "Cricket", add "Kabaddi": the New event helper
and the casual game form offer Kabaddi and not Cricket; the code has no game names (grep test).

**Acceptance Scenarios**:

1. **Given** an activity used in past events, **When** it is changed, **Then** past events keep the rules they were
   run with (the event copies the rules when the activity is added).
2. **Given** an activity is switched off, **When** an organizer makes a new event, **Then** it is not offered; old
   events still show it.
3. **Given** the result styles, **Then** they are offered with plain names and one-line help: "Sets and points",
   "Win / draw / lose", "Cricket innings", "Any score", "Judges' marks", "Taking part only".

---

### User Story 2 - Groups and event types (Priority: P1)

An Admin defines **groups** ("Under 12": age up to 11; "Women": female, any age; "Open": anyone) and **event types**
("Sports meet", "Cultural evening", "Meeting", "Puja", "Picnic", each with an icon).

**Why this priority**: replaces the fixed age-group list and gives events a kind without fixing names in code.

**Independent Test**: make the group "Ladies 35+": a member aged 40 (female) can join an activity group of that kind;
a member aged 30 sees "Not in this group" with the reason.

**Acceptance Scenarios**:

1. **Given** a member without a date of birth, **When** they join an age group, **Then** they may join and the
   organizer sees "age not known" on the entry.
2. **Given** an organizer adds a walk-in, **When** the person is outside the group, **Then** a warning shows, and the
   organizer may still add them.

---

### User Story 3 - The New event helper (Priority: P1)

An Organizer taps **New event** and goes through five short steps:
1. **Basics**: name, event type, dates, place (with a map link), cover photo, a few lines about it.
2. **Activities**: tick activities from the library (or none, for a meeting or puja); adjust rules if needed.
3. **Groups**: for each activity, tick the groups (for example Carrom → Under 16, Open, Women).
4. **Entries**: who can join (members themselves, or staff only), open and close dates, a limit per group.
5. **Check and publish**: a preview of the event page; Publish (creates a draft news post when spec 013 is in place)
   and Share.

After publishing, the **event dashboard** shows the jobs in order: entries, draws, schedule, scorers and judges,
results, winners.

**Why this priority**: replaces the long technical page; non-technical helpers can run an event.

**Independent Test**: a helper with the Organizer role makes an event with 2 activities and 3 groups on a phone in
under 5 minutes, without help (owner's check).

**Acceptance Scenarios**:

1. **Given** the helper leaves at step 3, **When** they come back, **Then** the event is a draft at step 3.
2. **Given** an event with no activities, **When** published, **Then** its page shows date, place, details, news and
   photos, and no empty results tabs.

---

### User Story 4 - Members find events, info and winners easily (Priority: P1)

**Events** shows three tabs: **Now** (events happening today, with a red "Live" mark), **Upcoming** and **Past**. An
event page has: Overview (date, place, map, contact, about), Schedule (today first), Draws and results, Winners,
Photos, News — each tab only when it has something. **Winners** (linked from Events and each event's Winners page; spec 015's menu) lists winners by event and year,
with photos, filterable by activity and group. A member's profile shows their medals.

**Why this priority**: the owner's explicit wish.

**Independent Test**: with one live, one upcoming and one past event with published winners: Now shows the live event;
the past event's Winners tab and the Winners page show the same 1st/2nd/3rd with photos; each can be shared.

**Acceptance Scenarios**:

1. **Given** a visitor (not signed in), **When** they open an event, **Then** they see everything published, and
   nothing private (constitution II).
2. **Given** a member, **When** entries are open, **Then** each group shows **Join** with a clear yes/no on whether
   they fit, and **My entries** lists what they joined.

---

### User Story 5 - The casual games use the library (Priority: P2)

The casual game form offers the library's activities instead of the fixed list.

**Independent Test**: add an activity; it appears in the casual form; switch it off; it disappears.

### Edge Cases

- Two activities with the same name: allowed only if their result styles differ; the list shows the style.
- An event's dates change after entries: entries stay; members who joined see the new date on My entries.
- Deleting an activity used by any event: not allowed; switching it off is offered instead.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Activities, groups and event types MUST be data managed from the site by Admins; the code MUST contain
  no game, programme, group or event names (a test greps the source).
- **FR-002**: A starter list MUST be a data file an Admin may load once; loading it twice MUST not duplicate.
- **FR-003**: Adding an activity to an event MUST copy its result style and rules into the event's activity
  (`ActivityModule`), so later library changes don't change past events.
- **FR-004**: Groups MUST support an age range (optional), a gender (any, female, male) and a name in English and
  Hindi; eligibility MUST be checked on Join (blocking) and on staff entry (warning).
- **FR-005**: The New event helper MUST save a draft after each step and replace `/work/festivals`; an event dashboard
  MUST list the event's jobs in order.
- **FR-006**: Events MUST support no activities; an event page MUST hide tabs without content.
- **FR-007**: `/events` MUST show Now, Upcoming and Past; `/winners` MUST list published winners by event, year,
  activity and group; member profiles MUST show their medals.
- **FR-008**: Members MUST be able to join a group themselves when entries are open and they fit; withdraw before the
  draw.
- **FR-009**: Screens MUST use the plan's plain words: Event, Activity, Group, Entry, Draw, Winners.
- **FR-010**: Offline: scoring, judging and walk-in entries stay offline-capable as today.

### Key Entities

- **ActivityType** (new): name (en, hi), icon, colour, result style, default rules (config), entry kind (one person,
  pair, team), rules text, active.
- **Division** (new, "group"): name (en, hi), age from/to, gender, order, active.
- **EventType** (new): name (en, hi), icon, order, active.
- **Festival** (exists, shown as "Event"): gains event type, cover photo, map link, contact, entries open/close, who
  can join.
- **ActivityModule** (exists, "the event's activity"): gains a link to its ActivityType.
- **EventCategory** (exists, "the activity's group"): gains a link to its Division.
- `MemberProfile.age_group` (fixed list) is replaced by eligibility from date of birth.

## Success Criteria *(mandatory)*

- **SC-001**: No game, programme, group or event name in the code (grep test in CI).
- **SC-002**: An Organizer makes and publishes an event on a phone in under 5 minutes (owner's check).
- **SC-003**: From the home page, a member reaches today's schedule, an event's results or the latest winners in at
  most 2 taps.
- **SC-004**: All existing offline scoring and judging tests still pass.

## Assumptions

- The live site has no events yet (checked 2026-12-19), so the model changes need no data migration of real events.
- The result styles (scoring templates) stay in code; each has its own scoring screen (plan § 6).
