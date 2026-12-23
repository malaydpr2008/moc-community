# Feature Specification: Volunteers, leaders and silent places

**Feature Branch**: `feat/spec-051-volunteers-and-duty`

**Created**: 2026-12-22

**Status**: Draft, approved by the owner on 2026-12-22. Pictures: rows "Volunteers" and "When you cannot see everything" on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Changed on 2026-12-23** by [decision 0020](../../docs/adr/0020-people-run-the-schedule.md), once [spec 057](../057-schedule-run-by-people/spec.md) is built. Story 5 (a silent place is noticed by itself), FR-009, FR-010 and
SC-003 are dropped: no questions go out by themselves. Story 8 ("it is being played now") stays, because a person says it.

**Input**: Owner, 2026-12-22: "we should add volunteer option and associate roles with that, any person who click volunteer
will pop tasks and pressing those tasks like media coverage, scorer will send a notification in admin's request list. I can
approve from there quickly." And: "i might be missing and never know whats going on where … we definately need a team but i am
not sure how to manage it and rely on them."

Owner, 2026-12-22 (second message): "when an event is live someone can volunteer before or even in the middle to pick up from there. it would be great if
some people find which game is going and sent alerts so admin can make it live."

**Related**: [The idea](../../docs/13-running-an-event-alone.md), decision
[0014](../../docs/adr/0014-helpers-are-roles-with-a-place-and-an-end.md). Rights, codes and the helper's page are in
[spec 047](../047-helpers/spec.md). This spec replaces its story 3. Schedule: [spec 052](../052-one-line-for-each-game/spec.md).

**Changed on 2026-12-23** by [spec 055](../055-volunteer-jobs-and-record/spec.md): scoring is a job for one match and one person, everything
else is a permanent control. A half day only says when somebody has time. The owner alone sees activity points and a record, so FR-013 no longer
holds. A "helper" is a volunteer.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Volunteer with one tap (Priority: P1)

A member taps "Volunteer" on the event page. The tasks appear. A tap on a task sends the request.

**Why this priority**: People must be collected days before the event. Everything else needs them.

**Independent Test**: Volunteer on a phone in both languages, take it back, and volunteer for two tasks.

**Acceptance Scenarios**:

1. **Given** a member, **When** they tap Volunteer and then a task, **Then** the request is sent, without a form.
2. **Given** a sent request, **When** they like, **Then** they say which half days they can come. Without an answer, any time counts.
3. **Given** a person who plays, **When** the request is shown, **Then** both sides see that they are kept free around their matches.
4. **Given** a visitor who has not signed in, **When** they tap a task, **Then** they sign in once and the request goes out after it.

---

### User Story 2 - Approve quickly (Priority: P1)

**Why this priority**: A slow list would not be used.

**Independent Test**: Approve one, refuse one, approve the rest together, and undo.

**Acceptance Scenarios**:

1. **Given** a new request, **When** it arrives, **Then** the organizer gets an alert, and several within 15 minutes come as one.
2. **Given** the list, **When** Approve is tapped, **Then** the person is in the team and is told. Undo is possible.
3. **Given** "Approve all", **When** it is tapped, **Then** people under 18 stay in the list for a decision of their own.
4. **Given** an approved person without a place, **When** they open the site, **Then** they have no extra rights yet.

---

### User Story 3 - Who is where (Priority: P1)

**Why this priority**: Approved people help only when each knows a place and an hour.

**Independent Test**: Fill 8 places for one half day with 12 made-up people, of whom 4 also play.

**Acceptance Scenarios**:

1. **Given** the team plan, **When** a half day is opened, **Then** each place shows its person, or that nobody is there.
2. **Given** open places, **When** "Fill them for me" is tapped, **Then** the site chooses people by task, free time and own matches,
   gives nobody more than two half days, and asks each of them. One Undo takes it back.
3. **Given** a person on a place, **When** their time begins, **Then** their buttons open by themselves, and close at the end.

---

### User Story 4 - Know in time who comes (Priority: P1)

**Why this priority**: This is the answer to "can I rely on them": the site asks early and has a spare.

**Independent Test**: Go through one evening and morning with a person who confirms, one who refuses and one who is silent.

**Acceptance Scenarios**:

1. **Given** the evening before, **When** it is 6 pm, **Then** each person is asked "Can you come tomorrow?" with Yes and No.
2. **Given** a No, or no answer by 9 pm, **When** a spare is free, **Then** the spare is asked. The organizer sees who did not answer.
3. **Given** the day, **When** a person stands at the place, **Then** they tap "I am here".
4. **Given** nobody has arrived 10 minutes before the start, **When** a spare is there, **Then** the spare and the leader are told.
5. **Given** an approved person, **When** they open "Practice match", **Then** they can try everything with made-up names. Nothing of it is
   stored in the event.

---

### User Story 5 - A silent place is noticed by itself (Priority: P1)

**Why this priority**: The organizer cannot be everywhere, so silence itself must raise the hand.

**Independent Test**: Let a match run over its usual length with a silent helper, then with a silent leader.

**Acceptance Scenarios**:

1. **Given** a match runs longer than usual, **When** nothing is heard, **Then** the helper is asked "Still playing?".
2. **Given** no answer for 3 minutes, **When** the area has a leader, **Then** the leader is asked.
3. **Given** no answer for 2 more minutes, **When** the players or captains have the site, **Then** both sides are asked who won.
4. **Given** still no result after 6 more minutes, **When** it comes to the organizer, **Then** they see all steps so far and what the sides
   said, with one button to accept it.
5. **Given** the two sides say different things, **When** it is shown, **Then** no winner is proposed.
6. **Given** any answer on the way, **When** it arrives, **Then** the later steps do not happen.

---

### User Story 6 - Leaders and a deputy (Priority: P1)

Replaced on 2026-12-23 by event admins ([spec 054](../054-event-admins/spec.md)).

**Why this priority**: One person can keep contact with four people, but not with twenty.

**Independent Test**: Run an area as leader, try something in another area, then switch the organizer to "away".

**Acceptance Scenarios**:

1. **Given** an area such as "Tables", **When** a leader is named, **Then** they start, finish and correct matches, put approved people on
   places and move times, in this area only.
2. **Given** a leader, **When** they try to approve a new volunteer, change a draw or move a final, **Then** the site refuses.
3. **Given** the organizer taps "I am away for a while", **When** something would come to them, **Then** the deputy gets it, until they
   tap "I am back".
4. **Given** no deputy, **When** the organizer wants to be away, **Then** the site asks for one first.

---

### User Story 7 - A short report each hour (Priority: P2)

**Why this priority**: Knowing that all is well is worth as much as an alarm.

**Independent Test**: Read the report of a quiet hour and of a bad one.

**Acceptance Scenarios**:

1. **Given** the event is live, **When** an hour has passed, **Then** the organizer gets one line: matches done and left, minutes late, places
   that need help.
2. **Given** the organizer does not want it, **When** they turn it off, **Then** it stops. Alarms still come.

---

### User Story 8 - Anyone can say "it is being played now" (Priority: P1)

**Why this priority**: Hundreds of people see the courts. They are the eyes of an organizer who is somewhere else.

**Independent Test**: Report the same match from three phones, make it live, undo it. Then report a wrong match.

**Acceptance Scenarios**:

1. **Given** the event is live and a match is not, **When** a signed-in person taps "It is being played now" on the match, the schedule or the
   event page, **Then** the organizer, or the leader of the area, is told. A visitor signs in first.
2. **Given** several people report the same match, **When** the organizer looks, **Then** it is one request with their names, not many.
3. **Given** a request, **When** "Make it live" is tapped, **Then** the match is live with the time at which it was first seen, and the forecast is
   calculated again.
4. **Given** a request, **When** "No, not yet" is tapped, **Then** it is gone, and for 10 minutes this match cannot be reported.
5. **Given** a report, **When** nobody has decided yet, **Then** the public page does not show the match as live.
6. **Given** a live match, **When** somebody taps "It is over", **Then** this counts as a sign for story 5: the helper is asked at once.
7. **Given** a reporter whom the organizer knows, **When** "Trust" is tapped beside the name, **Then** the person may make matches live from now
   on ([spec 047](../047-helpers/spec.md), story 8).

---

### User Story 9 - Volunteer while the event is running (Priority: P1)

**Why this priority**: The best helper is often the person who is standing there and sees that nobody counts.

**Independent Test**: Volunteer at a place whose match is in the second set, and finish it.

**Acceptance Scenarios**:

1. **Given** the event is live, **When** a person volunteers, **Then** the open places are offered first, with "now". The request is marked "wants
   to start now" and stands at the top of the list.
