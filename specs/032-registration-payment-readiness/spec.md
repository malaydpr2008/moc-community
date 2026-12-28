# Feature Specification: Registration ready for the public, invoices, fun games, pen-and-paper kit, live volleyball

**Feature Branch**: `feat/spec-032-registration-payment-readiness`

**Created**: 2026-12-22

**Status**: Ready to build, see [plan.md](plan.md) and [tasks.md](tasks.md)

**Replaced in part**: FR-005, FR-008, FR-032 and FR-033 are replaced by decision [0002](../../docs/adr/0002-invoices-only-no-payment-tracking.md) and [spec 034](../034-invoices-only/spec.md), once that is built.
The sheets of story 6 are replaced by [spec 081](../081-solid-scoring-and-clear-papers/spec.md) since 2026-12-28.

**Input**: Owner request of 2026-12-22, with the organizers' notices (`notice.txt`, kept outside this repository): print the organizing samaj's name on our documents; offer two ways to pay (paid, with a receipt upload; or unpaid, with an invoice to pay on the event day); add the missing games, some with no joining limit; score volleyball live like cricket; find the management gaps; and harden registration first, because the site opens to the public soon.

**Related**: [gaps.md](gaps.md) lists every gap found, with evidence.

## Clarifications

### Session 2026-12-22

- Q: Is the fee per player or per team in cricket, volleyball and tug of war? → A: 100 rupees for each player. This replaces the per-team answer in spec 031.
- Q: How is the fee paid? → A: In cash at the venue, to the organizing samaj. The site only gives an invoice. This replaces the first request for a "paid, upload your receipt" choice, and the "no cash at the venue" rule in spec 029.
- Q: How should the free fun events be treated? → A: As a separate **fun game** kind, outside the two-game limit and without strict groups.
- Q: What if there is no power or internet? → A: The site must print every document needed to run the whole tournament with pen and paper.
- Taken from the notice, not answered directly: cultural events have no limit per person. An organizer can still set one.

## Release order

| Release | Contents | Needed by |
|---|---|---|
| A | Stories 1 to 5: sign-up with invoice, games and rules, samaj name on documents, safe registration | Before the link is shared with the public |
| B | Story 6: the pen-and-paper kit and marking invoices paid | Before the final lists on 26 or 27 December |
| C | Story 7: live volleyball | Before 2 January 2027, after a practice match |

Release A must not wait for B or C.

## What the notices say

| Kind | Games | Fee | Counts toward the two-game limit |
|---|---|---|---|
| Main game | Cricket, volleyball, badminton, chess, carrom, table tennis | 100 rupees per player per game | Yes |
| Fun game, paid | Tug of war | 100 rupees per player | No |
| Fun game, free | Musical chairs, lemon race, jalebi race | Free | No |
| Cultural | Singing and dance (solo, duet, group), drawing, impromptu speech, mehndi, rangoli, social discussion, poetry evening | Free | No |

The notice names musical chairs and the lemon race as free and outside the limit. It does not mention the jalebi race in that rule; it is treated the same because only the main games and tug of war are charged.

- **Event**: 2 and 3 January 2027. The poetry evening is on 2 January at 7 pm.
- **Men**: chess, carrom, table tennis, badminton, volleyball, cricket, tug of war.
- **Women**: chess, carrom, table tennis, badminton, musical chairs, jalebi race, lemon race.
- **Last date**: 23 December, extended from the 20th. Poetry: 25 December, and only the person's own work.
- **Lists**: the final list comes out on 26 or 27 December. A person missing from it can still ask to be added.
- **Details asked for**: name, father's name, game, village.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Sign up and get an invoice (Priority: P1)

A person opens the event link on a phone, fills in their details, picks their games and sees the total fee. After sending, they get an invoice to show at the samaj's cash counter on the event day. No sign-in is needed.

**Why this priority**: Every participant goes through it, and the counter works from the invoice.

