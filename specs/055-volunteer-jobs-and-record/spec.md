# Feature Specification: Volunteer controls, scoring jobs and the owner's record

**Feature Branch**: `feat/spec-055-volunteer-jobs`

**Created**: 2026-12-23, refined the same day after the owner's answer

**Status**: Draft. The rules come from the owner. Open points are listed at the end.

**Input**: Owner, 2026-12-23: "volunteers alone is sufficient name. people can ask to volunteer for jobs like scoring, journalist
and our admins can approve the task. once a job is alloted to a person should not be given to other … we'll provide them bigger
responsibilities and more control if they perform well."

Owner, 2026-12-23 (second message): "these activity track belong to myself only, our volunteers cant see it. we'll provide no rewards but
only activity points and keep a brief record … these records must survive deletions. there are permanent controls for volunteers and
temporary controls like scoring. lets keep journalism out of temporary jobs … only scoring is temporary job for now limited to a
particular game till its not done. it goes away once result confirmed … when two admins give jobs to two people nearly same time and
they both got assigned and we get stuck there."

**Related**: decision [0019](../../docs/adr/0019-volunteer-jobs-levels-and-record.md), volunteers
[051](../051-volunteers-and-duty/spec.md), event admins [054](../054-event-admins/spec.md), quick control
[046](../046-quick-control/spec.md).

## The idea in short

| | Scoring job (temporary) | Permanent control |
|---|---|---|
| For | One match | A kind of work, such as journalist |
| How many people | Exactly one | As many as needed, so there is no conflict |
| Begins | When it is given | When it is given |
| Ends | By itself, when the result is confirmed | When somebody takes it back |
| Example | "Score court 2, semi-final" | "May write news of this event" |

Whoever does well gets more permanent controls. There are no ranks or levels: a control says exactly what a person may do.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One match, one scorer, also when two admins tap together (Priority: P1)

**Why this priority**: Two scorers for one match enter two results, and nobody knows who should stop.

**Independent Test**: Two event admins give the same match to two people at the same moment, 50 times. Every time exactly one person has
it, and both admins see the same name.

**Acceptance Scenarios**:

1. **Given** a match without a scorer, **When** admins A and B give it to Ravi and Sita at the same moment, **Then** the one that reaches the server
   first counts. Only that volunteer gets an alert. The other one never hears of it, so nobody has to be sent away.
2. **Given** B was second, **When** the answer comes, **Then** B reads "Ravi has this match. A gave it just now", with three buttons: "Keep Ravi",
   "Give it to Sita instead" and "Another match for Sita". The third offers the next match without a scorer.
3. **Given** "Give it to Sita instead", **When** it is tapped, **Then** Ravi's right ends and Sita's begins in one step. Both are told.
4. **Given** both admins move the same match at the same moment, **When** the second arrives, **Then** it changes nothing, because the scorer is not the
   one B saw any more. B sees the new name and decides again.
5. **Given** A and B give the same person two matches at overlapping times, **When** the second arrives, **Then** the site says so and asks once.
6. **Given** the list is open on an admin's phone, **When** somebody else gives a match, **Then** the name appears there within 10 seconds.

---

### User Story 2 - A scoring job from beginning to end (Priority: P1)

**Why this priority**: It is the only temporary job, and most of the work on the event days.

**Independent Test**: Give a match, score it on a phone, confirm the result, and try to change it afterwards.

**Acceptance Scenarios**:

1. **Given** a volunteer approved for scoring, **When** they have no match, **Then** they can change nothing. They see matches without a scorer and can
   tap "I can score this".
2. **Given** such a request, **When** an admin taps it, **Then** the match is given with one tap. A request reserves nothing. When several people ask,
   story 5 applies.
3. **Given** a match was given, **When** the volunteer opens the site, **Then** they see this match, its place and time, and one large button. They can start it,
   score it live or enter only who won.
4. **Given** the end of the match, **When** they tap "Confirm result", **Then** the result counts, the job is gone and they are thanked. They have a few
   seconds to undo. After that only admins correct it.
5. **Given** a confirmed result, **When** another match at the same place has no scorer, **Then** the admins see the same person proposed for it first.
6. **Given** a table with many matches, **When** an admin chooses "The next matches here too", **Then** the person gets up to five free matches there. Each one is a
   job of its own and ends with its own result.
7. **Given** a volunteer who cannot stay, **When** they tap "I cannot do this", **Then** the match is free again, with the points so far.

---

### User Story 3 - Permanent controls (Priority: P1)

**Why this priority**: Journalists and others work all day. Giving them a new job each time would only make work.

**Independent Test**: Give and take each control, and try every other action with it.

**Acceptance Scenarios**:

1. **Given** an approved volunteer, **When** a control is switched on for them, **Then** it holds until it is switched off, for the whole event.
2. **Given** a control, **When** two admins switch it on at the same moment, **Then** it is on once, and nothing goes wrong.
3. **Given** controls that an event admin gave, **When** the event is over, **Then** they end with the rights of the event admins. Controls that the
   owner gave stay for the next event, until the owner takes them back.
4. **Given** a control in the column "Only the owner", **When** an event admin tries to give it, **Then** the site refuses.

