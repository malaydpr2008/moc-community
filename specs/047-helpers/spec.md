# Feature Specification: Helpers, allowed at once and for one place

**Feature Branch**: `feat/spec-047-helpers`

**Created**: 2026-12-22

**Status**: Draft, waits for the owner's yes. Pictures: row "Helpers" on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Input**: Owner, 2026-12-22: "in case of helpers, you should then provide me to allow helper quickly with desired control
quickly … if i can provide helpers then I'll do live scoring for other games too otherwise we simply paste results. helpers can
post images and create news too when we allow."

Owner, 2026-12-22 (second message): "If i truct somebody then i can also give them right to make it live but only if i trust."

**Related**: [The idea](../../docs/13-running-an-event-alone.md), decision
[0014](../../docs/adr/0014-helpers-are-roles-with-a-place-and-an-end.md). Replaces story 3 of
[spec 042](../042-live-schedule-and-controllers/spec.md).

**Changed on 2026-12-23** by [spec 055](../055-volunteer-jobs-and-record/spec.md): "helper" in this spec means a volunteer. A right to
score is for one match and one person, and ends with the result, not in the evening.

## What exists today

- Roles for an event, a game or a team, given on a staff page. No role for one place, and none that ends by itself.
- A person must have signed in once before a role can be given.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Name, then Allow (Priority: P1)

From a place, the organizer taps "Add a helper", taps a name and taps Allow. Everything else is filled in.

**Why this priority**: Getting help must be faster than doing the work.

**Independent Test**: Give the control of a court to a member, with a stopwatch, and check their phone.

**Acceptance Scenarios**:

1. **Given** a place, **When** "Add a helper" is opened, **Then** the place, "enter results" and "until this evening" are chosen
   already, and people who helped before and are free now are offered first.
2. **Given** a name, **When** Allow is tapped, **Then** the helper's open page changes to their place within 10 seconds, without
   signing in again.
3. **Given** a person found by search, **When** "Make a helper" is chosen, **Then** the same choices appear with the person
   filled in and the place to choose.
4. **Given** a wrong choice, **When** Undo is tapped, **Then** the right is gone at once.

---

### User Story 2 - Scan and help (Priority: P1)

The organizer shows a code. The person beside them scans it, signs in and sees the place.

**Why this priority**: On the day, helpers are found in the hall, and typing a name takes too long.

**Independent Test**: Make a helper from a person who has never opened the site.

**Acceptance Scenarios**:

1. **Given** a code on the organizer's phone, **When** it is scanned, **Then** the page says in plain words which place it is,
   what the helper will do, and until when. It asks for one sign-in.
2. **Given** a new person, **When** they have signed in, **Then** they give only their name if it is missing, and the place opens.
3. **Given** a code that was used, or is older than 10 minutes, **When** it is scanned, **Then** it says so and offers to ask the
   organizer.
4. **Given** the organizer has no internet, **When** they want to show a code, **Then** the site says that this needs internet.

---

### User Story 3 - People who ask (Priority: P1)

Now a spec of its own: [051](../051-volunteers-and-duty/spec.md), stories 1 and 2. A printed card at a place leads to the same request.

---

### User Story 4 - The helper's own page (Priority: P1)

**Why this priority**: A helper without training must do the right thing in the first minute.

**Independent Test**: Three people who do not know the site each handle two matches without a question.

**Acceptance Scenarios**:

1. **Given** a helper, **When** they open the site, **Then** they see their place, the match now, one large button, and what comes
   next. No menu of other staff tools appears.
2. **Given** trouble, **When** they tap "Ask the organizer to come", **Then** the organizer sees it under "Needs you" with the
   place.
3. **Given** a helper who must leave, **When** they tap "Give my place to someone", **Then** the next person scans and the
   organizer says yes. Until then the first helper stays responsible.
4. **Given** no internet, **When** the helper works on, **Then** everything is kept and sent later, and the page says so.

---

### User Story 5 - Live points where there is a helper (Priority: P1)

**Why this priority**: The owner wants live scores wherever somebody can count.

**Independent Test**: Count one set of volleyball live, stop in the middle, and enter only the winner.

**Acceptance Scenarios**:

1. **Given** a place with a helper who may score live, **When** a match in sets starts, **Then** they can choose "Live score" and tap
   the side that wins each point. Others see it.
2. **Given** a game without points, such as chess, **When** the match starts, **Then** only the result is offered.
3. **Given** the helper stops counting, **When** the match ends, **Then** the winner can still be entered by the helper or the
   organizer. The points so far stay, marked "not complete".
4. **Given** no point for 3 minutes, **When** others look, **Then** they see the time of the last point, not a score that
   seems current.
5. **Given** a place without a helper, **When** a match is played, **Then** the site shows "live" without points, and nothing looks
   as if it were missing.

---

### User Story 6 - Photos and news from helpers (Priority: P2)

**Why this priority**: It fills the news without work for the organizer, but matches come first.

**Independent Test**: Send three photos from a helper's phone, post one, change one, refuse one.

**Acceptance Scenarios**:

1. **Given** a helper with this right, **When** they take a photo, **Then** the place and match are filled in, and words are optional.
2. **Given** "wait for my OK", **When** a photo arrives, **Then** nobody but the organizer and the sender sees it before it is posted.
3. **Given** the organizer trusts this helper, **When** they tick "without asking me", **Then** later posts appear at once, and can
   be taken down with one tap.
4. **Given** a photo is taken down, **When** its address is opened, **Then** it is not served any more.