**Independent Test**: On a phone, without signing in, enter two paid games and one free game. Check the total, the invoice and what staff see.

**Acceptance Scenarios**:

1. **Given** two games at 100 rupees and one free game, **When** the person reviews the sign-up, **Then** they see each game with its fee and a total of 200 rupees before sending.
2. **Given** they send it, **When** it is saved, **Then** they get an invoice with a number, the samaj's name, the event, date and place, their name and village, each game and fee, the total, and the words "Not paid. Pay in cash at the venue".
3. **Given** the invoice is printed, **When** cash is taken, **Then** the paper has a counter part for the amount, the samaj's receipt number, the date and a signature.
4. **Given** only free games are chosen, **When** they send, **Then** they get an entry slip that says "Free" and shows nothing to pay.
5. **Given** a captain signs up a team of 11 in a 100-rupee game, **When** they open the team invoice, **Then** it lists the 11 players at 100 rupees each and a total of 1,100 rupees.
6. **Given** a person joins one more paid game later, **When** they open the same invoice, **Then** it keeps its number and shows the new game and total.
7. **Given** the sign-up is waiting for staff, **When** the invoice is opened, **Then** it says "Waiting for approval" at the top.

---

### User Story 2 - Every game in the notice can be joined under the right rules (Priority: P1)

Organizers add the missing games once, as a main game, a fun game or a cultural event, with the right fee and last date. People see all of them on one form, and the form applies the rules.

**Why this priority**: Volleyball, tug of war, the fun races and most cultural events cannot be joined today.

**Independent Test**: Set up the full list from the notice on a test event. Enter one man in two main games plus tug of war, then try a third main game.

**Acceptance Scenarios**:

1. **Given** a person in two main games, **When** they add tug of war, musical chairs or a race, **Then** it is accepted.
2. **Given** a person in two main games, **When** they add a third, **Then** the form says plainly that two is the limit and which games count.
3. **Given** a fun game, **When** any number of people join, **Then** nobody is told it is full, and they are not asked to choose an age group.
4. **Given** a team game, **When** one person signs up without a team, **Then** they join that game's list of players looking for a team, and no team of one is created.
5. **Given** a captain with a team, **When** they sign up, **Then** they give a team name and the players' names, and staff receive it as one team, with a fee of 100 rupees for each player.
6. **Given** a game that has no group to join, **When** an organizer tries to open registration, **Then** the site names that game and asks them to add a group or hide it.
7. **Given** the poetry evening, **When** someone signs up, **Then** they must confirm that the work is their own, and its last date is 25 December.

---

### User Story 3 - The samaj's name on every document (Priority: P1)

An organizer types the organizing samaj's name in Hindi and English once. It appears at the top of every invoice, list and score sheet for that event. For this event the Hindi name is **बृहद भट्टमेवाड़ा ब्राह्मण समाज डूंगरपुर बांसवाड़ा** and the English name is **Brihad Bhatt Mewada Brahmin Samaj, Dungarpur–Banswara**.

**Why this priority**: People need to trust a document that asks for money, and no printed document carries the name today.

**Independent Test**: Enter the name, open every printable document in Hindi, English and both, and check the heading.

**Acceptance Scenarios**:

1. **Given** the name is entered, **When** any document is printed, **Then** the name is at the top in the chosen language, with the logo if there is one.
2. **Given** only the Hindi name is entered, **When** an English document is printed, **Then** the Hindi name is shown and the space is not left empty.
3. **Given** the event has no organizer name, **When** a document is printed, **Then** the site's own name is used.

---

### User Story 4 - Nobody is lost, doubled or stuck (Priority: P1)

Hundreds of people sign up in a few days on slow phones and shared connections. Everyone who sees "done" is really on the list, nobody appears twice, and staff see only the cases that need a decision.

**Why this priority**: The owner is about to share the link widely. A lost sign-up is found too late, on the event day.

