# Feature Specification: A public site around the current event

**Feature Branch**: `feat/spec-038-public-redesign`

**Created**: 2026-12-22

**Status**: Built on 2026-12-22. The owner approved the look the same day (FR-018)

**Input**: Owner request of 2026-12-22: "our ui need a full site workout. keep site easy to navigate. right now our current event still display first as card and we have to click it to enter inside page … make current event take all exposure on website … we can maintain this type of cards in some other page … simplify registration page. use professional words."

**Addition by the owner, 2026-12-22**: "we should ask people to signup when register, they can say no thanks and register as guest. those who register with signin should be asked one question in registration as first line. in both languages. is it you or you are registering someone else? if they are them selves then we link that registration to their account, if register for someone else then that another person can still link with its me."

**Second addition by the owner, 2026-12-22**: "we should no longer use 'registration' word and replace it with 'digitization' everywhere on our website … make our intent clear that we are digitizing records for simulation purpose." See `docs/adr/0010`. Where this spec says "registration", the site says "digitization" or "entry".

**Third addition by the owner, 2026-12-22**: the community's name stands in the header instead of the event's; only an event that is not the current one is named under it (this changes story 2, scenario 2). The first block also asks visitors to become a member: Google opens at once, then `/welcome` asks only for a missing name or phone number. The app, WhatsApp and share are one row below. Future pages are planned in [spec 044](../044-community-pages/spec.md).

