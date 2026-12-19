# Feature Specification: The event page as the live hub

**Feature Branch**: `019-event-live-hub`

**Created**: 2026-12-19

**Status**: Approved by the owner 2026-12-19; built right after spec 015, ready for the event on 2–3 January 2027

**Input**: owner, 2026-12-19: "our event page should allow all our users to find all live ongoing events, finished and
upcoming events. we want our event page as the most important page during whole event. when event will be going on,
everyone will get information from that page. we want it curated like a pro."

## Clarifications

### Session 2026-12-19

- Q: During a live event, what is at the top of the event page? → A: **Live now**: matches and performances happening
  now with live scores, then **Up next**, then **Just finished**; an organizer notice shows as a band above when there
  is one.
- Q: Phone alerts? → A: **Yes, opt-in**: people tap "Notify me" for an event, a player or a team; free web
  notifications (no SMS); Android always, iPhone when the app is installed.
- Q: TV or projector at the venue? → A: **Yes, TV mode**: a full-screen big-screen view that cycles by itself.
- Q: Who posts live notices? → A: **The event's Organizers and the site's Editors.**

## Why

Spec 015 gives each event its mini-site and its sub-pages. During the event days, that page must be where everyone
looks: players, families, organizers, people at the venue and people at home. Today an event page shows modules and
brackets but nothing about what is happening now, what comes next, or what changed.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Live now, up next, just finished (Priority: P1)

During the event, the event's Overview becomes its **live hub**:
1. A **notice band** (the latest organizer notice, if any, with its time).
2. **Live now**: every match or performance in progress: activity, group, round, the two sides (or the performer)
   with photos, the live score in the result style's own form (sets and points, runs and overs, …), the court or
   stage. Tap to open the match.
3. **Up next**: the next matches by time and place, with "on court 2 at 11:30" in plain words; "Delayed" when late.
4. **Just finished**: the latest results with the winner highlighted and Share.
5. **Today's highlights**: medals decided today, records broken (spec 016), photos just added (spec 014).
6. **Quick links**: Schedule, Draws, Results, Winners, Info.

The page refreshes by itself every 15 seconds while open (no reload, no jumping), and shows "Updated 10 s ago".

**Why this priority**: this is what everyone opens during the event.

**Independent Test**: with 2 matches in progress, 3 scheduled and 2 finished: Live now shows the 2 with scores; a
Scorer's score change appears on another phone within 20 seconds without reloading; Up next lists the 3 in time
order; Just finished the 2 with winners.

**Acceptance Scenarios**:

1. **Given** nothing is in progress, **Then** Live now is replaced by "Next up at 11:30: …".
2. **Given** a slow connection, **Then** the refresh asks only for what changed (small replies), and the page keeps
   working with the last data and an "Offline — last updated 11:02" mark.
3. **Given** before the event starts, **Then** the hub shows the countdown, entries status, the schedule and Info;
   after it ends, it shows Winners first, then results and photos.

---

### User Story 2 - Live notices (Priority: P1)

An Organizer of the event or an Editor posts a short **notice** from the event page ("Lunch break till 2 pm",
"Cricket final moved to 4 pm, main ground"), optionally marked **Important** (red band) and linked to an activity. Notices
show in the band and in a **Notices** list on the event page, newest first; they can be edited or removed.

**Independent Test**: post an important notice: within 20 seconds it shows as the red band on every open event page,
on the TV mode, and as an alert to people who turned alerts on.

---

### User Story 3 - The schedule like a pro (Priority: P1)

**Schedule** shows the programme by day, then by time, with filters by activity, group and place (court, table,
stage). Each item shows its state: Upcoming, Live, Finished (with result), Delayed, Cancelled. "Now" scrolls to the
current time. Organizers can move an item's time or place from the page; the change shows everywhere and, if it is a
match of a followed player or team, sends an alert.

**Independent Test**: filter Day 2 + Carrom: only those items in time order; move a match to Board 3 at 12:00: the
schedule, the hub and the TV show the new place and time.

---

### User Story 4 - Follow my player or team (Priority: P2)

Anyone can tap ☆ **Follow** on a player or team (stored on the phone; for signed-in members also on their account).
The event page then shows **My event**: the followed players' and teams' next matches, live scores and results at the
top of the hub. Members' own matches are followed automatically.

**Independent Test**: follow two players: My event lists their next matches; when one starts, it moves to Live now
with a ★.

---

### User Story 5 - Phone alerts (Priority: P2)

On an event, a player or a team, people tap **Notify me** and allow notifications. They get alerts for: important
notices of that event, a followed player's or team's match about to start (10 minutes before, or when called), and
their results. Each alert opens the right page. People can turn alerts off per event from the same button.

**Independent Test**: on an Android phone, turn on alerts for an event and follow a player: an important notice and
the player's result both arrive as notifications and open the event page and the match.

**Acceptance Scenarios**:

1. **Given** an iPhone without the app installed, **Then** "Notify me" explains "Install the app to get alerts"
   with the steps.
2. **Given** many results in a few minutes, **Then** alerts for the same followed player are grouped (at most one per
   match).

---

### User Story 6 - TV mode at the venue (Priority: P2)

An Organizer opens **TV mode** on a computer connected to a TV or projector. It fills the screen and cycles by itself
every 12 seconds through: Live now, Up next, Just finished, a standings or bracket of a running group, today's
medals, and notices (an important notice interrupts and stays for 30 seconds). Large text readable from 5 metres, the
samaj's logo and the event's name always visible, a clock, no buttons needed. The Organizer can choose which screens
cycle and pin one screen.