| Control | What it allows | Who gives it |
|---|---|---|
| Journalist | Write news and add photos. An admin approves each | Owner, event admins |
| Match starter | Start matches | Owner, event admins |
| Stage list | Keep the order and "now on stage" up to date | Owner, event admins |
| Website help | Nothing on the site. The person shows people how to use it | Owner, event admins |
| Trusted journalist | News appears without waiting for an OK | Only the owner |
| Team leader (after the event) | Give matches to approved scorers | Only the owner |

---

### User Story 4 - The owner's record (Priority: P1)

**Why this priority**: What is not kept on 2 and 3 January cannot be found out later.

**Independent Test**: Score a match, then delete the match, the game and the event, take the volunteer out of the team and start fresh. After each step the
owner still sees the line.

**Acceptance Scenarios**:

1. **Given** work was done, **When** the owner opens "Volunteer record", **Then** each person has one line: name, matches scored, matches started, news,
   performances, points and last active. A tap shows the short list of what they did and when.
2. **Given** an event admin, an organizer or a volunteer, **When** they open the page or its address, **Then** the site refuses. Nothing in other pages, in
   replies of the server or in saved copies on a phone shows points or that a record exists for a person.
3. **Given** any deletion on the site, **When** it is done, **Then** the record stays, with the names of event and game as they were.
4. **Given** the practice event, **When** somebody works in it, **Then** nothing is added.
5. **Given** the owner wants it outside of the site, **When** they tap "Save as sheet", **Then** they get one sheet with all lines.

Points, counted by the site. Nobody can type them:

| Work | Points |
|---|---|
| Started a match | 1 |
| Confirmed the result of a match | 2 |
| Scored the whole match live and confirmed it | 5 instead of 2 |
| A performance kept up to date | 1 |
| News that was posted | 3 |

---

### User Story 5 - Several volunteers ask for the same match (Priority: P1)

**Why this priority**: Popular matches will have many requests. The admins should get one question, not one for each person.

**Independent Test**: Three made-up people ask for the same match within a minute. Count the alerts of two admins, give the match, and look at all pages.

**Acceptance Scenarios**:

1. **Given** Ravi asked for a match, **When** Sita opens it, **Then** she reads "Somebody already asked. You can ask too, or choose a free match", without a
   name. Matches nobody asked for stand first.
2. **Given** both asked, **When** an admin opens Control, **Then** the main page shows only a number on the button "Scorers". The page behind it shows
   the match once, with how many people want it.
3. **Given** the match is opened, **When** the page appears, **Then** both names stand there with "Approve" beside each. Who is free at that time
   stands first, then who asked first. The page says when somebody plays or scores elsewhere at that time, and when somebody is under 18.
4. **Given** an admin taps "Approve" beside Ravi, **When** it is saved, **Then** the card is gone for all admins. An admin who still has it open and taps Sita gets
   the answer of story 1.
5. **Given** Ravi has the match, **When** Sita opens the site, **Then** she reads "Somebody else scores this match. These are still free", with one tap to ask for
   another. She gets this quietly on the page, without an alert.
6. **Given** Ravi gives the match back, **When** the admins look, **Then** Sita stands first, because she asked before.
7. **Given** nobody answers and the match begins soon, **When** its time comes, **Then** nothing is given by itself. The admins score it
   themselves or give it to somebody on the page "Scorers".
8. **Given** somebody only volunteered for scoring and nobody answered yet, **When** they open the volunteer page, **Then** they can choose matches at once.
   The match an admin gives them approves them for scoring; other tasks they offered keep waiting.

---

### User Story 6 - An admin takes over a silent match (Priority: P1)

Owner, 2026-12-23: "our admins should also be able to take job in case someone take job and do not do scoring."

**Why this priority**: A volunteer who took a match and does nothing must not stop it.

**Independent Test**: Give a match, do nothing as the volunteer, take it over as an event admin, then let the volunteer's phone send a point.

**Acceptance Scenarios**:

1. **Given** a match somebody has, **When** an event admin, an organizer or the owner opens it, **Then** they can always tap "I score it myself", "Give it to somebody
   else" or "Take it back". No waiting time and no yes from the volunteer is needed.
2. **Given** a match was not started 10 minutes after its time, or was started and nothing was heard for longer than such a match usually takes, **When** this
   happens, **Then** it stands under "Needs you" with the name of the scorer and these buttons.
3. **Given** "I score it myself", **When** it is tapped, **Then** the admin has the match with the points so far, and the volunteer reads "An admin scores this match now.
   Thank you". No blame, no warning.
4. **Given** two admins tap "I score it myself" at the same moment, **When** the second arrives, **Then** they read who has it, as in story 1.
5. **Given** the volunteer's phone sends points or a result after that, **When** they arrive, **Then** what was counted before the change is kept. What was
   tapped after it is not counted, and the volunteer reads that somebody else scores this match now.
6. **Given** a match was taken over, **When** the owner opens the record, **Then** the volunteer has no points for it, and the line says "taken over".

### Edge Cases

**Getting stuck**

