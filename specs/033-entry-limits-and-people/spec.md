# Feature Specification: Cultural fee, one combined entry limit, one record per person, safe bulk import

**Feature Branch**: `feat/spec-033-entry-limits-and-people`

**Created**: 2026-12-22

**Status**: Built on the feature branch, not yet released. [tasks.md](tasks.md) lists what is built and what is not

**Replaced in part**: FR-002 to FR-006 are replaced by decision [0002](../../docs/adr/0002-invoices-only-no-payment-tracking.md) and [spec 034](../034-invoices-only/spec.md), once that is built.

**Input**: Owner request of 2026-12-22: "cultural events are not free and charge 100 rs per person. we can allow receipt upload or provide invoice to be paid at event venue. any person can participate one cultural event together with 2 games or three cultural events if no games. I am not sure how to track these event duplications and multiple entries and prevent people to enter in many events. we need to come up with some concrete plan for that. check how cultural event and fun game sheet import export looks like. We'll soon import all participants in bulk."

**Related**: [gaps.md](gaps.md) shows what the site does today, with test results. This spec replaces three rules in spec 032: FR-009 (cultural events are free), FR-013 (cultural events have no limit) and the choice of a single payment method for the event.

## Clarifications

### Session 2026-12-22

- Q: Are cultural events free? → A: No. 100 rupees per person.
- Q: How can the fee be paid? → A: Either way: upload a payment receipt, or take the invoice and pay at the venue.
- Q: How many events may one person enter? → A: Up to 2 games with 1 cultural event, or up to 3 cultural events with no games.

- Q: May a person enter 1 game and 2 cultural events? → A: Yes. So the rule is a total: at most 3 together, of which at most 2 are main games.
- Q: Where do people send money before they upload a receipt? → A: Mostly by WhatsApp transfer to the coordinators, which is not the site's concern. The site takes no money and only keeps records.
- Q: Should Singing and Dance accept groups of three or more, at 100 rupees for each person? → A: Yes.

## The rule

| Main games entered | Cultural events allowed |
|---|---|
| 0 | Up to 3 |
| 1 | Up to 2 |
| 2 | Up to 1 |
| 3 or more | Not allowed |

- Fun games (tug of war, musical chairs, lemon race, jalebi race) never count.
- Several groups of one game count once. Solo and Duet in Singing are one cultural event, and one fee of 100 rupees.
- A duet counts for both partners, and a team entry counts for every player.
- Sign-ups waiting for staff count too. Withdrawn and refused entries do not.

## The plan for repeat people

The limit only works if all entries of one person are under one record. The plan has five steps:

1. **One record per person.** Every entry, from the form, staff or a sheet, belongs to a person's record. Duet partners and team players get a record too, not just a typed name.
2. **Compare on every entry.** The site compares name, father's or husband's name, village and phone, and allows for Hindi or English writing and small spelling differences.

   | Result | When | What happens |
   |---|---|---|
   | Same person | Same name and phone; or same name, father's name and village, with nothing that disagrees | Uses the existing record |
   | Maybe the same | Similar name with the same phone, or with the same father's name or village; or the same name with too few details | Staff decide: **Same person** or **Different people** |
   | Different people | Clearly different names on one phone (a family), or the same name with a different father's name | Kept separate |

3. **Staff decide once.** The answer is remembered, so the same pair is not asked about again.
4. **Check the total everywhere.** The combined rule runs wherever an entry can be made. Undecided pairs are counted together as a warning, so a different spelling can't hide extra entries.
5. **Clean before printing.** Staff clear the "Maybe the same" and "Over the limit" lists before the final lists go out on 26 or 27 December.

The site never joins doubtful people and never chooses which entry to remove. Staff do that after asking the person.

## Release order

| Release | Contents | Needed by |
|---|---|---|
| A | Stories 1 to 4: fee and payment, combined limit, one record per person, safe import | Before the first bulk import |
| B | Story 5: lists by person and the check before printing | Before the final lists on 26 or 27 December |

Entries close on 23 December (poetry on 25 December), probably before Release A is live. Both settings that need no new code were made on the live site on 22 December: the 100 rupee fee on each cultural event, and a cultural limit of 3. The site can't yet refuse 2 games with 2 or 3 cultural events; Story 5 finds those people afterwards.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Pay for cultural events, either way (Priority: P1)

A person who enters a cultural event sees the 100 rupee fee, then chooses to upload a receipt or to pay at the venue with the invoice.

**Why this priority**: The site now says cultural events are free. Everyone who signs up until this changes is told the wrong amount.