**Pictures**: [Public site redesign](https://claude.ai/artifact/4aUZcNQzf7M7cB2ms7ZdDJ) (private to the owner)

**Related**: Earlier review in [docs/11](../../docs/11-ui-ux-audit-and-simplification.md). The staff side is [spec 039](../039-organizer-workspace-redesign/spec.md).

## What exists today

Measured on the live site on 22 December 2026, on a phone 360 pixels wide:

| Page | Problem |
|---|---|
| Home | Shows a card of the event. The games, the list and registration are one page further |
| Every event page | The same card with title, share and offline buttons comes first and fills about half of the first screen |
| Event page | Three large boxes come before the first game. "Live Schedule" is offered although nothing is published |
| Registration | 6.5 screens long. 17 games are in one list, with two ways to give the age and three kinds of request at the top |
| Participant list | 14.8 screens. The filters fill a whole screen before the first name |
| Events | One card, the same event again |

Words are mixed: "Sign up", "New registration", "Register / Add Event / Fix Details" and "Add Entry / Register" lead to the same form. "25 Groups" is shown for a game with 4 open groups. Visitors read technical words such as "Sets & Points" and "offline shell support".

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The site opens on the event (Priority: P1)

A visitor opens the site and is inside the current event: what, when, where, and the one thing to do now.

**Why this priority**: Almost everyone comes for this event.

**Independent Test**: Open the site address on a phone. Without going to another page, reach a game, a name and the schedule.

**Acceptance Scenarios**:

1. **Given** a current event, **When** the site is opened, **Then** the event itself is the home page, not a card that leads to it.
2. **Given** the event is before, during or after its dates, **When** the page opens, **Then** the main button fits: Register, What is on now, or Results.
3. **Given** something is empty, for example the schedule, **When** the page opens, **Then** it is not offered.
4. **Given** old and coming events, **When** someone looks for them, **Then** they are on one page "All events" with the cards of today.
5. **Given** a test event that is not published, **When** a visitor uses the site, **Then** they find no trace of it. Staff open it from the workspace, with a clear "Test event" mark.
6. **Given** a link shared earlier, **When** it is opened, **Then** it still works.
7. **Given** no current event, **When** the site is opened, **Then** it shows the community, the next event if known, and the latest results.

---

### User Story 2 - Find anything in two taps (Priority: P1)

**Why this priority**: Many users are not computer people, and every extra step loses some of them.

**Independent Test**: Give five tasks to three people who do not know the site: find a name, a game, the time, the result, the contact.

**Acceptance Scenarios**:

1. **Given** the event, **When** someone uses the bottom bar, **Then** it has at most five clear places: Event, Participants, Schedule, Results, Me.
2. **Given** any page of the event, **When** it opens, **Then** a slim bar shows the event name, and the page's own content starts at once.
3. **Given** the participant list, **When** it opens, **Then** the search and the first names are on the first screen, and filters open with one button.
4. **Given** a person on the list, **When** they are tapped, **Then** all their games, their number and their times are in one place.

---

### User Story 3 - Register in short steps (Priority: P1)

Registration asks one thing at a time, says how far it is, and shows everything once more before sending.

**Why this priority**: It is the longest page of the site, and mistakes here cost staff time later.

**Independent Test**: Register an adult in two games and a child in one, on a 360-pixel phone, in Hindi.

**Acceptance Scenarios**:

1. **Given** the form, **When** it starts, **Then** it has four steps: Participant, Events, Review, Done.
2. **Given** the events step, **When** birth date and gender are known, **Then** only the groups that fit are shown, and the others can be opened with the reason.
3. **Given** a game with one fitting group, **When** it is chosen, **Then** no second choice is needed.
4. **Given** a mistake, **When** "Next" is pressed, **Then** the field is marked at once, not only at the end.
5. **Given** someone who wants to add an event or correct a detail, **When** they open the form, **Then** this is a quiet link, not one of three large buttons.
6. **Given** the page is closed, **When** it is opened again, **Then** the answers are still there.

---

### User Story 4 - Signed-in members register in a few taps (Priority: P1)

A member who has signed in does not type what the site already knows. They choose who plays, choose events and confirm.

**Why this priority**: It is the best reason to sign up. Today only one person on the live list has an account.

**Independent Test**: With a complete profile, register for one event, and then register a linked child.

**Acceptance Scenarios**:

1. **Given** a member with a complete profile, **When** they open registration, **Then** they start at the events step, with their details shown in one line and a way to change them.
2. **Given** linked children, **When** the member registers, **Then** "Me" and each child are choices, and each is filled in.
3. **Given** something is missing in the profile, **When** they register, **Then** only that is asked, and it is saved for next time.
4. **Given** a visitor who is not signed in, **When** they open registration, **Then** they are first asked to sign up or sign in, with its advantages: no typing, approval at once where the rules allow it, and all entries and times in one place. "No thanks, register as a guest" is an equally clear second button and leads straight to the form.
5. **Given** a visitor who has just registered, **When** they see "Done", **Then** they are offered an account, and their entry is linked to it.
6. **Given** a signed-in member, **When** the form opens, **Then** its first line asks "Who are you registering?" with the answers "Myself" and "Someone else", in both languages. Nothing else is asked before it is answered.
7. **Given** the answer "Myself", **When** the registration is sent, **Then** the entry belongs to the member's account.
8. **Given** the answer "Someone else", **When** the registration is sent, **Then** the entry belongs to that person and not to the member's account. That person can connect it to their own account later with "It's me", and "Done" explains this and offers a link to send.
9. **Given** a visitor who signs in from the first question, **When** they come back, **Then** they are at registration again, with their earlier answers.

---

### User Story 5 - One look and one language (Priority: P2)

**Why this priority**: Calm, consistent pages feel trustworthy and are easier to learn.

**Independent Test**: Compare all public pages side by side in both languages, light and dark.

**Acceptance Scenarios**:

1. **Given** any two pages, **When** they are compared, **Then** titles, buttons, cards and spacing follow the same rules, and there is one main button on each screen.
2. **Given** the word list below, **When** texts are searched, **Then** the old words are gone in both languages.

### Words

| Instead of | Use | Hindi |
|---|---|---|
| Sign up, New registration, Add Entry | Register | पंजीकरण करें |
| Register / Add Event / Fix Details | Register; link "Change my registration" | अपना पंजीकरण बदलें |
| Send my sign-up | Submit registration | पंजीकरण जमा करें |
| Groups | Categories | वर्ग |
| Official Participant Sheet & Suggest Edits | Participants; "Report a mistake" | प्रतिभागी; गलती बताएँ |
| Sets & Points, Judge rubric | Left out for visitors | |
| Works as a standalone app with offline shell support | Add this site to your phone | इस साइट को फ़ोन में जोड़ें |

### Edge Cases

- Two events are marked current or run on the same day: the marked one is the home page, and the other has a clear link.
- The event is over: the home page keeps it with the results until the next one is chosen.
- Very long Hindi titles, large letters set on the phone, and slow internet.
- A signed-in scorer opens the site during the event: their work for today is one tap away.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The home page MUST be the current event itself, with its games, participants, schedule and results reachable from there.
- **FR-002**: Cards of events MUST be only on "All events".
- **FR-003**: The current event MUST be the one an Admin has chosen, else as decided today. Events that are not published MUST NOT appear to visitors anywhere.
- **FR-004**: Staff MUST be able to open and try a test event from the workspace. It MUST be marked on every page.
- **FR-005**: The main button MUST follow the phase of the event.
- **FR-006**: Pages and buttons without content MUST NOT be offered.
- **FR-007**: The bottom bar on phones and the menu on computers MUST have the same places, with at most five entries.
- **FR-008**: The large event card MUST be only on the home page.
- **FR-009**: The participant list MUST start with search and names. Filters MUST be behind one button that shows how many are active.
- **FR-010**: Each person MUST have one place with all their games, number and times, without private details.
- **FR-011**: Registration MUST have the steps Participant, Events, Review and Done, and keep answers when the page is closed.
- **FR-012**: The first step MUST ask only for name, father's or husband's name, village, mobile, gender and birth date. Email and district MUST be under "More details", and the reason for the email MUST be explained.
- **FR-013**: The review MUST show the categories, the fee and the limits before sending.
- **FR-014**: The words above MUST be used on all public pages in both languages.
- **FR-015**: Numbers shown to visitors MUST count only open categories with entries or open registration.
- **FR-016**: Every old address MUST lead to the right new place.
- **FR-017**: Touch areas of 48 pixels, text of 16 pixels, contrast and use without a mouse MUST be kept as in the constitution. Pages saved for offline use MUST keep working.
- **FR-018**: The owner MUST see and approve pictures of home, list, registration and schedule for phone and computer before they are built.
- **FR-019**: Signed-in members MUST only be asked for what is not in their profile, and MUST be able to register themselves and their linked children.
- **FR-020**: The advantages of signing in MUST be shown at registration and after it, and MUST NOT stand in the way of registering without an account.
- **FR-021**: The site MUST call itself only a "Digital Event Simulation & Management Platform" and MUST show the event organizer as the one responsible for the event. (Since 2026-12-27 the line is "Media and Broadcasting", and the description names the platform: [decision log](../../docs/14-decision-log.md), 2026-12-27, 25.)
- **FR-022**: Visitors who are not signed in MUST be asked to sign up before the form, and MUST be able to say no with one tap. They MUST NOT be asked again during the same registration.
- **FR-023**: Signed-in members MUST answer "Who are you registering?" before anything else. No answer is chosen for them. Only "Myself" links the entry to their account.
- **FR-024**: An entry made for someone else MUST stay free to be connected with "It's me" by that person, under the rules of decision 0008.

### Key Entities

- No new data. The current event and its phase decide what the site shows.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From opening the site, a game, a name, the schedule and registration are each at most two taps away.
- **SC-002**: The page's own content starts in the upper third of the first phone screen on every event page.
- **SC-003**: No step of registration is longer than two phone screens, except the list of events. An adult registers for two events in under two minutes.
- **SC-004**: Four of five tasks in story 2 are done without help by each of three new users.
- **SC-005**: The main content is visible within 2.5 seconds on an ordinary phone connection.
- **SC-006**: A signed-in member with a complete profile registers for one event in at most four taps.

## Assumptions

- The colors and the logo of the community stay. The look becomes calmer: more white, one strong color, fewer frames.
- Rules, limits and permissions do not change.

## Out of scope

- The staff workspace (spec 039) and the live schedule (spec 042).
- News and gallery (specs 013 and 014).
