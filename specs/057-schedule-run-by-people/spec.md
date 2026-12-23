# Feature Specification: A schedule that people run, and a page to find any match

**Feature Branch**: `feat/spec-057-schedule-by-people`

**Created**: 2026-12-23

**Status**: Built on 2026-12-23 (T001 to T013), after the owner approved the pictures. Open: real phones, "Result later" for races,
and one question to the owner (a final on all phones)

**Input**: Owner, 2026-12-23: "We want a schedule page what is efficient to search through events and games by various categories quickly and
find our match quickly … there should be no rigid schedules and we rely on our event admins for all works … matches will go through this
lifecycle of upcoming -> live -> scoring -> results and finished … if we accidently marked a match finished then we should press the same
button to undo followed by warning … it send me alert for approval and i personally investigate … put this info visible in small letters to
every event admin … event admins can also put a 30 min or 15 min before alert". Later the same day: "allow event admins to reopen finished game but
we need to know who reopened game just as who marked it finished in a very small tiny line". And: "should scorer is allowed to mark match as finished . I think
we should allow and record who scored and marked finished … clicking finish will not work without an authentic finish score".

**Related**: Decision [0020](../../docs/adr/0020-people-run-the-schedule.md), [workflow of the day](../../docs/15-schedule-workflow.md).
Changes [046](../046-quick-control/spec.md), [048](../048-alerts/spec.md), [051](../051-volunteers-and-duty/spec.md),
[052](../052-one-line-for-each-game/spec.md), [056](../056-bell-and-rights/spec.md). Keeps
[041](../041-schedule-without-clashes/spec.md) as a help before the event.

## What existed before

- The schedule page shows one day by time, with one search field. It has no filter for state, game or group, and shows only
  matches that have a place in the schedule.
- Control starts and finishes matches. A knockout match cannot be finished without a winner.
- Undo works for the person who tapped and for every event admin, with no time limit, unless the next match has begun or points were counted.
- Only the owner sees who did what, on the page "Event admins".
- Point by point, Finish appears only when somebody has won, and the server refuses anything else. Scores typed as sets are not checked against
  the rules: 15–9 is accepted in a game to 21. In cricket the scorer can finish early.
- The site alerts followers 10 minutes before the planned time by itself, and alerts admins about late and long matches.
- "Get ready" calls the scorer. Players and followers hear nothing from it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Find a match quickly (Priority: P1)

One page lists all matches, races and stage programs. A search field and a few filters bring anybody to their match.

**Why this priority**: "When do I play" is the question of a thousand people.

**Independent Test**: Give five people a name, a game and a village in an event with 300 matches, and measure the time to the right match.

**Acceptance Scenarios**:

1. **Given** the page, **When** it opens during the event, **Then** Live comes first, then Upcoming in order, then Finished with the newest first.
2. **Given** All, Live, Upcoming and Finished, **When** one is tapped, **Then** only these are shown. Each says how many there are.
3. **Given** the search field, **When** a name, village, team, game or group is typed in either script, **Then** results come while typing, across all days.
4. **Given** the filters game, group and day, **When** several are chosen, **Then** all of them count together, and one tap clears them.
5. **Given** a signed-in player, **When** "My matches" is tapped, **Then** their matches and those of their teams are shown.
6. **Given** a match without a planned time or place, **When** it is searched, **Then** it is found too, with "time not known yet".
7. **Given** chosen filters, **When** the link is shared or Back is used, **Then** the same list is there again.
8. **Given** nothing fits, **When** the list is empty, **Then** it says which filter to take away.
9. **Given** no internet, **When** the page was opened before, **Then** search and filters still work, with the time of the last news.

---

### User Story 2 - The way of a match (Priority: P1)

A match goes from Upcoming to Live, Scoring, Results and Finished. Only people move it.

**Why this priority**: Everything else builds on these states.

**Independent Test**: Take one match with a scorer and one without through all states, and look at a second phone.

**Acceptance Scenarios**:

1. **Given** an upcoming match, **When** its planned time passes, **Then** nothing happens by itself. It stays "Upcoming" for everyone, and nobody gets an alert.
2. **Given** a live match, **When** the first point is counted, **Then** Control says "Scoring". Visitors see it under Live with its points.
3. **Given** the score is final, **When** nobody has tapped yet, **Then** it is in "Results" and not finished. Nobody has to check it.
4. **Given** "Results", **When** the scorer taps "Finish", **Then** it is finished at once and the winner goes on. An event admin can tap it too.
5. **Given** any order in the plan, **When** an event admin starts another match first, **Then** this is allowed without a question.
6. **Given** the score is not final, **When** the scorer looks at "Finish", **Then** it does not work, and the screen says what is missing.
7. **Given** a score is typed instead of counted, **When** it cannot be the end of this game, for example 15–9 in a game to 21 or one set of three, **Then** it is
   refused with the reason, for the scorer and for event admins.