**Independent Test**: Enter two games and one cultural event on a phone. Check that the total is 300 rupees and that both payment choices work.

**Acceptance Scenarios**:

1. **Given** a person picks two main games and one cultural event, **When** they reach the total, **Then** it shows 300 rupees, line by line.
2. **Given** a sent sign-up, **When** the person chooses "Pay at the venue", **Then** they get the invoice with the amount due.
3. **Given** a sent sign-up, **When** the person chooses "I have paid" and uploads a receipt, **Then** the invoice says the receipt is waiting to be checked, and changes to paid only after staff approve it.
4. **Given** a receipt is refused, **When** the person opens the invoice, **Then** it shows the reason and the amount due, and both choices are available again.
5. **Given** a duet, **When** both partners are entered, **Then** each owes 100 rupees.
6. **Given** a person entered while the event was free, **When** the fee is set, **Then** the invoice shows it as due and staff see that person in a list to inform.
7. **Given** cash was already taken for an invoice, **When** someone uploads a receipt for the same entries, **Then** the site refuses it and says the fee is already paid.

---

### User Story 2 - One combined limit, checked everywhere (Priority: P1)

The organizer sets the allowed combinations once. Every way of making an entry follows them.

**Why this priority**: The site has two separate limits today and can't express the owner's rule.

**Independent Test**: Try each row of the rule table through the public form, a staff entry, a duet, a team, an approval, an offline walk-in and a sheet. The result must be the same each time.

**Acceptance Scenarios**:

1. **Given** no entries, **When** a person picks 2 games and 1 cultural event, or 3 cultural events, **Then** the form accepts it.
2. **Given** 2 games and 1 cultural event picked, **When** the person picks a second cultural event, **Then** the form explains the rule in plain words before anything is sent.
3. **Given** a person with 3 cultural events, **When** staff add a game, **Then** the site refuses and shows that person's current entries.
4. **Given** a person at the limit, **When** someone else names them as a duet partner or team player, **Then** that entry goes to staff with the reason.
5. **Given** any number of entries, **When** a person joins a fun game, **Then** the limit does not stop them.
6. **Given** an over-limit entry, **When** an Organizer allows it with a reason, **Then** it is saved with who, when and why. Other staff can't allow it.
7. **Given** a visitor who is not signed in and matches someone at the limit, **When** they send the form, **Then** the entry waits for staff, and the page does not reveal the other record's entries.
8. **Given** a walk-in saved offline that turns out to be over the limit, **When** it syncs, **Then** it is kept and shown to staff for a decision, never dropped.

---

### User Story 3 - One record per person (Priority: P1)

Staff see possible repeat people side by side and settle each pair with one tap.

**Why this priority**: The same woman written as "Asha", "Aasha" and "आशा" becomes three people today, and each gets the full limit.

**Independent Test**: Enter one made-up person under three spellings, and two real namesakes. Join the first three, keep the namesakes apart, and check entries, invoices and limits.

**Acceptance Scenarios**:

1. **Given** two records with a similar name and the same phone, **When** staff open "Maybe the same person", **Then** they see both with their details and entries side by side.
2. **Given** staff choose **Same person**, **When** they confirm, **Then** all entries, partners, teams, payments, receipts and results move to one record, and the old invoice number still opens the joined invoice.
3. **Given** both records are in the same group, **When** they are joined, **Then** one entry remains and no payment is lost.
4. **Given** the joined person is over the limit, **When** the join finishes, **Then** nothing is removed and the person appears in "Over the limit".
5. **Given** staff choose **Different people**, **When** the same pair comes again, **Then** it is not asked again unless the name, phone, father's name or village changes.
6. **Given** a parent and child with different names on one phone, **When** both are entered, **Then** they are not suggested as the same person.
7. **Given** a pair joined by mistake, **When** an Organizer opens its history, **Then** they see what was moved and can separate the records again, as long as neither has a result or a new payment since.
8. **Given** a match already drawn between the two records, **When** staff try to join them, **Then** the site explains the clash and changes nothing.

---

### User Story 4 - Safe bulk import for cultural events and fun games (Priority: P1)

Staff fill one sheet for all games, upload it, and see the result by person before anything is saved.

**Why this priority**: All participants will come in this way within days.

**Independent Test**: Import a made-up sheet with every current game, including repeats, spellings, duets, one team and over-limit people. Then export, upload again and check that nothing changes.

**Acceptance Scenarios**:

