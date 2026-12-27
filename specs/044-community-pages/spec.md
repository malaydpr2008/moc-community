# Feature Specification: The community's own pages

**Feature Branch**: not started

**Created**: 2026-12-22

**Status**: Plan only, as the owner asked. Nothing here is built. Pictures were drawn on 2026-12-23 and were approved the same day:
the upper rows on the [design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Input**: Owner request of 2026-12-22: "we can start planning future pages like home and others but do not implement pages yet."

**Related**: Layout [015](../015-community-site-layout/spec.md), news [013](../013-news-feed-and-sharing/spec.md), gallery [014](../014-gallery/spec.md), public site around the event [038](../038-public-site-redesign/spec.md)

## What exists today

- The first page is the current event. This stays so until the event is over.
- Without a current event, the first page shows the community's name, the next event, the latest winners and past events. It is correct but plain, and few visitors have seen it.
- "About" shows the name, the text and the contact from the site settings. The text is empty on the live site.
- News and gallery are specified but not built. "Find people" works for members only.

## The pages

| Page | What a visitor finds | Needs |
|---|---|---|
| **Home** | See below | News and gallery make it full; it works without them |
| **About** | Who the community is, its history, its villages, who helps, how to reach them | Texts and photos from the owner |
| **Events** | The next event large, then past events by year with their winners | Exists; gets the new look |
| **News** | Announcements, newest first; important ones pinned | Spec 013 |
| **Gallery** | Albums of each event. Photos of children stay for members only | Spec 014 |
| **Winners** | All champions by year and game | Exists; gets the new look |
| **Members** | What members get, and the button to become one. Members find each other here | Exists for members; new for visitors |
| **Me** | My entries, times, medals and family on one page | Exists; to be simplified |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Home between two events (Priority: P1)

When no event is current, the first page belongs to the community.

**Why this priority**: From 4 January 2027 there may be no current event, and this page is then what everybody sees.

**Independent Test**: On a test copy, end the current event and open the site on a phone.

**Acceptance Scenarios**:

1. **Given** no current event, **When** the site is opened, **Then** the first block shows the community's name, its cover photo and "Become a member", in the same look as the event's first block.
2. **Given** a next event, **When** the page opens, **Then** its date comes right after the first block.
3. **Given** an event has just ended, **When** the page opens, **Then** its winners and photos come first for 30 days.
4. **Given** no news or no photos, **When** the page opens, **Then** that part is left out.
5. **Given** a current event, **When** the site is opened, **Then** the event is the first page, as today.

---

### User Story 2 - Know the community (Priority: P2)

**Why this priority**: People who come through a shared link want to know who is behind it.

**Independent Test**: Ask someone from outside, after one minute on "About", who the community is and how to reach it.

**Acceptance Scenarios**:

1. **Given** the page, **When** it opens, **Then** it shows the story, the villages and the contact, each only if it is filled in.
2. **Given** helpers are named, **When** a visitor sees them, **Then** a phone number appears only if that person agreed.

---

### User Story 3 - A reason to become a member (Priority: P2)

**Why this priority**: The owner wants everyone to become a member.

**Independent Test**: Open "Members" signed out and become a member from there.

**Acceptance Scenarios**:

1. **Given** a visitor, **When** they open "Members", **Then** they see what members get and one button, not an empty page or a refusal.
2. **Given** a member, **When** they open it, **Then** they find other members who chose to be shown.

### Edge Cases

- The site has no cover photo or no text yet.
- Two events follow each other within days.
- Hindi names are longer than the English ones.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The current event MUST stay the first page while it is current.
- **FR-002**: The bottom bar MUST keep at most five places. Between events these are Home, Events, News, Members and Me. News appears only when there is news. Which place makes room when Results is there too: changed by FR-005 of [079](../079-event-pages/spec.md).
- **FR-003**: All pages MUST use the first block, lists and buttons that the event pages have.
- **FR-004**: A part without content MUST NOT be shown.
- **FR-005**: Texts, photos and names of helpers MUST be managed in the site settings, in English and Hindi, and never be written in the code.
- **FR-006**: The privacy rules of the constitution MUST hold on every page. Photos are for members only unless an Editor opens the album.
- **FR-007**: The owner MUST see and approve pictures of Home, About and Members, for phone and computer, before they are built.

### Key Entities

- **Site settings**: gain a story text, a list of villages and a list of helpers with their consent.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Three of four new visitors can say after 10 seconds whose website it is and what comes next.
- **SC-002**: Every page's main content is visible within 2.5 seconds on an ordinary phone connection.
- **SC-003**: From any page, becoming a member is at most two taps away.

## Order

1. Before the event: nothing. The site stays as it is, and changes stop on 30 December.
2. Right after the event: Home between events, because it is needed first. Winners and past events get the new look with it.
3. Then About and Members, once the texts are there.
4. Then News (013) and Gallery (014).

## Open questions for the owner

1. Which texts and photos can you give for "About": history, villages, helpers?
2. Should photos of the event be for members only, or for everyone?
3. Who may write news besides you?

## Assumptions

- The site keeps calling itself a "Digital Event Simulation & Management Platform". (Since 2026-12-27 "Media and Broadcasting": [decision log](../../docs/14-decision-log.md), 2026-12-27, 25.)
- One main event a year, with smaller gatherings between.

## Out of scope

- Collecting money, a shop, chat between members.
