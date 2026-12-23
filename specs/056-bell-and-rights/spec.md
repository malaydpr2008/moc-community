# Feature Specification: The bell of every member, and rights in the owner's panel

**Feature Branch**: `feat/spec-055-simple-scoring` (built together with the simple scoring of spec 055)

**Created**: 2026-12-23

**Status**: All stories are built. Open: checks on a real phone (T007, T015, T019) and matches of children (T008)

**Changed on 2026-12-23** by [decision 0020](../../docs/adr/0020-people-run-the-schedule.md), once [spec 057](../057-schedule-run-by-people/spec.md) is built. "Get ready" (T009) becomes "Starts soon" with 30 or 15 minutes, and all
members see it in the bell.

**Input**: Owner, 2026-12-23: "we need a quick notification panel for our members where they get their concerning alerts and when
our schedulling team make a game live then they'll see it and also open their scoring panel from notification area directly. we
dont want people to search through website … this feature is a universal member feature and most of them wont get any notification
because they are simply watching … i am main admin and I want role and permission provider area in my quick access panel …
lets keep panels easy for our members and volunteers".

**Related**: [spec 048](../048-alerts/spec.md) (alerts sent to phones), [spec 055](../055-volunteer-jobs-and-record/spec.md),
[spec 054](../054-event-admins/spec.md)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - From "live" to the points with one tap (Priority: P1)

**Independent Test**: Give a match to a made-up volunteer, start it as an admin, and look at the volunteer's front page.

1. **Given** a volunteer has a match, **When** they tap the bell on any page, **Then** the match stands there with place and time.
2. **Given** an admin starts the match, **When** the volunteer looks at any page of the site, **Then** within half a minute a black strip says
   "Your match is live" with "Score now", and the bell shows a number. One tap opens the points of this match.
3. **Given** the site is closed and alerts are on, **When** the match starts, **Then** the phone tells it, and a tap opens the points.
4. **Given** the volunteer started the match themselves, **Then** the phone stays quiet.
5. **Given** the result is in, or an admin took the match, **Then** the line and the strip are gone by themselves.

### User Story 2 - Everybody has the bell, few have lines (Priority: P1)

1. **Given** a member who only watches, **When** they open the bell, **Then** they read that there is nothing for them right now.
2. **Given** a player, **When** their own match is on or begins within an hour, **Then** it stands there.
3. **Given** a volunteer, **When** an admin approved them, gave them a control or posted their news, **Then** it stands there for three days.
4. **Given** an admin, **When** something needs them or people want to score, **Then** they read how many, without names.
5. **Given** a visitor who is not signed in, **Then** there is no bell.

### User Story 3 - The owner gives rights from the same panel (Priority: P1)

1. **Given** the owner opens the bell, **When** they tap "Roles and rights", **Then** they see who waits for an answer and who has rights, and can
   search every person who has signed in.
2. **Given** a person is open, **When** a switch is moved, **Then** the right holds at once. Rights over the whole event, private details or the
   whole site ask once more first.
3. **Given** somebody waits, **When** the owner taps "Approve", **Then** what they asked for is switched on in the same step.
4. **Given** anybody else, also an event admin or organizer, **Then** this part is not there, and the server refuses.

### User Story 4 - "Get ready" finds a scorer before play begins (Priority: P1)

Owner, 2026-12-23: a match is called 5 to 10 minutes before, people ask to score it, and an admin allows it. Trusted people who
schedule are event admins and can score themselves.

1. **Given** a match with a scorer, **When** an admin taps "Get ready", **Then** the scorer reads "Your match starts soon" and gets an alert.
2. **Given** a match without a scorer, **When** an admin taps it, **Then** volunteers who offered scoring and are free see the match in their
   bell with "I can score this", and whoever tapped it hears when somebody asks.
3. **Given** the match was called, **Then** it is not live: followers hear nothing until "Start".
4. **Given** an admin taps "I will score", **Then** the match is theirs and nobody else is asked or can ask. Another admin can still take it over.
5. **Given** an admin only starts a match, **Then** it is not locked to them.
6. **Given** a match begins within 15 minutes, **When** an admin opens Control, **Then** it stands under "Starts soon" until it is called and has a
   scorer.

### User Story 5 - An alert for one match (Priority: P1)

1. **Given** a match in the schedule that has not begun, **When** anybody taps its bell, **Then** they get one alert when it goes live, and a tap on
   the alert opens the match.
2. **Given** the phone does not allow alerts, **Then** the page says why and what to do. A signed-in member sees the match behind the bell of
   the site all the same.

### User Story 6 - Trusted people are event admins (Priority: P2)

1. **Given** the owner names event admins, **Then** there is no upper limit, and each first gets only the alerts of their own area.
2. **Given** the owner opens a person in "Roles and rights", **Then** "Start matches" is there only if the person has it, to take it away.

### User Story 7 - The code of a match (Priority: P1)

Owner, 2026-12-23: when somebody is asked in passing and says yes to scoring but is no member, an admin shows the QR code of the match. They
scan it, sign in with Google at once, ask for the match, and an admin allows it.

1. **Given** an admin opens a match under "Scorers", **When** they tap "Show the code of this match", **Then** a QR code fills the screen.
2. **Given** a person without an account scans it and signs in, **Then** their request is sent without another tap, and within seconds they
   stand on the admin's screen with "Approve".
3. **Given** a member scans it, **Then** one tap sends the request.
4. **Given** the admin approves, **Then** the person's phone says so by itself, and the page for the points opens by itself once the match is live.
5. **Given** the match has a scorer or is over, **Then** the page says so without a name.
6. **Given** the schedule is ready, **When** an admin prints the codes, **Then** there is one card for each match that has not begun and whose
   sides are known.

### Edge Cases

- "Get ready" tapped without internet and sent later than five minutes: the match is marked, but nobody is called.
- Both sides are missing: the call is taken back. A second tap on "Get ready" changes nothing.

- Without internet the last lines stay, and the panel says so. Rights cannot be changed then.
- The owner cannot take the site from themselves, and the last admin stays.
- Two people have the same name: the village stands beside it.
- Who waits only for scoring is answered match by match on the page "Scorers", not here.
- A phone that two people share: what was seen is kept for each member apart.

## Requirements *(mandatory)*

- **FR-001**: The bell MUST show only what concerns this member, from the server, never from a public or shared copy.
- **FR-002**: Lines MUST be read from what is true now. Nothing MUST be stored that can be out of date.
- **FR-003**: Lines MUST NOT contain a phone number, email, age or address. For admins they are numbers without names.
- **FR-004**: The line of a live match MUST open the points of this match itself.
- **FR-005**: Whoever scores single matches and nothing else MUST NOT see other staff buttons.
- **FR-006**: Every change of a right MUST be in the history, and MUST follow the same rules as on its own page.
- **FR-007**: Only a site admin MUST be able to read or change rights here.

- **FR-008**: "Get ready" MUST NOT make a match live and MUST NOT reach followers.
- **FR-009**: Who follows a match and its players MUST get one alert, not two.
- **FR-010**: Asking for a scorer MUST NOT give any right. Only an admin gives a match.
- **FR-011**: The code MUST NOT give any right. The page behind it MUST show only what the public schedule shows.

## Success Criteria *(mandatory)*

- **SC-001**: From the start by an admin to the strip on an open page of the scorer: 30 seconds at most.
- **SC-002**: From the strip to the points: one tap.
- **SC-003**: The owner gives a right to a known person in under 15 seconds.

## Not included

Children's matches for their parents, and alerts for everybody at once ([spec 048](../048-alerts/spec.md)).
