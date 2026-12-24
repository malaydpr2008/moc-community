# Feature Specification: Scoring by match, found on the schedule

**Feature Branch**: `feat/spec-058-scoring-by-match`

**Created**: 2026-12-24

**Status**: Built on 2026-12-24. Open: PostgreSQL and real phones (T012, T013)

**Input**: Owner, 2026-12-24: "i dont think we should have any dedicated scorer page. everyone will filter matches through our schedule page. our scorer
role should be match based and it should finish as soon as match is finished. we can not allow people to score at will without event admin approvals."

**Related**: Decision [0021](../../docs/adr/0021-scoring-is-a-right-for-one-match.md). Changes [055](../055-volunteer-jobs-and-record/spec.md),
[056](../056-bell-and-rights/spec.md) and [057](../057-schedule-run-by-people/spec.md).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Nobody scores without an approval (Priority: P1)

**Independent Test**: As a volunteer with one match, and as one with "start matches", try to enter the result of another match.

**Acceptance Scenarios**:

1. **Given** a volunteer with one match, **When** they open or send another match, **Then** the server refuses it.
2. **Given** their match is finished, **When** they send anything more, **Then** it is refused. The own last tap can be undone for 2 minutes, as before.
3. **Given** a volunteer with "start matches", **When** they look at a match, **Then** they can start it and see no way to enter a result, and the server
   refuses one.
4. **Given** the update, **When** somebody had the role Scorer, **Then** it is gone, their account and scores stay, and the history lists them.

### User Story 2 - A volunteer finds a match and asks (Priority: P1)

**Independent Test**: Find a match by a player's name and ask for it, signed out at first.

**Acceptance Scenarios**:

1. **Given** the page of a match that is not over, **When** anybody taps "I can score this match", **Then** the same page opens as after the QR code.
2. **Given** a volunteer for scoring, **When** they tap "Find a match" on their page, **Then** the schedule shows only matches without a scorer, and all
   other filters work with it.
3. **Given** they asked for a match, **When** they see it on the schedule, **Then** it says so, without the names of others.

### User Story 3 - An admin answers on the schedule (Priority: P1)

**Independent Test**: Let two volunteers ask for two matches and answer both from the schedule.

**Acceptance Scenarios**:

1. **Given** requests, **When** an event admin opens the schedule, **Then** "Needs approval" says how many, and such matches say how many people ask.
2. **Given** a match, **When** they tap that line, **Then** the page of this match opens with who asks, and after the answer one tap leads back.
3. **Given** the alert or the bell about requests, **When** it is tapped, **Then** the schedule opens with "Needs approval".
4. **Given** a visitor, a member or a volunteer, **When** they open the schedule, **Then** neither the page nor its data names a scorer or a volunteer.

### User Story 4 - The scorer of a race does all of it (Priority: P2)

**Acceptance Scenarios**:

1. **Given** a race as a job, **When** the scorer taps Start, **Then** it starts. They can also enter its heats and places, and no other race.
2. **Given** its winners are posted, **When** they change them again, **Then** it is refused.

### User Story 5 - One match at a time, and always named (Priority: P1)

Owner, 2026-12-24: "how event admin will know which match?" and "a person should not be allowed to request score more than 1 in queue."

**Independent Test**: Ask for two matches as one volunteer, on the schedule and by the code, and let two admins give one person two matches.

**Acceptance Scenarios**:

1. **Given** a volunteer waits for an answer, **When** they open another match, **Then** they read which one they asked for and can change to this one.
   It never becomes two.
2. **Given** they score a match, **When** they open another one, **Then** they read that they must finish first. After the result they can ask again.
3. **Given** somebody scores a match, **When** an admin wants to give them another, **Then** there is no button, and the admin reads which match it is.
4. **Given** a request, **When** an admin reads the phone alert, the bell or the page, **Then** each names the match. The alert and the bell open it.
5. **Given** a volunteer who is in the team already asks for the next match, **Then** the admins get an alert too, at most every 15 minutes.

### User Story 6 - A match that was left is like any other (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a volunteer changes from match A to match B, **Then** A leaves the bell, the filter and the counts of the admins, and its state, time and points
   are the same as before.
2. **Given** A was left, **When** the same or another person asks for it, **Then** all goes on as for any match, and the admins' bell and phones say it anew.
3. **Given** an admin still has the page of A open, **When** they tap "Approve", **Then** nothing is given and the page says that the request is gone.
4. **Given** B was given to somebody a moment before the change, **Then** the request for A stays.
5. **Given** a started match is given back, **Then** the next scorer goes on with its points and is not asked about the old one.

### Edge Cases

- The match somebody asked for went to another person, or is over: they can ask for the next one at once.
- A result is undone after its scorer got the next match: the first comes back to them, because only they know its score. This is the one way to have two.
- Several requests or matches from before the update: matches stay until they are finished; giving one match ends all requests of that person.

- The practice event has no public schedule. There the list of matches in Control has "Needs approval".
- Somebody wants to score and chose no match: the admin sees how many, with a link to them.
- The link of the filter opens on a phone where nobody is signed in: the whole schedule, and a button to sign in.
- An old copy of Control on a phone knows nothing about the new rule: its buttons stay, and the server decides.

## Requirements *(mandatory)*

- **FR-001**: The role Scorer for a game, an event or the site MUST NOT exist.
- **FR-002**: "Start matches" MUST NOT enter results, winners or places, on the page or through the offline queue.
- **FR-003**: Who scores and who asks MUST be served only to people who decide about volunteers, with `no-store`, and never kept on the phone.
- **FR-004**: The filters MUST stand in the address and work together with search, day, game and group.
- **FR-006**: A volunteer MUST NOT have two open requests, two open matches, or a request while they score.
- **FR-007**: Every place where an admin answers MUST name the match.
- **FR-005**: The update MUST NOT delete a person, a card or a score.