**Independent Test**: Send 300 sign-ups in 10 minutes, many from one connection, including double taps, repeats, dropped connections and people already on the list. Compare the list with what was sent.

**Acceptance Scenarios**:

1. **Given** a slow phone, **When** someone taps Send twice or sends again after an error, **Then** there is one sign-up with one number.
2. **Given** 40 people on one connection, **When** they sign up within a few minutes, **Then** none is refused for sending too often.
3. **Given** a group with one place left, **When** two people send at the same moment, **Then** one gets the place and the other is told it is waiting for staff.
4. **Given** a person already on the list, **When** they sign up for one more game, **Then** staff see one case beside the existing person and can join them in one step.
5. **Given** a signed-in member, **When** they sign up themselves, **Then** the entry belongs to their own profile and shows in My Entries.
6. **Given** the connection drops while filling the form, **When** they return on the same phone, **Then** their answers are still there and the page says that sending needs internet.
7. **Given** a person who lost their number, **When** they ask staff, **Then** staff can find them by name and village and give them their invoice again.
8. **Given** automatic form filling puts text in a hidden box, **When** a real person sends the form, **Then** they are never shown a false "done".

---

### User Story 5 - Open, close and add late names safely (Priority: P1)

Before sharing the link, an organizer sees a short list of what is not ready. Registration closes by itself on the last date. After that, a late person can still ask, and only staff can add them.

**Why this priority**: The live event today has the wrong last date, no fees and three events with nothing to join.

**Independent Test**: On a test event with wrong settings, open the check, fix each item, open registration, let the last date pass and send a late request.

**Acceptance Scenarios**:

1. **Given** missing fees, groups, last dates, contacts or organizer name, **When** the organizer opens the check, **Then** each missing item is listed with a button to the right screen.
2. **Given** an opening time that has not come, **When** someone opens the form, **Then** they see when it opens and cannot send.
3. **Given** the last date has passed, **When** someone opens the form, **Then** they can send a **late request**, which never enters the list without staff approval.
4. **Given** the draw for a group is made, **When** a late person is approved, **Then** staff are warned before the person is added.
5. **Given** the last date is 23 December, **When** a person signs up at 11:50 pm on that day, **Then** it is accepted as on time.

---

### User Story 6 - Run the whole tournament on paper (Priority: P2)

Before the event, organizers print one set of papers that covers sign-up, money, matches, judging, stage and winners. If power or internet fails, nothing stops. Later, staff type the results and payments into the site.

**Why this priority**: The owner requires it, and the venue may lose power. It is needed for the final lists, not to open registration.

**Independent Test**: Print the full set for a test event, switch everything off, run one game of each kind and the cash counter on paper, then type it all in.

**Acceptance Scenarios**:

1. **Given** an event with all kinds of games, **When** an organizer opens the print page, **Then** every document in the table under FR-030 can be printed, filled or blank, in Hindi, English or both.
2. **Given** the invoices, **When** staff print them together, **Then** they come sorted by village or game, several to a page.
3. **Given** the cash sheet, **When** the counter takes money, **Then** there is a line for each payer with the amount due and space for the amount taken, receipt number and signature, and a total for each page.
4. **Given** a player known only by name, **When** the fee list and cash sheet are printed, **Then** that player is on them with the amount due.
5. **Given** a paid invoice, **When** staff mark it paid with the samaj's receipt number, **Then** all its games show as paid, the lists agree, and it is recorded who marked it.
6. **Given** a wrong mark, **When** an organizer changes it back, **Then** a reason is required and the earlier mark stays in the history.
7. **Given** a person who already sent money online, **When** staff mark the invoice paid with a note, **Then** the counter does not ask for the fee again.

---

### User Story 7 - Score volleyball live (Priority: P2)

A Scorer taps the team that won each point. The site keeps the score, the serving side and the sets, and people watching see it live.

**Why this priority**: Requested by the owner, and needed on 2 January, not for opening registration.