1. **Given** the downloaded template, **When** staff open it, **Then** the examples and lists show the real groups of this event for each game, including "Open to all", "Duet" and the women-only fun games.
2. **Given** a Singing row with no format and no partner, **When** it is checked, **Then** it goes to the open solo group. With a partner's name, it goes to Duet.
3. **Given** a duet with the partner's name in the partner column only, **When** it is imported, **Then** both people have records, both owe the fee and both count toward the limit.
4. **Given** the preview, **When** staff look at it, **Then** the rows are grouped by person, with that person's total games, cultural events and fee, including entries already on the site.
5. **Given** a person over the limit, **When** the preview opens, **Then** all their new rows are held back until staff choose which to keep or an Organizer allows them.
6. **Given** a "Maybe the same" person, **When** the preview opens, **Then** staff can decide there, or import the row and leave the pair on the list for later.
7. **Given** a man's row in a women-only game, **When** it is checked, **Then** it is held back until staff correct or confirm it.
8. **Given** held or wrong rows, **When** the rest is imported, **Then** staff can download just those rows with the reason beside each, correct them and upload them again.
9. **Given** the same sheet uploaded twice, or an exported sheet uploaded again, **When** it is imported, **Then** no person or entry is added twice.
10. **Given** an import into a paid game, **When** it finishes, **Then** every person has an invoice with the right amount due. The sheet never marks anyone as paid.
11. **Given** a finished import, **When** an Organizer finds it was the wrong file, **Then** they can undo that import, except for entries that already have a payment, draw or result, which are listed.

---

### User Story 5 - Check by person before printing the final lists (Priority: P2)

Staff open one page that lists each person with all their entries, limit and payment.

**Why this priority**: It is how staff find people who got past the limit before Release A, and how they answer "what am I in?" at the venue.

**Independent Test**: With made-up entries, find an over-limit person, withdraw one entry and see them leave the list.

**Acceptance Scenarios**:

1. **Given** entries from any source, **When** staff open "People", **Then** each person is listed once, with games, cultural events, fun games, amount due and amount paid.
2. **Given** the filters, **When** staff choose "Over the limit", "Maybe the same" or "Fee due", **Then** only those people are shown, with a count.
3. **Given** an over-limit person, **When** staff withdraw an entry, **Then** the count and the amount due change at once. If that entry was paid, staff are told so that they can settle it.
4. **Given** open items on the first two lists, **When** staff print the final lists, **Then** the site says how many are open and lets them continue.
5. **Given** staff download the list by person, **When** they open it, **Then** it has one row per person and is marked "Staff only".

### Edge Cases

- Two brothers with the same father, village and phone, and similar names (Ram and Raman): never joined by themselves; staff decide.
- No phone and no father's name: the same name alone is never enough to join.
- A phone number typed wrongly: name, father's name and village still find the person.
- Two devices add the last allowed entry at the same moment: only one is accepted.
- One person has a signed-in account and an imported record: the account's record is kept.
- Two signed-in accounts look like one person: the site shows the pair but can't join them. Staff ask the person which account to use.
- An event becomes a cultural event, a main game or a fun game after people enter: nobody is removed; the "Over the limit" list is worked out again.
- A person moves from a game to a cultural event in one step: the site checks the result after the move.
- A sheet has more than 2,000 rows: the message asks staff to split it by game, and the limit still counts across the files.
- A duet partner is written differently on their own row: shown as "Maybe the same", not as a third person.

## Requirements *(mandatory)*

### Functional Requirements

**Fee and payment**

- **FR-001**: Each cultural event MUST be able to charge a fee per person, 100 rupees for this event. All public texts, invoices and printed papers MUST show it and MUST NOT say that cultural events are free.
- **FR-002**: The event MUST be able to offer paying at the venue, receipt upload, or both. The choice applies to all paid games and events, not only the cultural ones.
- **FR-003**: The site MUST NOT ask for or show payment details. It invites people who already paid a coordinator to send the screenshot, and keeps it as a record.
- **FR-004**: An uploaded receipt MUST NOT count as paid until staff approve it. The cash counter MUST see a waiting receipt before taking money.
- **FR-005**: One entry MUST NOT be counted as paid twice, by receipt and by cash.
- **FR-006**: When a fee is set on an event that already has entries, those entries MUST become due and staff MUST get a list of the people to inform.

**Combined limit**

