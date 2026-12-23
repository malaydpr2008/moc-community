# Feature Specification: The bell of every member, and rights in the owner's panel

**Feature Branch**: `feat/spec-055-simple-scoring` (built together with the simple scoring of spec 055)

**Created**: 2026-12-23

**Status**: Built on this branch, waits for the owner's yes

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

### Edge Cases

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

## Success Criteria *(mandatory)*

- **SC-001**: From the start by an admin to the strip on an open page of the scorer: 30 seconds at most.
- **SC-002**: From the strip to the points: one tap.
- **SC-003**: The owner gives a right to a known person in under 15 seconds.

## Not included

Children's matches for their parents, and alerts for everybody at once ([spec 048](../048-alerts/spec.md)).