---

### User Story 7 - See and stop helpers (Priority: P1)

**Why this priority**: Whoever gives rights must see them and be able to end them.

**Independent Test**: Stop a helper while their phone is offline, and check what happens to their waiting results.

**Acceptance Scenarios**:

1. **Given** helpers, **When** the organizer opens the list, **Then** each shows the place, what they may do, until when, and when
   they were last active. Places without a helper are listed too.
2. **Given** a helper, **When** the organizer stops them, **Then** their next change is refused with a clear message, and the place
   goes back to the organizer.
3. **Given** the set time has come, **When** a match is still running, **Then** the helper may finish this match, at most 60
   minutes more.
4. **Given** results entered in time on a phone without internet, **When** they arrive up to 12 hours later, **Then** they count.
5. **Given** results entered after the end, or after the helper was stopped, **When** they arrive, **Then** they are kept aside, and
   the organizer can take or drop each.

---

### User Story 8 - Trusted people may make a match live (Priority: P1)

**Why this priority**: Every match needs a start. Trusted eyes in the hall take this off the organizer completely.

**Independent Test**: Trust one person, let them start two matches, try a result, then stop the trust.

**Acceptance Scenarios**:

1. **Given** a person in search, in the team or in a report, **When** the organizer taps "Trust: may make matches live", **Then** it holds for this
   event, until the end of the day. Nobody has it by default, also not approved volunteers.
2. **Given** a trusted person, **When** they tap "It is being played now", **Then** the match is live at once, at any place, without asking.
3. **Given** a match made live like this, **When** the organizer looks at the last changes, **Then** it says who did it, with Undo and "Stop trust".
4. **Given** a trusted person, **When** they try to enter a result, move a time or change a draw, **Then** the server refuses.
5. **Given** "Stop", **When** it is tapped, **Then** the next start of this person becomes a normal report again.

### Edge Cases

- Two volunteers at one place, for two different matches (spec 055): each acts in their own. For live points and balls one phone holds the match, and the other can take over.
- A helper plays in a match at their own place: allowed, with a note in the history.
- A helper is given a second place: both are shown, with a switch at the top.
- A phone with a wrong clock: a change that seems to come from the future, or from before the right was given, is kept aside.
- Children as helpers: the helper page shows names of players only.
- The organizer loses their phone: they sign in on another one. A second organizer can be named beforehand.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A helper right MUST consist of what (only make live, results, live score, judge marks, photos and news), where (place, game or event)
  and until when.
- **FR-002**: Giving a right from a place MUST take at most 2 taps after opening, with sensible choices filled in.
- **FR-003**: Search MUST show results while typing, find names in both scripts, villages, permanent numbers and mobile numbers, and
  answer within half a second for 3,000 people.
- **FR-004**: Only organizers and admins MAY give, change or end rights, and only for their own event. A leader MAY do so with approved
  people in their area (spec 051). A helper right MUST NOT allow giving rights.
- **FR-005**: A code shown by an organizer MUST work once, for 10 minutes. A printed card MUST only create a request.
- **FR-006**: Every right MUST end by itself: this evening by default, at the latest with the event.
- **FR-007**: The server MUST check place, game and end time for each single change.
- **FR-008**: A helper MUST NOT receive phone numbers, emails, addresses, birth dates, ages, father's or husband's names or
  districts, in pages, server replies or offline copies. Tests MUST prove it.
- **FR-009**: When a right ends, saved copies that need it MUST leave the phone. Changes that wait to be sent MUST stay.
- **FR-010**: The history MUST show who gave which right to whom, and every change with the helper's name.
- **FR-011**: "Last active" MUST come from the work itself and MUST NOT follow a person's location.
- **FR-012**: Helpers MUST have an account of their own. Shared accounts are not offered.
- **FR-013**: A change made on the phone while the right was valid MUST count when it arrives within 12 hours.
- **FR-014**: Any other change from an ended right MUST be kept aside for the organizer, never dropped and never applied silently.
- **FR-015**: Live scoring MUST be a choice for each match, and MUST be possible to leave at any time without blocking the result.
- **FR-016**: Photos MUST be made smaller on the phone, lose their location data, wait on the phone when offline, and be for members
  only unless an organizer or editor opens them.
- **FR-017**: Everyone who sees a photo MUST be able to ask for it to be taken down. The request MUST hide nothing by itself, and
  MUST show under "Needs you".
- **FR-018**: "Only make live" MUST be given by an organizer to a named person. It MUST NOT come from a code, a card or "Approve all".

### Key Entities

- **Helper right**: person, what, where, until, given by, waits for OK or not, ended when and by whom.
- **Helper code**: place, what, until, made by, valid until, used by.
- **Request to help**: person, place, answer.
- **Change kept aside**: what, from whom, made when, arrived when, taken or dropped.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A known helper is allowed within 5 seconds, measured from the place's card.
- **SC-002**: A person who has never used the site sees their place within 60 seconds of scanning, including the sign-in.
- **SC-003**: 3 of 3 untrained people enter two results correctly without help.
- **SC-004**: A stopped helper cannot change anything 5 seconds later on a phone with internet.
- **SC-005**: The private details of FR-008 appear in none of the replies that a helper's phone gets.

## Assumptions

- Helpers have a phone with internet at least at the start, and a Google account or an email address.
- 5 to 10 helpers for each day.

## Out of scope

- Working times, shifts planned beforehand, and any payment or reward for helpers.
- Chat between helpers.