- **FR-007**: An organizer MUST be able to set a limit for main games, one for cultural events, and one for both together. An empty limit means no limit.
- **FR-008**: The counting MUST follow "The rule" above.
- **FR-009**: The same check MUST run in the public form, staff entries, approvals, corrections, moves, duets, teams, offline sync and sheet imports, and MUST hold when two entries are made at the same moment.
- **FR-010**: Only an Organizer or Admin MAY allow an over-limit entry. A reason is required and is kept in the history.
- **FR-011**: Refusals MUST state the rule in plain words in both languages. They show the current entries only to staff or to the signed-in person.
- **FR-012**: A changed limit MUST NOT remove or refuse existing entries.

**People**

- **FR-013**: Every duet partner and team player MUST have a person record, whichever way the entry was made. Existing typed-only partners MUST be listed so staff can complete them.
- **FR-014**: New entries MUST be compared with existing people and waiting sign-ups using the table in "The plan for repeat people", including Hindi and English writing of one name.
- **FR-015**: Only "Same person" matches MAY be joined without staff. Everything doubtful MUST wait for a decision, and decisions MUST be remembered.
- **FR-016**: Staff MUST be able to join any two records that don't both have an account. Entries, partners, teams, payments, receipts, invoices, results and history MUST be kept.
- **FR-017**: An Organizer MUST be able to undo a join under the conditions in Story 3.
- **FR-018**: Joining, separating and marking as different MUST be limited to staff who may see private details, and recorded in the history without storing private values.

**Sheets**

- **FR-019**: The template MUST use this event's own games and groups in its examples and lists, and show which groups belong to which game.
- **FR-020**: When the format or group is empty and only one group of the game fits the row, the import MUST choose it. If several fit, it MUST name the choices.
- **FR-021**: The sheet MUST have an optional column for the title or topic of a performance.
- **FR-022**: The preview MUST group rows by person and show totals, repeats, over-limit rows and gender mismatches. These rows MUST NOT be saved without the decision described in Story 4.
- **FR-023**: Held and wrong rows MUST be downloadable with the reason, in a form that can be uploaded again.
- **FR-024**: Repeating an import MUST NOT add anyone twice, and an Organizer MUST be able to undo an import under the conditions in Story 4.
- **FR-025**: The staff sheet MUST include each person's invoice number, so that a corrected name still finds the same person when uploaded again.

**Lists and privacy**

- **FR-026**: Staff MUST have a list by person with the filters in Story 5.
- **FR-027**: Printing the final lists MUST warn about open repeat and over-limit items, without blocking.
- **FR-028**: Phone, father's or husband's name, address, email, age and date of birth MUST NOT appear in public pages, the public sheet, public printouts or refusal messages. Tests MUST prove this for every new screen and file.
- **FR-029**: All new texts MUST be in English and Hindi, and usable on a 360-pixel phone.

### Key Entities

- **Person**: one real human, with or without an account. Owns entries, payments and one invoice per event.
- **Entry limit**: the event's limits for main games, for cultural events, and for both together.
- **Possible repeat**: a pair of people, why they look alike, and the decision: open, same or different.
- **Limit exception**: an over-limit entry that was allowed, by whom and why.
- **Import**: one uploaded sheet, with the people and entries it added and the rows it held back.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Each row of the rule table gives the same result in all the ways of making an entry named in FR-009.
- **SC-002**: In a made-up sheet of 500 rows with 40 planted repeats (spelling, Hindi and English, missing phone), at least 38 are joined or shown to staff, and no two different people are joined without staff.
- **SC-003**: Staff can check and import a clean sheet of 500 rows in under 10 minutes.
- **SC-004**: Uploading the same sheet a second time adds 0 people and 0 entries.
- **SC-005**: Staff settle one possible repeat in under 20 seconds.
- **SC-006**: After an import, the total due equals the number of paid entries counted by hand times 100 rupees, including both partners of each duet.
- **SC-007**: When the final lists are printed, nobody is over the limit without an exception on record.
- **SC-008**: No private detail is found in any public page, file or message.

## Assumptions

- "Games" in the owner's rule means the main games. Fun games stay outside the limit, as decided in spec 032.
- The fee is charged once per person for each cultural event, even if the person sings both solo and in a duet.
- Fun game fees do not change: tug of war is 100 rupees and the races and musical chairs are free.
- People already over the limit keep their entries until staff talk to them.
- The samaj still gives its own paper receipt for cash. The owner checks uploaded receipts.
- Lists arrive as one row per person per game, in Excel. Reading handwritten lists stays outside the site.
- A sheet never marks people as paid. Cash is marked from the cash sheet, as now.

## Out of scope

- Paying online inside the site.
- Checking identity with government numbers. Those columns are still ignored and never stored.
- Joining people across different events by themselves.