8. **Given** a scorer finished the match, **When** an event admin looks at it, **Then** the tiny line says "Scored and finished by …", or both names if
   two people did it.
9. **Given** a match ends early, **When** the scorer says that one side stopped or did not come, **Then** the other side wins. For any other reason an
   event admin chooses the winner and gives the reason.

---

### User Story 3 - Finish a missed match (Priority: P1)

**Why this priority**: Nobody can be everywhere, and the list must still be right in the evening.

**Independent Test**: Finish three upcoming matches: with a score, with only a winner, and without any result. Add the third result later.

**Acceptance Scenarios**:

1. **Given** an upcoming match, **When** an event admin taps "Finish", **Then** they choose the winner, enter a score, or choose "Result later".
2. **Given** "Result later", **When** it is saved, **Then** the match is finished, and visitors read "Finished", without a winner. Event admins see "No score yet"
   and "Add the result".
3. **Given** such a knockout match, **When** the next round is shown, **Then** it says which result it waits for.
4. **Given** results are missing, **When** an event admin opens Control, **Then** one quiet line says how many, and leads to them.
5. **Given** a missing result, **When** it is added at any later time, **Then** the winner goes on.
6. **Given** a missed match, **When** it is finished, **Then** no "is live" alert goes out, only the result.

---

### User Story 4 - Open a finished match again (Priority: P1)

**Why this priority**: A wrong tap must have a way back, and nobody may misuse it.

**Independent Test**: Finish a match wrongly as one event admin, open it again as another, and finish it with the right winner.

**Acceptance Scenarios**:

1. **Given** a finished match, **When** any event admin taps the same button, now "Open again", **Then** a warning says what this takes back: the result, the
   winner's place in the next round, and that their name will be seen.
2. **Given** Yes, **When** the match was live before, **Then** it is live again with its points and scorer. If it was never started, it is upcoming.
3. **Given** it is open again, **When** another event admin looks at it, **Then** the tiny line says "Opened again by …" with the time.
4. **Given** the winner's next match has begun, **When** somebody wants to open the match, **Then** the site names that next match and changes nothing.
5. **Given** a match was opened again, **When** the owner looks at the steps of the event, **Then** it stands there with both names: who finished and who opened.
6. **Given** a scorer or another volunteer, **When** the match is finished, **Then** they cannot open it again and are told to ask an event admin.
7. **Given** a match was opened by mistake, **When** somebody finishes it again, **Then** all these steps stay in the list.

---

### User Story 5 - Everyone sees who did it (Priority: P1)

**Why this priority**: The owner relies on trust, and names keep it honest.

**Independent Test**: Let three admins move one match, and compare the list with what they did. Open the same match as volunteer and as visitor.

**Acceptance Scenarios**:

1. **Given** a match in Control, **When** an event admin looks at it, **Then** one tiny line says who made the last step and when, for example "Opened again by …".
2. **Given** these letters, **When** they are tapped, **Then** all steps are listed: starts soon, start, scorer, result, finish, opened again,
   moved times and places.
3. **Given** a step was made without internet, **When** it arrives, **Then** the list shows when it was made and when it arrived.
4. **Given** a volunteer, member or visitor, **When** they open the match, **Then** no such name is there, also not in the answer of the server.
5. **Given** the owner opens a name in this list, **When** they decide so, **Then** they can take the person out of the event admins from there.
6. **Given** a person was taken out, **When** the list is opened later, **Then** their steps are still there.

---

### User Story 6 - "Starts soon" (Priority: P1)

**Why this priority**: This is how people are brought to the right court at the right time.

**Independent Test**: Announce a match for 15 minutes with a player, a follower, another member and a visitor, then change it to 30.

**Acceptance Scenarios**:

1. **Given** an upcoming match, **When** an event admin taps "Starts soon" and 30 or 15 minutes, **Then** every member sees it in the bell, with
   game, sides, place and "about 11:20".
2. **Given** this tap, **When** phones have alerts on, **Then** those of the players, their followers, people who chose this match and its scorer ring once.
3. **Given** no scorer, **When** it is tapped, **Then** volunteers for scoring are asked, as "Get ready" does today.
4. **Given** several announced matches, **When** a member opens the bell, **Then** they stand together under "Starting soon", own ones first.
5. **Given** a match becomes live, finished or put aside, **When** the bell is opened, **Then** the line is gone.
6. **Given** the time passed and nobody started the match, **When** the bell is opened, **Then** the line says "starting any moment", and is gone
   30 minutes after the announced time.
7. **Given** a wrong tap, **When** Undo is tapped within 10 seconds, **Then** no phone rings.
8. **Given** a new time, **When** it is announced again, **Then** it replaces the old line. Phones ring again only if the time changed.