- The scorer does not come or their phone is dead: from 10 minutes after the planned start the match stands under "Needs you" with "Give it to somebody
  else". The answer of the first person is not needed.
- An admin enters the result although a volunteer has the match: this is always allowed. The job ends, and the volunteer reads "The result is
  entered".
- Two different results for one match, one of them later from a phone without internet: the first confirmed one stays public. The admins see both side
  by side and choose. Nothing is lost, and nothing is replaced silently.
- The match was moved to Sita: Ravi's right ends in that moment. Every save goes to the server at once
  ([0022](../../docs/adr/0022-online-only.md)), so nothing is on its way. What an older version of the app on Ravi's phone still sends is not
  counted, and Ravi is told so. A result in it is kept beside for the admins. (Until 2026-12-28 points from before the move were taken over.)
- An admin undoes a confirmed result: the match is open again and goes back to the same person, if nobody else has it.
- An admin loses the connection while giving a match: the page asks the server who has it before it says "given".
- Two people with the same scoring task from before this feature: these tasks for a half day end when it goes live, and matches are given anew. Nobody has
  to sort out old doubles.

**Other**

- Two people volunteer for scoring in general, not for a match: that is no clash. Both can be approved, and each gets matches of their own.
- A person asks for many matches: at most three requests can wait at a time. When one is given, their requests for the same time end.
- The match is cancelled or its draw is made again: the job ends without a result and is not counted as a failure.
- The match is moved to another time or place: the job stays, and the volunteer is told.
- A game without matches, such as a race: the job is for the result list of one group.
- Judges of the stage: several people mark the same performance on purpose. They are named as today and are not a scoring job.
- Scorers named by the owner on the page "People and roles" keep their role for the whole game. They are staff, not volunteers with a job.
- Giving a match needs internet. Scoring it does not.
- Two cards of one person are joined: their records are joined.

## Requirements *(mandatory)*

### Functional Requirements

**Scoring jobs**

- **FR-001**: A match MUST have at most one volunteer as scorer. The database MUST guarantee it, not only the page.
- **FR-002**: The first request that reaches the server MUST win. The second MUST get the name of the scorer and a way to go on, never only an error.
- **FR-003**: No volunteer MUST be told of a job before the server has saved it.
- **FR-004**: Moving a match MUST name the scorer the admin saw, and MUST change nothing if that has changed meanwhile.
- **FR-005**: The right MUST be for this one match only: start, score, confirm. It MUST end with the confirmed result, whoever enters it.
- **FR-006**: Asking for a match MUST give no right and MUST NOT reserve it.
- **FR-017**: Requests for one match MUST be one entry on the page "Scorers", however many people ask. The main page of Control MUST show only a number
  for them. Nobody MUST be able to take a match without an admin.
- **FR-018**: Event admins, organizers and the owner MUST be able to take a match from its scorer at any time, for themselves or for another person.
- **FR-007**: Results that disagree MUST be shown to the admins together. None MUST be dropped.

**Controls**

- **FR-008**: Each control MUST be switched on by itself and MUST open only what its row says.
- **FR-009**: Every right MUST come from the one list of roles (decision 0014). Controls and jobs MUST be checked by the server at each change.
- **FR-010**: Controls given by an event admin MUST end with the event. Only the owner MAY give one that stays.

**Record**

- **FR-011**: Points and records MUST be visible to site admins only: on pages, in server replies, in sheets, in alerts and in offline copies. Tests MUST
  prove it for every other role.
- **FR-012**: The record MUST survive the deletion of matches, games, entries, events and roles, leaving the team, and "Start fresh". The
  database MUST refuse to delete a person who has a record.
- **FR-013**: One piece of work MUST count once, for the person who did it, and MUST not count while it is undone.
- **FR-014**: The record MUST be brief: what, when, event, game and points. It MUST hold no names of players, no phone numbers and no location.
- **FR-015**: The site MUST NOT promise or mention rewards.
- **FR-016**: The site MUST say "volunteer", never "helper", and "journalist" for the person who writes news, in both languages.

### Key Entities

- **Scoring job**: match, person, given by, given when.
- **Control**: person, what, event or lasting, given by.
- **Record line**: person, work, event name, game name, when, points, undone or not.

## Success Criteria *(mandatory)*

- **SC-001**: In 50 attempts by two admins at the same moment, no match ever has two scorers and no volunteer gets a wrong alert.
- **SC-002**: The second admin is done within two taps after the clash.
- **SC-003**: A match is given in under 5 seconds from its card.
- **SC-004**: After each kind of deletion on the site, the number of record lines is the same as before.
- **SC-005**: The points of one made-up practice day equal a hand count.

## Assumptions

- "A particular game till it is done" means one match, because a result is confirmed for a match. A whole game can have a hundred. Confirmed by the owner on 2026-12-23.
- The owner is the only site admin (decision 0016). Another site admin would see the record too.
- Only people approved as volunteers have a record. The work of event admins and site admins is not counted (decision 137).
- The volunteer page does not mention the record (the owner, 2026-12-23).

## Open points for the owner

- The numbers of points, and who gives which control.

## Out of scope

- Rewards, certificates, rankings, levels, working hours, and other temporary jobs than scoring.