**Independent Test**: Score a full three-set match on a phone, with the internet off for part of a set, while a second phone watches.

**Acceptance Scenarios**:

1. **Given** a match with sets to 25, **When** the score reaches 25-24, **Then** the set goes on until one side leads by two.
2. **Given** a side wins a point on the other side's serve, **When** the point is tapped, **Then** the serve moves to the side that won it.
3. **Given** one set each, **When** the last set starts, **Then** it is played to 15 with a two-point lead.
4. **Given** a wrong tap, **When** the Scorer taps Undo, **Then** the last point goes away, even if it had ended the set.
5. **Given** no internet for ten points, **When** the phone reconnects, **Then** all ten points arrive once and in order.
6. **Given** a live match, **When** a visitor opens the match page, **Then** they see the sets, the points, who serves and when it was last updated.
7. **Given** one Scorer holds the match, **When** another opens it, **Then** they must choose to take over before they can score.

### Edge Cases

- **Fee changed after an invoice was given**: an unpaid invoice shows the new amount and says that it changed. A paid one never changes.
- **Person leaves a game**: an unpaid game leaves the invoice. For a paid game, staff see that a refund is due; the samaj handles the money.
- **Person moves to another paid game**: the payment moves with them, as it does today.
- **Captain pays for the team, and one player also pays alone**: the player is shown as already paid, and staff see the double payment.
- **A player plays singles and doubles in the same game**: one fee, as today.
- **A partner or player known only by name**: they owe the fee and appear on every money list.
- **Sign-up refused**: its invoice says "Cancelled" and shows nothing to pay.
- **Two people with the same name**: father's name and village decide. The site never joins two people by itself.
- **No phone number**: a child or an older person can be signed up by a relative, with the relative's number.
- **Player still without a team when registration closes**: staff see the list and place them or remove them.
- **Women in a men-only game**: they see that there is no women's group for that game, with the coordinator's contact.
- **Volleyball walkover or a match stopped early**: an organizer can give the win with a reason.
- **Power or server failure on the day**: the printed set is used, and results and payments are typed in later.

## Requirements *(mandatory)*

### Functional Requirements

**Sign-up and invoice**

- **FR-001**: The sign-up MUST show each chosen game's fee and the total before it is sent.
- **FR-002**: Every person with an entry MUST have one invoice per event, with a number that stays the same when games are added or removed. Its contents are in Story 1, scenarios 2 and 3.
- **FR-003**: The invoice MUST say that it is not a receipt, and that the fee is paid in cash to the organizing samaj at the venue. An unpaid entry keeps its place.
- **FR-004**: A team entry MUST also have a team invoice that lists each player's fee, so the captain can pay for everyone. A player MUST never be charged twice because both invoices exist.
- **FR-005**: The invoice MUST open from a private link that cannot be guessed. It shows the entry state, games, amount and payment state. It MUST NOT show phone, age, birth date, father's name or district.
- **FR-006**: The short number alone MUST NOT open the invoice or show any payment state.
- **FR-007**: The person MUST be able to save, print and share the invoice, and MUST be told to keep it before leaving.
- **FR-008**: Each event MUST have a payment setting: **cash at the venue** (the default) or **payment photos** (as in specs 027 to 029). With cash at the venue, nobody is asked to upload a photo. Photos already sent MUST still be available to staff.
- **FR-009**: The fee MUST be charged per player per game, including in pairs and teams: 100 rupees for the main games and tug of war, and zero for the other fun games and cultural events.

**Games, groups and limits**