### Edge Cases

- Two admins finish the same match with different winners: the two results stand side by side, as today.
- A phone without internet finishes a match that somebody else finished: the later one is told, nothing is overwritten.
- A match is opened again without internet: it opens for others when the phone is online. If the next match began meanwhile, it stays finished and the
  person is told.
- Two admins open the same match: it opens once, and the second one is told who did it.
- Winners were posted already: the warning says so, and opening the match takes the post back to "waits".
- Races and stage programs: the same states and buttons. "Result later" leaves the places open.
- Two people with the same name in the search: village and game stand beside each name.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The site MUST NOT start, finish, move or announce a match because of the time.
- **FR-002**: The page MUST list every match, race and performance of the event, also those without time or place.
- **FR-003**: Filters MUST be state, day, game, group and "My matches", and MUST work together with the search.
- **FR-004**: Search MUST find names in both scripts, villages, teams, games, groups, rounds and places.
- **FR-005**: Times from the plan MUST be shown as "about".
- **FR-006**: The filter Live MUST contain Live, Scoring and Results. Staff pages MUST name the exact step.
- **FR-007**: Scoring and Results MUST follow from the points and MUST NOT need a tap. Finished MUST need a tap by a person, and
  the scorer of the match MUST be able to do it without a check by anybody.
- **FR-008**: Finish MUST be possible from every step before it, with a winner, a score or "Result later".
  "Result later" and a winner without a score are for event admins, and only while no points were counted.
- **FR-021**: The score screen and the server MUST both refuse to finish with a score that is not final under the rules set for this game. This holds for
  counted points, typed sets and innings, and also for what arrives from the offline queue.
- **FR-022**: Where the rules cannot say that play is over (goals or points until the time is up), Finish MUST show score and winner and ask once.
  A level score MUST NOT finish a knockout match.
- **FR-023**: The scorer and the person who finished MUST be stored separately.
- **FR-009**: A match with "Result later" MUST NOT count in tables, statistics or winners until the result is there.
- **FR-010**: Adding a missing result MUST be possible for event admins at any time while they have their rights, and for the owner always.
- **FR-011**: Every event admin of the event and the owner MUST be able to open a finished match again and to change its winner, without anybody's yes. The
  server MUST refuse everybody else, and everyone once the winner's next match has begun.
- **FR-012**: Opening again MUST ask once and name what is taken back.
- **FR-013**: Start, finish, opening again and every changed result MUST be stored with person and time. The last step MUST stand on the match in one
  tiny line.
- **FR-014**: The steps of a match with names MUST be readable for event admins of this event and for the owner only.
- **FR-015**: Steps MUST NOT be changed or deleted by anyone. An undo is a step of its own.
- **FR-016**: "Starts soon" MUST replace "Get ready". One tap does both.
- **FR-017**: The alert 10 minutes before the planned time MUST be removed, and so MUST the alerts to phones about late and long matches.
- **FR-018**: Control MAY show quietly how long a match has been live. It MUST NOT ring, count as "Needs you" or ask anyone.
- **FR-019**: Start, finish, "Result later", undo and "Starts soon" MUST work without internet. "Starts soon" MUST NOT be sent when it arrives after the
  announced time.
- **FR-020**: Nothing on the public page MAY show private details, also not in the answer of the server.

### Key Entities

- **Match**: state (upcoming, live, finished), result missing or not. Scoring and Results follow from its points.
- **Step**: match, what, by whom, made at, arrived at, undone or not.
- **Announcement**: match, starts about, by whom.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Four of five people find a given match among 300 within 10 seconds on a phone.
- **SC-002**: A missed match is finished in at most 3 taps with a winner, and 2 taps with "Result later".
- **SC-003**: A match finished by mistake is open again in 2 taps, and the line names who did it.
- **SC-004**: For every match of the practice day, the list names who started, finished and reopened it.
- **SC-005**: On the practice day, no alert leaves the site that no person caused.
- **SC-006**: The list of 300 matches reacts to a filter within half a second on a cheap phone.

## Open question for the owner

1. May "Starts soon" of a large match, such as a final, ring on all phones? *Proposed: yes, but only you can choose it.*

## Assumptions

- "Site members" means everybody who is signed in. Visitors see announced matches on the schedule page.
- "Events" in the search means the programs and games of the main event. Other events are not public.
- "Kick out" means taking somebody out of the event admins. Their membership and account stay ([0018](../../docs/adr/0018-signed-up-members-are-never-deleted.md)).
- The buttons "Not here", "Running late" and breaks stay as they are. People tap them.

## Out of scope

- A forecast for every match, a line that calls players by itself, and questions to silent places.
- Points or a rating for event admins.
