# Feature Specification: Volunteer jobs, levels and record

**Feature Branch**: `feat/spec-055-volunteer-jobs`

**Created**: 2026-12-23

**Status**: Draft. The rules come from the owner; the number of points and the rights of each level wait for the owner's yes.

**Input**: Owner, 2026-12-23: "volunteers alone is sufficient name. people can ask to volunteer for jobs like scoring, journalist
and our admins can approve the task. once a job is alloted to a person should not be given to other … we'll have many designation
for volunteers like our admins we'll provide them bigger responsibilities and more control if they perform well. we also need to
track activity of volunteers by assigning them activity points and keep a brief record of their jobs so we can reward them later."

**Related**: decision [0019](../../docs/adr/0019-volunteer-jobs-levels-and-record.md), volunteers
[051](../051-volunteers-and-duty/spec.md), event admins [054](../054-event-admins/spec.md), rights for one place
[047](../047-helpers/spec.md).

## Words

| Word | Meaning |
|---|---|
| Volunteer | Everyone who helps with the website. The word "helper" is not used on screen |
| Job | What, where and when: "Scorer, volleyball, day 1 morning" |
| Title | What a person does in a job: scorer, match starter, judge, journalist, stage list, website help |
| Level | How much a person is trusted: volunteer, senior volunteer, team leader. Event admin stays as it is |
| Record | The list of jobs a person did, with points |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One job, one person (Priority: P1)

**Why this priority**: Two people with the same job enter different results, or each waits for the other.

**Independent Test**: Two event admins give the same job to two people at the same moment. Exactly one succeeds.

**Acceptance Scenarios**:

1. **Given** a free job, **When** an admin gives it to a volunteer, **Then** it is theirs, and nobody else can be given it.
2. **Given** a taken job, **When** an admin wants to give it to another person, **Then** the site says who has it and offers "Give it to
   … instead" or "Add one more person". Nothing is changed without that choice.
3. **Given** "Give it to … instead", **When** it is tapped, **Then** the first person's right ends and the second one's begins in the same
   moment. Both are told. What the first one did stays in their record.
4. **Given** a job for the whole event, **When** the same job in the same game is wanted for one half day, **Then** it counts as taken.
5. **Given** work that needs several people, such as three judges, **When** an admin adds one more person, **Then** each has a place of their
   own with a number or a name, such as "Judge 2" or "Table 3".

---

### User Story 2 - Ask for a job, approve it with one tap (Priority: P1)

**Why this priority**: The admins should decide, not type.

**Independent Test**: Three made-up people ask for the same job. Approve one and look at the pages of all three.

**Acceptance Scenarios**:

1. **Given** the volunteer page, **When** a member opens it, **Then** they see the kinds of jobs, and can choose a free job if they like.
   Taken jobs say "Taken", without a name.
2. **Given** a request, **When** an admin opens it, **Then** the best free job is filled in, by kind, half days, own matches and what the
   person did well before. One tap gives it.
3. **Given** two people who asked for the same job, **When** one gets it, **Then** the other stays in the list as reserve and is offered another free
   job of the same kind first. They read "This job is taken. You are in reserve", never "rejected".
4. **Given** a volunteer who cannot come, **When** they tap "I cannot do this", **Then** the job is free again, and the admins see the reserves first.
5. **Given** a person who has a match of their own at that time, **When** an admin wants to give the job, **Then** the site says so before.
6. **Given** a person who has another job at the same time, **When** an admin wants to give a second one, **Then** the site asks once more.

---

### User Story 3 - A record of every job (Priority: P1)

**Why this priority**: It must be there before the event. What is not kept on 2 and 3 January cannot be rewarded later.

**Independent Test**: Do a job, take the job back, delete the event, start fresh. The record is still there.

**Acceptance Scenarios**:

1. **Given** a job that has ended, **When** the volunteer opens "Me", **Then** they see event, title, game, half day, what they did in numbers, and
   points.
2. **Given** an event that is deleted, or "Start fresh", **When** it is done, **Then** the records of volunteers stay.
3. **Given** the practice event, **When** somebody works in it, **Then** it gives no points and no record.
4. **Given** the owner or an event admin, **When** they open the list of volunteers, **Then** they see everyone's jobs and points, and can print
   the list or save it as a sheet.
5. **Given** a volunteer who did not come, **When** the job ends, **Then** the record says "did not take part", with 0 points and no minus.

---

### User Story 4 - Activity points (Priority: P1)

**Why this priority**: The owner wants to reward people fairly, from facts and not from memory.

**Independent Test**: Enter a result, undo it, enter it again. The points are those of one result.

**Acceptance Scenarios**:

1. **Given** work done on the site, **When** it is saved, **Then** the points of the table below are added by themselves.
2. **Given** an undone start or result, or news taken down, **When** it is gone, **Then** its points are gone too.
3. **Given** results sent twice, or later from a phone without internet, **When** they arrive, **Then** they count once.
4. **Given** work outside of a job of one's own, **When** it is done, **Then** it gives no points.
5. **Given** good work that the site cannot see, **When** an admin taps "Thank you" and chooses why, **Then** the person gets 5 points, once for each
   job. An admin cannot thank themselves.

Proposed points. The owner can change them before the event:

| Work | Points |
|---|---|
| Came: did the first thing in the job, or tapped "I am here" | 5 |
| Started a match | 1 |
| Entered a result that stands | 2 |
| Scored a whole match live, instead of only the result | 5 |
| A performance kept up to date, or its marks given | 1 |
| News or photo that was posted | 3 |
| "Thank you" from an admin | 5 |

---

### User Story 5 - Levels: more trust, more control (Priority: P2)

**Why this priority**: It pays off once people have shown what they can do, so on the second day and at later events.

**Independent Test**: Make a person senior and then team leader, and try every row of the table below, also with wrong rights.

**Acceptance Scenarios**:

1. **Given** a volunteer with a good record, **When** an admin opens the list, **Then** the site suggests the next level and shows why. It never
   gives a level by itself.
2. **Given** a suggestion, **When** an event admin or the owner confirms "senior", **Then** the person is told and it holds from now on, also at later
   events.
3. **Given** "team leader", **When** somebody other than the owner tries to give it, **Then** the site refuses.
4. **Given** a level without a job, **When** the person opens the site, **Then** they can do nothing more than any member.
5. **Given** the owner or an event admin takes a level back, **When** it is done, **Then** the wider rights end at once. The record stays.

Proposed rights:

| | Volunteer | Senior volunteer | Team leader |
|---|---|---|---|
| Who gives it | Owner or event admin, by approving | Owner or event admin | Only the owner |
| Suggested from | | 40 points and 2 jobs done | 120 points and 4 jobs done |
| Do the own job | Yes | Yes | Yes |
| Start before the planned time | No, ask an admin | Yes, in the own game | Yes, in the own games |
| Correct a result later | Only the own last one, for 10 minutes | Own results of the day | All results of the own games, that day |
| News without waiting for an OK | No | Yes | Yes |
| Give free jobs to approved volunteers, swap people | No | No | Yes, in the own games |
| First to be told when a place is silent | No | No | Yes, before the event admins |
| Approve new people, draws, entries, settings, private details | No | No | No |

---

### Edge Cases

- Two admins approve at the same moment: the first counts, the second reads who has the job.
- A phone without internet gives no jobs. Giving a job needs the server, and the page says so.
- The person with the job does not come: after 10 minutes an admin is offered the reserves, and gives the job with one tap.
- Work done offline by the first person before the job moved to somebody else still counts, for the record too.
- The event moves to another day: jobs, their holders and the records move with it.
- A game is deleted: its jobs end. What was done stays in the record under the name of the game.
- Jobs that were given before this feature: each becomes a job. If two people already have the same one, both keep it as places 1 and 2, and
  the page shows it.
- A person is under 18: they can have jobs and points. "Senior" and "team leader" are not suggested for them.
- Two cards of one person are joined: the records are joined, the higher level stays.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A job MUST have a kind, a game or the whole event, a half day or all days, and at most one person. The server MUST guarantee it
  also when two requests come together.
- **FR-002**: Jobs of scorers, match starters and judges MUST name a game. News, stage list and website help MAY be for the whole event.
- **FR-003**: More people for the same work MUST be an own decision: "Add one more person". The default is one.
- **FR-004**: Moving a job to another person MUST be one step, with no moment in which both or nobody has the right.
- **FR-005**: Asking for a job MUST give no rights and MUST NOT reserve it.
- **FR-006**: "Taken" MUST be shown without the name of the person, except to staff.
- **FR-007**: Rights MUST still come only from roles with a place and an end (decision 0014). A level alone MUST give no right.
- **FR-008**: Points MUST come only from work recorded by the site and from "Thank you". Nobody can type a number.
- **FR-009**: Each piece of work MUST count once, for the person who did it, and MUST stop counting when it is undone.
- **FR-010**: Nobody MUST lose points for missing, being late or saying no.
- **FR-011**: The record MUST stay when a job, a game or an event is deleted, and with "Start fresh" (decision 0018).
- **FR-012**: The record MUST hold no names of other people and no private details.
- **FR-013**: Points, records and levels MUST be seen only by the person, the owner, organizers and the event admins of that event. There is no public
  ranking.
- **FR-014**: Event admins MUST have a record of their event, but no points, because they hand out jobs and thanks.
- **FR-015**: Every job given, moved or taken back, every thanks and every level MUST be in the history.
- **FR-016**: The site MUST say "volunteer", never "helper", and "journalist" for the person who writes news, in both languages.

### Key Entities

- **Job**: kind, event, game, half day, number or name of the place, person, given by.
- **Record entry**: person, event name and dates, title, game, half day, numbers of the work, points, ended how.
- **Point**: person, record entry, kind of work, what it was for, when.
- **Level**: person, level, given by, when.

## Success Criteria *(mandatory)*

- **SC-001**: In 50 attempts by two admins at the same moment, no job ever has two people.
- **SC-002**: A request is answered with a job in under 10 seconds.
- **SC-003**: After the event, the owner has the list of all volunteers with jobs and points in under one minute.
- **SC-004**: The sum of points equals a hand count for one made-up practice day.
- **SC-005**: After "Start fresh", every record is still there.

## Assumptions

- About 10 to 25 volunteers. The rewards themselves are decided and given by the owner outside of the site.
- Until places have a record of their own (spec 047), "Table 3" is a name for people. The right covers the whole game.

## Out of scope

- Money, gifts or certificates printed by the site, a public ranking, exact working hours, and location of people.