- **FR-010**: The games list MUST offer ready-made choices for volleyball, tug of war, musical chairs, lemon race, jalebi race, dance, drawing, mehndi, rangoli and discussion, as data that organizers can edit.
- **FR-011**: Each game MUST be a main game, a fun game or a cultural event. A **fun game** never counts toward the two-game limit, has no limit on places, starts with one open group and no age choice, and is recorded with first, second and third place. Its fee starts at zero and can be changed, as for tug of war.
- **FR-012**: The two-game limit MUST count only main games. It MUST be applied the same way in the public form, member joining, staff entry and file import.
- **FR-013**: Cultural events MUST have no limit per person unless an organizer sets one.
- **FR-014**: For team games, the form MUST offer **I have a team** (team name and players) and **Find me a team**. Staff MUST be able to build teams from the second list. Each player's limit and fee MUST still be checked.
- **FR-015**: Groups with no entries MUST be easy to hide from the form in one step, so people see only the groups being played.

**Samaj name**

- **FR-016**: Each event MUST have an organizer name in Hindi and English, used at the top of every printed or saved document, including the invoice and every sheet in the paper kit, with the site's name as the fallback. Since 2026-12-27 it also has a picture of its own and stands above the event's title ([0029](../../docs/adr/0029-the-website-and-the-organization-of-an-event.md)); the logo of the site is used only when an event names nobody.
- **FR-017**: The name MUST be entered on the site and MUST NOT be written in the code.

**Reliability and staff work**