**Independent Test**: open TV mode on a 1080p screen: each screen is readable from 5 metres (text at least 36 px), it
keeps updating for 8 hours without reload, and an important notice interrupts the cycle.

---

### User Story 7 - Info desk (Priority: P2)

**Info** (an event sub-page) holds what people ask at the help desk: venue map link and how to reach, places (courts,
tables, stages, ground) with where they are, timings, rules per activity, contact people (the Organizer's name and a
call button if they allowed it), food and water, first aid, parking, and short Q&A written by the Organizer.
The event's Organizers and the site's Editors keep it (owner decision 2026-12-19: a helper can fill the info without
getting the right to change games and scores).

**Independent Test**: fill Info with 3 places, 2 contacts and 4 Q&A: the Info page shows them; the hub's quick link
opens it.

---

### User Story 8 - Finding live, upcoming and finished events (Priority: P1)

The **Events** page (spec 015) starts with **Live now** (every event happening today, with its live count: "4
matches live"), then **Upcoming** and **Finished**, with search by name and filters by event type, year and activity.
Each finished event card shows its winners' count and photos; each upcoming card, its date and entries status.

**Independent Test**: with 2 live, 3 upcoming and 5 finished events: Live now shows the 2 with live counts; searching
"holi" finds both Holi events; filtering 2026 shows only that year's.

### Edge Cases

- Scorers working offline: their scores reach the hub when their phone syncs; the match shows "Waiting for the
  scorer's update" if a live match has not changed for 20 minutes.
- Two events live at once: each has its own hub; the home page shows the current one (spec 015).
- A match running late: "Delayed" shows on Up next and the schedule when its time has passed by 10 minutes without
  starting.
- Hindi: all labels in Hindi; names as typed; numbers in the usual digits.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The event Overview MUST switch by itself between before (countdown, entries, schedule, info), during
  (live hub, US1) and after (winners first) the event's dates.
- **FR-002**: A live feed endpoint per event MUST return live, up next, just finished, today's highlights and notices,
  with a version so clients ask only for changes; the page MUST refresh every 15 s while visible and stop when hidden.
- **FR-003**: Live scores MUST show in each result style's own form, from the existing match and performance data.
- **FR-004**: Notices MUST be created, edited and removed by the event's Organizers and by Editors; Important notices
  show as a red band and trigger alerts.
- **FR-005**: The schedule MUST support days, times, places, filters and states (upcoming, live, finished, delayed,
  cancelled); Organizers MUST be able to move time and place from the page.
- **FR-006**: Follow MUST work without sign-in (stored on the device) and sync to the account when signed in.
- **FR-007**: Opt-in web push alerts (standard Web Push with VAPID keys; free; the private key kept only in the
  server's secret file) for important notices, followed matches starting and their results; grouped per match.
- **FR-008**: TV mode MUST cycle the chosen screens, show important notices on top, stay readable from 5 m and run for a
  whole day without reload.
- **FR-009**: An Info sub-page MUST hold places, timings, rules, contacts (with consent), facilities and Q&A.
- **FR-010**: The Events page MUST show Live now (with live counts), Upcoming and Finished, with search and filters by
  type, year and activity.
- **FR-011**: Everything public MUST keep constitution II (names, photos, results only).
- **FR-012**: Scoring and judging stay offline-first; the hub only reads.
- **FR-013** (added 2026-12-19, owner): Organizer, Scorer and Judge roles MAY be limited to one event when an Admin
  gives them. An Organizer limited to one event sees and runs only that event in Workspace and cannot create events.
  Admin and Editor stay site-wide.

### Key Entities

- **EventNotice** (new): event, text, important, activity (optional), author, created, edited, removed.
- **EventPlace** (new): event, name ("Board 3", "Main ground"), description, order (used by matches' place and the
  schedule).
- **EventInfo** (new, one per event): how to reach, timings, facilities, Q&A list, contacts (people with consent).
- **Follow** (new): device or member, player or team or event.
- **PushSubscription** (new): device endpoint, keys, member (optional), events followed for alerts.
- **TvScreenSetting** (new, per event): screens in the cycle, pinned screen, cycle seconds.
- **Match** (exists): its `court_or_table` becomes a link to an EventPlace (text kept for walk-in places); delayed is
  derived.

## Success Criteria *(mandatory)*

- **SC-001**: A score entered by a Scorer appears on other phones' event pages within 20 seconds.
- **SC-002**: The live hub loads in under 2 seconds on a slow 3G profile; each refresh reply is under 10 KB when little
  changed.
- **SC-003**: TV mode runs 8 hours without reload or memory growth on a normal laptop (measured).
- **SC-004**: At the first real event, the owner judges the event page "pro" on phones and the TV (owner's check).
- **SC-005**: Alerts arrive within 1 minute of an important notice on an Android phone.

## Assumptions

- Spec 015 comes first (mini-site, sub-pages, events index, current event). This spec uses today's matches,
  performances, standings, brackets and winners; specs 012, 014, 016, 017 and 018 add more to show when built.
- No live video; YouTube live links can be added to a notice.
- Web push needs a VAPID key pair: **done on the server 2026-12-19** (home-cloud R36). The site reads
  `WEBPUSH_VAPID_PUBLIC_KEY`, `WEBPUSH_VAPID_PRIVATE_KEY` (base64url, P-256) and `WEBPUSH_VAPID_SUBJECT` from its env;
  the public key reaches browsers through an API endpoint (not a build-time variable). `pywebpush` is a new small
  dependency. `.env.example` and `infra/docker/prod.env.example` list the three names when the spec is built.
- Polling every 15 s is enough for community events (no WebSocket service, which would need a new container).
