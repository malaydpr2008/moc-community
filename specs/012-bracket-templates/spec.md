# Feature Specification: Bracket templates and placing players

**Feature Branch**: `012-bracket-templates`

**Created**: 2026-12-19

**Status**: In progress (owner, 2026-12-20: "why only part a, why not full 12 ?": all four parts, A and B before the event)

**Input**: owner, 2026-12-19: "we also need to develop tournament bracket templates in which we can place players."

## Why

Today a group's fixtures are made automatically (knockout with BYEs, or a league), or matches are added one by one.
There is no way to choose a bracket shape, place players into slots by hand (a "draw" in front of everyone), have a
group stage before a knockout, or play a 3rd-place match.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Choose a bracket template (Priority: P1)

An Organizer opens an activity group (for example "Carrom — Open", 13 entries) and taps **Make the draw**. They see
the templates that fit: "Knockout (16 places, 3 BYEs)", "Knockout with 3rd place", "League (everyone plays
everyone)", "2 groups, then semi-finals and final", "4 groups, then quarter-finals". Each shows a small picture of its
shape and how many matches it needs.

**Why this priority**: the shape comes first; placing players needs it.

**Independent Test**: with 13 entries, the knockout template offers 16 places and 3 BYEs; the league says 78 matches;
choosing one shows an empty bracket.

**Acceptance Scenarios**:

1. **Given** 5 entries, **When** templates are listed, **Then** a template that needs at least 8 entries is shown
   greyed with the reason.
2. **Given** an activity with "Judges' marks" or "Taking part only", **Then** no bracket is offered (they use the
   performance order, as today).

---

### User Story 2 - Place players by tapping slots (Priority: P1)

The empty bracket shows numbered slots. The Organizer taps a slot and picks a player or team from the list of entries
(search by name, photos shown), or BYE. Placed entries disappear from the list. They can swap two slots, clear a
slot, or tap **Fill the rest**: by seeding (top seeds kept apart) or by **drawing lots** (random, with a short
animation, so it can be shown to the people present). When happy, they tap **Lock the draw**: matches are created,
BYEs advance automatically.

**Why this priority**: this is the owner's request.

**Independent Test**: place 4 players by hand, fill the rest by lots, lock: the first round has the 4 hand-placed
players exactly where placed; BYE winners are already in round 2.

**Acceptance Scenarios**:

1. **Given** a placement in progress, **When** the Organizer closes the page, **Then** the placement is kept as a draft
   (not public).
2. **Given** a locked draw, **When** no match has started, **Then** the Organizer may unlock, change and lock again.
3. **Given** a match has started, **Then** only players in matches not yet played may be swapped, and every change
   is in the history.
4. **Given** "Draw lots", **Then** the random order is saved with the draw (who drew, when), so it can be shown later.

---

### User Story 3 - Groups, then knockout (Priority: P2)

With "2 groups, then semi-finals and final", the Organizer places players into Group A and Group B (by hand, by
seeding or by lots). Each group plays a league; the table updates as scores come in. When the groups are done, the
top 2 of each group go to the semi-finals in the template's order (A1 v B2, B1 v A2), and the Organizer confirms.

**Why this priority**: common format, but knockout and league cover most events.

**Independent Test**: 8 players in 2 groups of 4: 12 group matches; after all scores, the semi-finals show the right
players; a tie on points is broken by the activity's tie rules and shown on the table.

---

### User Story 4 - Make your own template (Priority: P2)

An Admin copies a template and changes it: number of places, a 3rd-place match on or off, how many go through from
each group, and the round names in English and Hindi ("Final / फ़ाइनल", "Semi-final / सेमीफ़ाइनल").

**Why this priority**: nothing fixed in code; the starter templates cover the common shapes.

**Independent Test**: copy "Knockout 8", rename the last round "Grand Final / ग्रैंड फ़ाइनल", use it: the public bracket
shows the new name in both languages.

---

### User Story 5 - Show and share the bracket (Priority: P1)

The public bracket shows the tree on a computer and round-by-round cards on a phone (as today), with players' photos,
winners highlighted, and a **Share** button (a link with a preview image of the bracket). A **Print** view fits the
bracket on one A4 or A3 page for the notice board.

**Independent Test**: share a bracket link to WhatsApp: the preview image shows the event, the group and the bracket;
the print view of a 16-place bracket fits one A3 page.

### Edge Cases

- An entry withdraws after the lock: the Organizer marks a walkover; the other side advances.
- More entries than places: templates that are too small are not offered.
- Doubles and teams: slots hold teams; the list shows team names with members.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Bracket templates MUST be data: kind (knockout, league, groups then knockout), places or "fits any
  number", 3rd-place match, groups and how many go through, crossover order, round names (en, hi).
- **FR-002**: Starter templates MUST be loaded as data and be copyable; they MUST be editable only by Admins; a
  template in use MUST not change running draws (the draw keeps a copy).
- **FR-003**: A draw MUST support manual placement, swap, clear, BYE, "fill by seeding" (current seed order rules)
  and "draw lots" (random, recorded), as a draft until locked.
- **FR-004**: Locking MUST create the matches with their links (winner goes to which match and side) and advance
  BYEs, reusing today's match model and auto-advance.
- **FR-005**: Group stages MUST use today's league standings and tie rules per activity; moving to the knockout MUST
  need the Organizer's confirmation.
- **FR-006**: Changes after the lock MUST be limited to unplayed matches and written to the history.
- **FR-007**: Public bracket: desktop tree, phone round cards, share link with preview image, print view.
- **FR-008**: Today's automatic "generate fixtures" MUST stay available as "Fill all by seeding and lock" for speed.

### Key Entities

- **BracketTemplate** (new): name (en, hi), kind, structure (places, rounds, groups, crossovers, round names), active.
- **Draw** (new): the group (`EventCategory`), a copy of the template structure, placements (slot → entry or BYE),
  how filled (hand, seeding, lots + the random order), state (draft, locked), locked by and when.
- **DrawGroup** (new, for groups-then-knockout): name ("Group A"), its entries; its league table is computed.
- **Match** (exists): gains a link to its Draw and stage (group or knockout).

## Success Criteria *(mandatory)*

- **SC-001**: An Organizer places 16 players and locks the draw on a phone in under 3 minutes.
- **SC-002**: Every starter template produces correct brackets for every allowed number of entries (tests from 2 to
  64).
- **SC-003**: Printing a 32-place bracket fits one A3 page; a 16-place bracket fits one A4 page.

## Assumptions

- Double elimination (losers' bracket) is not in this spec; it can be added later as another template kind.
- Brackets are drawn in the browser (as today, `BracketTreeDesktop`, `BracketTabsMobile`); the preview image is made
  with Next.js `ImageResponse` using the fonts from spec 009.