- **FR-018**: One attempt MUST create at most one sign-up, whatever is tapped or sent again. The number shown MUST always belong to a saved sign-up.
- **FR-019**: Limits on places and games MUST hold when people send at the same moment.
- **FR-020**: Protection against abuse MUST NOT block a normal crowd sharing one connection (SC-003), and MUST still stop automated floods.
- **FR-021**: Protection against robots MUST never tell a real person that they are registered when they are not.
- **FR-022**: Name, father's or husband's name, village, and a phone number (their own or a relative's) MUST be required, and the form MUST say why. Gender or age MUST be required only when the chosen group depends on it.
- **FR-023**: A signed-in member signing up themselves MUST be linked to their own profile. Signing up someone else MUST stay possible.
- **FR-024**: Staff MUST see waiting cases with the reason, oldest first, and be able to approve, join to an existing person, or refuse, each in one step. A likely match MUST be shown beside the case.
- **FR-025**: Staff MUST be able to find anyone by name, village, phone or number and give them their private page again. Doing so MUST be recorded.
- **FR-026**: The form MUST keep unsent answers on the phone until they are sent or cleared, and MUST say clearly when internet is needed to send.
- **FR-027**: Existing entries, 169 in the live event on 2026-12-22, MUST be kept. They MUST show the right fee as unpaid once fees are set, and staff MUST be able to print their invoices together.

**Opening and closing**

- **FR-028**: Organizers MUST have a ready-to-open check that covers fees, groups, last dates, contacts and organizer name. Missing groups MUST block opening. Other items only warn.
- **FR-029**: Opening and closing times MUST apply everywhere people can join. A last date MUST include the whole of that day. After closing, the form MUST accept only late requests, which always need staff approval.

**Paper kit and marking paid**

- **FR-030**: Organizers MUST be able to print each of these for the whole event or one game, filled or blank, on A4 paper:

| Area | Document | Today |
|---|---|---|
| Sign-up | Blank sign-up form, and a late request form | Missing |
| Sign-up | Public name list, and check-in list | Exists |
| Money | Invoices, one or many | Missing |
| Money | Cash sheet with page totals, and a day total sheet | Missing |
| Money | Paid and unpaid list | Exists, but leaves out players known only by name |
| Teams | Team sheet with players, captain and signature | Cricket only |
| Matches | Draw and fixtures | Exists |
| Matches | Day schedule by ground and time | Missing |
| Scoring | Cricket, sets, win or lose, and simple score sheets | Exists |
| Scoring | Volleyball sheet with running points, serve, sets and time-outs | Missing |
| Scoring | Fun game sheet for rounds and places | Exists |
| Cultural | Judge marks, and stage calling list | Exists |
| Results | Winners sheet for every game, blank or filled | Missing |

- **FR-031**: Sheets for grounds, judges and the stage MUST NOT show private or payment details. Money lists, check-in lists and filled sign-up forms are for authorized staff only.
- **FR-032**: Organizers, Admins and Member Managers MUST be able to mark one or more invoices paid, with the samaj's receipt number and an optional note. Changing it back MUST need an organizer and a reason. The history MUST keep both.
- **FR-033**: Totals MUST show the amount expected, paid in cash, paid online earlier, and still due, for the event and for each game. Every player who owes a fee MUST be counted, including those known only by name.

**Volleyball**

- **FR-034**: Scorers MUST be able to score point by point with automatic serve, set and match results, Undo, and a set list. The points to win a set, points in the last set, two-point lead and number of sets MUST be settings, starting at 25, 15, yes and best of three.
- **FR-035**: Scoring MUST work without internet, allow one Scorer at a time with a take-over choice, and never lose or repeat a point.
- **FR-036**: The public match page MUST show the live score and refresh by itself.
- **FR-037**: The point-by-point screen MUST be a choice for any game played in sets. Games that don't use it MUST keep today's scoring.

**For everything above**

- **FR-038**: All texts MUST be in Hindi and English, in plain words, and usable on a small phone.
- **FR-039**: Payment details, photos, invoices and contact details MUST never appear on public pages, public lists or public offline copies. Each new screen MUST have a test that proves it.
- **FR-040**: Changes to entries, payments, fees and limits MUST be recorded with who did it and when.

### Key Entities

- **Sign-up**: one person's request to join games, with its number and state.
- **Invoice**: what one person, or one team, owes for the event. It has a number that does not change and a private link. States: waiting for approval, not paid, paid, cancelled.
- **Paid mark**: a record that the samaj received the money, with its receipt number, the staff member and the time.
- **Game settings**: kind (main, fun or cultural), fee, last date and groups.
- **Player looking for a team**: a person who joined a team game alone and has no team yet.
- **Organizer name**: the samaj's name on the event's documents.
- **Volleyball match record**: the ordered list of points, from which sets, serve and result are worked out.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A first-time user completes a sign-up and has the invoice on a phone in under 3 minutes.
- **SC-002**: In a test of 300 sign-ups in 10 minutes, with repeats and dropped connections, every "done" is on the list and there are no doubles.
- **SC-003**: 40 people on one connection can sign up within 5 minutes with none refused.
- **SC-004**: Every game in the notice can be joined, and the fee and limit are right for each one.
- **SC-005**: Every printed document shows the organizer name in Hindi, English and both.
- **SC-006**: Staff handle an ordinary waiting case in under 30 seconds.
- **SC-007**: With power and internet off, one game of each kind and the cash counter run from start to finish on the printed set, with nothing drawn by hand.
- **SC-008**: The expected total equals the sum of all invoices, and the paid total equals the sum of all invoices marked paid.
- **SC-009**: A full volleyball match with 10 points scored offline ends with the same score on the Scorer's phone, the public page and a paper count.
- **SC-010**: No private detail appears on any public page, list or offline copy.

## Assumptions

- The samaj's name is set for this event's documents. The website keeps its own name unless the owner changes it in site settings.
- The invoice is a simple request for payment, not a tax invoice. The samaj holds the cash and gives its own paper receipt. The site has no payment gateway.
- An unpaid person keeps their place. The counter decides whether an unpaid person may play.
- "Last date 23 December" and "can be added after the final list" are both kept: the form closes on time, and later names go to staff as late requests.
- The volleyball settings are common rules for a short event. The coordinator should confirm them.
- Player statistics, rotation order and substitutions in volleyball are not included.
- The site cannot send WhatsApp messages by itself. People and staff share links by hand.

### Needed from the organizers

1. Which groups will be played in each game, and which contacts may be shown publicly.
2. The volleyball rules: number of sets and points.
3. The names of people who already paid online, if any, so they are not asked again.
