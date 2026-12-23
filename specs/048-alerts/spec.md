# Feature Specification: Alerts, and starting the event

**Feature Branch**: `feat/spec-048-alerts`

**Created**: 2026-12-22

**Status**: Draft, waits for the owner's yes. Pictures: row "Alerts and news" on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Changed on 2026-12-23** by [decision 0020](../../docs/adr/0020-people-run-the-schedule.md), once [spec 057](../057-schedule-run-by-people/spec.md) is built. "Starts soon" by an event admin takes the place of the alert
that a followed match is near. "Come now" of story 2 is part of it. The site sends nothing because of the time, except the reminder to start the event (story 1, scenario 5).

**Input**: Owner, 2026-12-22: "if would be greate if we can send alerts to people once event goes live on 2 jan … send alerts,
announcements".

**Related**: [The idea](../../docs/13-running-an-event-alone.md), [spec 046](../046-quick-control/spec.md),
[spec 047](../047-helpers/spec.md). Builds on the notices and phone alerts of spec 019.

## What exists today

- A visitor can turn alerts on and follow players. They hear when a followed match is near, starts or ends, and about
  notices marked as important.
- Alerts leave one after the other, so hundreds of phones take minutes. They leave at once, so a wrong tap cannot be stopped.
- iPhones get alerts only when the site was added to the Home Screen.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start the event (Priority: P1)

On the morning of 2 January the organizer sees what is ready, taps "Start the event", and everyone hears it.

**Why this priority**: It is the one moment that must work, and the owner asked for it.

**Independent Test**: Start a made-up event with 1,000 made-up phones and one real one.

**Acceptance Scenarios**:

1. **Given** the event day, **When** the organizer opens the site, **Then** they see whether the schedule is set, places have
   helpers, a test alert arrived on their own phone, and how many phones have alerts on. Nothing in this list blocks the start.
2. **Given** "Start the event" is tapped, **When** the page changes, **Then** the front page shows the live event for everyone, and
   the alert leaves after 10 seconds unless it is stopped.
3. **Given** the alert was stopped, **When** the organizer is ready, **Then** it can be sent again. The event stays live.
4. **Given** the second day, **When** it begins, **Then** "Start day 2" does the same with its own words.
5. **Given** the time planned for the start has passed, **When** nobody has started the event, **Then** the organizer is reminded.
   The site never starts it by itself.

---

### User Story 2 - Send an alert from ready words (Priority: P1)

**Why this priority**: Calling players and announcing a delay happen all day.

**Independent Test**: Send each ready text to a test group, in both languages.

**Acceptance Scenarios**:

1. **Given** "Send alert", **When** it is opened from a match, **Then** its two sides are chosen already, with "Please come to your
   court". From anywhere else it opens with everyone chosen.
2. **Given** ready words (come now, starts later, lunch, prizes, own words), **When** one is chosen, **Then** both languages are
   filled in, and each person gets their own language.
3. **Given** own words in only one language, **When** they are sent, **Then** everyone gets that language.
4. **Given** a group (this match, a game, helpers, everyone), **When** it is chosen, **Then** the button says how many phones will
   get it.
5. **Given** an alert was sent, **When** people open the event page, **Then** they read the same words there. People without alerts
   see them too. "Come now" for a single match is not shown there.
6. **Given** an alert, **When** the organizer wants to reach the rest, **Then** one tap opens WhatsApp with the same words and the link.

---

### User Story 3 - Turn alerts on (Priority: P1)

**Why this priority**: An alert that reaches nobody is worth nothing. Phones must be ready before 2 January.

**Independent Test**: Turn alerts on with an Android phone, an iPhone and a computer.

**Acceptance Scenarios**:

1. **Given** a visitor who sent an entry, or opened the front page a second time, **When** the page shows, **Then** a card asks once,
   in plain words, what will be sent.
2. **Given** "Not now", **When** they come back, **Then** the card does not come again. The switch stays under Me.
3. **Given** an iPhone without the site on its Home Screen, **When** they want alerts, **Then** pictures show the steps.
4. **Given** a member with alerts on, **When** they play, **Then** they hear about their own matches without following anyone.

---

### User Story 4 - Only useful alerts (Priority: P1)

**Why this priority**: Whoever gets too many turns them all off.

**Independent Test**: Run a practice day and count the alerts of one player in three games and of one visitor.

**Acceptance Scenarios**:

1. **Given** a moved time, **When** several matches of one person move, **Then** they get one alert with their next match.
2. **Given** a result, **When** it is undone within the waiting time, **Then** no alert leaves. If it is corrected later, followers
   get one correction.
3. **Given** the settings under Me, **When** someone turns off "results", **Then** they still hear about their own matches.

### Edge Cases

- No internet: the site says that the alert waits, and asks before sending when it is older than 10 minutes. "Come now" from an
  hour ago is wrong.
- The same alert is tapped twice: it leaves once.
- A phone is off: the alert is delivered for one hour, then dropped. The start of the event is delivered until that evening.
- A person signs out on a shared phone: alerts for their own matches stop there.
- A helper may call the players of their own place only.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every alert MUST wait 10 seconds and show Stop, except an alert to the organizer's own phone.
- **FR-002**: An alert to 1,000 phones MUST have left the site within 60 seconds, without slowing the pages.
- **FR-003**: The organizer MUST see how many phones were reached and how many failed. Names of people MUST NOT be shown.
- **FR-004**: Only organizers, admins and editors MAY send to everyone or to a game. Helpers MAY call players of their place.
- **FR-005**: Alerts MUST NOT contain private details. A match alert contains names, place and time only.
- **FR-006**: Each person MUST get each alert in their language, falling back to the other one.
- **FR-007**: The question to turn alerts on MUST be asked once for each device, and only after the person tapped a button of ours may
  the phone's own question appear.
- **FR-008**: Alerts about results MUST wait until the time for Undo has passed.
- **FR-009**: One change of times MUST cause at most one alert for each person.
- **FR-010**: Alerts sent by people MUST be in the history with words, group and sender.
- **FR-011**: The site MUST limit how often one sender may send to everyone (6 in an hour), with a clear message.
- **FR-012**: Phones that no longer accept alerts MUST be removed.
- **FR-013**: Starting an event or day MUST be possible to undo until the first match starts.
- **FR-014**: The site MUST stay quick when an alert brings 1,000 people to the event page within one minute.

### Key Entities

- **Alert**: words in both languages, group, sender, time, state (waiting, stopped, sent), numbers reached and failed.
- **Phone with alerts**: language, member if signed in, followed players, what it wants to hear.
- **Ready words**: name and words in both languages. The organizer can change them in the settings.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Three test phones (Android, iPhone, computer) get "The event is live" within 60 seconds of the tap.
- **SC-002**: Calling two players takes under 3 seconds from their match.
- **SC-003**: A player with 3 matches gets at most 10 alerts on a normal day.
- **SC-004**: 0 alerts leave after Stop was tapped in time.
- **SC-005**: In a rehearsal with 1,000 made-up visitors in one minute, 95% of pages open within 3 seconds and none fail.

## Assumptions

- Many people will not turn alerts on. The event page and WhatsApp carry the same words.
- The number of phones is not known yet. It is shown to the organizer from the first day.

## Out of scope

- SMS, phone calls, and WhatsApp messages sent by the site itself.
- Alerts planned for a set time.