2. **Given** approval, **When** the place opens, **Then** the running match is shown with start time, points and who counted until when, and the
   person confirms the score, corrects it, or chooses "only the winner".
3. **Given** another helper is still active there, **When** the new one wants to take over, **Then** the first is asked. After one minute without an
   answer the new one may go on. No point is lost.
4. **Given** a helper cannot stay, **When** they tap "I have to go", **Then** the place is offered to spares and shown as open.

### Edge Cases

- People report for fun: a person may have 3 undecided reports at most, and an organizer can stop reports from one person for the day.
- The reported match is not next in the line: it is taken as it is, and the line goes on around it.
- Both sides are not known yet: the match cannot be reported.

- Far more volunteers than needed: they stay approved as spares and are thanked.
- Too few volunteers: places with the most matches are filled first. The others work with "winner only".
- A volunteer's match comes earlier than planned: they are taken off the place in time, and a spare is asked.
- A phone without alerts: the question waits on the event page. The person is shown as "not reached", with a call button for the
  organizer.
- One side has no phone: the answer of one side is shown as the word of one side.
- A person approved for "help people with the website": they get no buttons, and are on the plan only.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Volunteer MUST be on the event page, in "Me" and as a link and code to share.
- **FR-002**: A tap on a task MUST send the request. Taking it back MUST be possible at any time.
- **FR-003**: Every task MUST be work on this website (owner, 2026-12-23): score matches, photos and news, keep matches up to date, keep
  the stage list up to date, help people with the website. Chairs, water and guests are not our matter. Organizers MUST be able to
  hide a task that is not needed.
- **FR-004**: A task MUST lead to existing roles only (decision 0014). "Help people with the website" gives no role.
- **FR-005**: Approving MUST NOT give rights by itself. Rights MUST begin with a place and a time.
- **FR-006**: Only organizers and admins MAY approve. They MUST see name, village, task, free time and "under 18", without the exact age.
- **FR-007**: The plan MUST NOT put a person on a place while they are needed in a match, from 30 minutes before to 30 minutes after it.
- **FR-008**: What players or captains say MUST be a message, never a result. A person with the right MUST confirm it.
- **FR-009**: The times of story 5 MUST be adjustable for the event, and MUST count from the usual length of the game (spec 046).
- **FR-010**: Each question MUST go to one person at a time, except the two sides of a match.
- **FR-011**: A leader's right MUST be checked by the server for area, action and time.
- **FR-012**: Leaders MUST NOT see private details, unless the organizer allows "may call players" for this leader. Then only the number of
  players with a match in the area on that day is reachable, and each use is in the history.
- **FR-013**: Replaced by spec 055, FR-011 to FR-015: points come only from recorded work, and only the owner sees them.
- **FR-014**: Requests and plans MUST NOT be public. Names of helpers at a place are shown to staff only.
- **FR-015**: A report by someone without a right MUST NOT change anything that others see.
- **FR-016**: Reports MUST need a signed-in person, and MUST be limited for each person. Names of reporters are for staff only.
- **FR-017**: Reports of one match MUST be one request and at most one alert.

### Key Entities

- **Request to volunteer**: person, tasks, half days, answer, answered by.
- **Duty**: person, place, half day, asked, confirmed, arrived, ended.
- **Area**: name in both languages, places, leader.
- **Question**: match, asked whom, when, answer.
- **Deputy**: person, away from and until.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A signed-in member volunteers within 10 seconds.
- **SC-002**: 10 requests are answered in under 30 seconds.
- **SC-003**: In the practice day, every silent match reaches somebody within 5 minutes, and the organizer within 12.
- **SC-004**: In the practice day, the organizer gets fewer than 6 questions in an hour with 8 places.
- **SC-005**: On the evening before, every place has a confirmed person or is named as open.
- **SC-006**: From the tap of a reporter to a live match takes under 15 seconds when the organizer has the phone in hand.
- **SC-007**: A new volunteer continues a running match within 30 seconds after approval.

## Assumptions

- With 8 places and 4 half days there are 32 duties. With two for each person, that is 16 people, 4 leaders and 4 spares.
- With fewer people, one person looks after neighbouring tables, and leaders take a place too. About 10 people is the least.

## Out of scope

- Chat, rewards, certificates for volunteers, and exact working hours.
