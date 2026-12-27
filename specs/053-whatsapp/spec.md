# Feature Specification: WhatsApp channel, group for everybody and volunteers' group

**Feature Branch**: `feat/spec-053-whatsapp`

**Created**: 2026-12-23

**Status**: Approved by the owner on 2026-12-23. Stories 1 to 3 are live. Story 5, the group for everybody and more places for both, is
live since 2026-12-27, PR 116. That one group may be for everybody and for the volunteers is live since the same day, PR 117 ([tasks](tasks.md), T036).
Pictures: row "WhatsApp" on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Input**: Owner, 2026-12-23: "plan a channel for everyone, and a group only for approved volunteers. we should put them on
front page as well as some other strategic places. plan it all well."

Owner, 2026-12-27: "we have our channel link which i want people to click and join during event. another is a group which i want people to
join. we want our audiance to join these groups therefore our website should expose them as well as attract people."

Owner, the same evening: "we need no bounds to who can join group."

**Related**: [ADR 0015](../../docs/adr/0015-whatsapp-channel-and-group.md),
[0030](../../docs/adr/0030-a-whatsapp-group-for-everybody.md) and
[0031](../../docs/adr/0031-one-group-for-everybody-and-the-volunteers.md), volunteers
[051](../051-volunteers-and-duty/spec.md), news [013](../013-news-feed-and-sharing/spec.md), alerts [048](../048-alerts/spec.md)

## The idea

Almost everyone here uses WhatsApp every day, and few open a website every day. So the channel brings people back to the site, and
the site brings people into the channel. In the group for everybody people talk with each other. The volunteers' group is for work: the
organizer and the approved volunteers talk there.

| | Channel | Group for everybody (story 5) | Volunteers' group |
|---|---|---|---|
| For | Everyone | Everyone | Approved volunteers of one event |
| Who writes | Only its admins | Everyone in it | Everyone in it |
| Phone numbers | Followers do not see each other's. An admin sees a follower's number only if it is a saved contact | Everyone in it sees everyone's | Everyone in it sees everyone's |
| Link on the site | Public | Public, beside the words about the numbers | Only for approved people, on their own page |
| Belongs to | The community, it stays after the event | The community | One event, it can be closed after it |

One group may be both. Then all that is said about the group for everybody counts for it, and it leaves nobody out.

## Where the channel and the group for everybody are shown

The question for each place was: does the person want to hear more **at this moment**? The channel opens with one tap. The link into the
group stands only in the large box, because there is room for the words about the numbers.

| Place | How | Why there |
|---|---|---|
| Before the event, first screen | "Follow channel" in the row with "Download app" and "Share", green until it was opened. It takes the place of "WhatsApp" there, which only shared the page | Seen without scrolling, and two WhatsApp signs side by side would confuse |
| Before the event, right after the name search | Large green box with both | People have just looked for a name and want to know when it is their turn |
| During the event, beside "on now" | Green button "Follow us on WhatsApp", straight into the channel. After that it says "WhatsApp" and leads to the page below | Always on the first screen, and it takes no line from the scores |
| During the event, after the second card of the list | Large green box, until both were opened | Whoever scrolls wants more |
| After the event, after the results, and at the end of the front page while there is no event | Large green box | They like the results and want the next ones |
| After an entry is sent | Large green box | The strongest moment: they are in, and wait for news |
| Winners, the news and each post, page of a participant, "Me" | One line with a green button for the channel | They like what they see, or wait for their match |
| Page `/whatsapp` | Large green box and "Tell your family and friends" | One link to pass on, also for the codes on paper |
| Menu, bottom of every public page, "About" | A link to that page | Where people look for contacts |
| Poster to hang up, on the page of the papers | Two codes: the channel's opens WhatsApp itself, the group's opens the page above | Reaches people in the hall who do not know the site. The first works also while the site is away, and the link of a group can change |

**Not shown**: in the Workspace, while scoring, on the sign-in and welcome pages, in the entry form before it is sent, and on
private pages of other people. There it would interrupt.

**Rules against too much**: one large box on a page at most. What was opened on this phone becomes a small line, and on an event day the box
is gone at the next visit once both were opened. Nothing floats above a page, no strip stands above the bar at the bottom, and no window opens
by itself. The site cannot know whether the person really followed, so it says only "You opened the channel".

## Where the volunteers' group is shown

Only on the Volunteer page of a person who is approved, and through the alert "Thank you, you are in the team", which opens that
page. Not on the front page: a link that anybody can copy would let strangers see the volunteers' phone numbers. On the front page the
way into the group is the **Volunteer** button. This is so for a group of their own. Where it is also the group for everybody, its link is
everywhere where that group is shown.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Follow the channel (Priority: P1)

A visitor taps "Follow the channel". WhatsApp opens at the channel. No sign-in is needed.

**Why this priority**: every person in the channel can be reached on the day, also those who never return to the site.

**Independent Test**: Follow from the front page and after an entry, on an Android phone, an iPhone and a computer.

**Acceptance Scenarios**:

1. **Given** no channel link is saved, **When** any page opens, **Then** nothing about the channel is shown.
2. **Given** a link, **When** the front page opens on a 360 px phone, **Then** "Follow channel" is on the first screen.
3. **Given** the channel was opened on this phone, **When** a page with a large box opens, **Then** one small line with "Open again" is there.
4. **Given** "Share" or "Send on WhatsApp", **When** it is tapped, **Then** the page is shared as today. The words "follow" and "send"
   are never mixed.

---

### User Story 2 - Join the volunteers' group (Priority: P1)

An approved volunteer taps "Join the group", reads that phone numbers are seen by the others, and opens WhatsApp. The organizer
lets them in there.

**Why this priority**: 10 to 24 helpers need one place for "where do I go now?".

**Independent Test**: The same address as a visitor, a member, a waiting, a declined, a removed and an approved volunteer: only the
last one gets the link.

**Acceptance Scenarios**:

1. **Given** an approved volunteer, **When** they open their Volunteer page, **Then** the group is the first thing after "you are in the team".
2. **Given** a tap on "Join the group", **When** it is the first time, **Then** the words about phone numbers come first, with "Not now".
3. **Given** a person who waits, was declined or was taken out, **When** any page or answer of the site is searched, **Then** the link is not in it.
4. **Given** a volunteer under 18, **When** they are approved, **Then** they see "The organizer will speak with you and your parents"
   instead of the group.
5. **Given** a volunteer is taken out of the team, **When** it is done, **Then** the organizer is reminded to take them out of the
   WhatsApp group too, because the site cannot do that.
6. **Given** the volunteers use the group for everybody, **When** an approved person of any age opens their Volunteer page, **Then** the group
   is there, without the words that the link is only for the team. Nobody is reminded to take somebody out of it.

---

### User Story 3 - The organizer saves the links (Priority: P1)

**Independent Test**: Paste a right link, a wrong one, and each link into the other's field.

**Acceptance Scenarios**:

1. **Given** a channel link, **When** it is pasted, **Then** the site shows where it appears, with "Try it" and "Change".
2. **Given** a group link in the channel's field, **When** it is saved, **Then** the site refuses and says why.
3. **Given** the group link is changed, **When** a volunteer opens the page, **Then** they get the new one.
4. **Given** many approved volunteers when the link is first saved, **When** it is saved, **Then** they get one alert "The group is open".

---

### User Story 4 - The words for the channel are ready (Priority: P2)

WhatsApp gives no known way for a website to post into a channel by itself. So the site writes the text in both languages, and
the organizer taps "Copy and open WhatsApp" and pastes it. Texts: start of the day, next matches, a result, a news post.

**Why this priority**: an empty channel is worse than none, and one busy person must fill it.

**Independent Test**: Post a result in under 20 seconds.

**Acceptance Scenarios**:

1. **Given** a finished final, **When** the text opens, **Then** names, score and the link to the page are in it.
2. **Given** a photo for members only, **When** the text is made, **Then** neither the photo nor its address is in it: a channel is public.

---

### User Story 5 - Everybody finds the channel and the group, above all during the event (Priority: P1)

Somebody watches the scores on a phone, sees the green button and is in the channel with one tap. Whoever wants to talk with the others opens
the group, and has read before that everyone there sees the number.

**Why this priority**: on the two days many people open the site once, from a link. The channel and the group bring them back.

**Independent Test**: Open the site on an event day on a phone of 360 px, as somebody who was never here.

**Acceptance Scenarios**:

1. **Given** an event day, **When** the site opens, **Then** the button is on the first screen, and as many live matches as before.
2. **Given** the button was used, **When** the page is open again, **Then** it is quiet, and the box says "You opened the channel" and still
   offers the group.
3. **Given** both were opened on this phone, **When** the site opens the next time, **Then** the box is gone from the list.
4. **Given** the group has got a new link, **When** the site opens, **Then** it is offered again, also to those who had opened the old one.
5. **Given** a link into the group, **When** it is seen, **Then** the words about the numbers and about children stand with it.
6. **Given** the link of the volunteers' group, **When** an admin saves it as the group for everybody, **Then** it is saved, together with
   the rest of the form. The other way round too.
7. **Given** the poster on a wall, **When** the site is away, **Then** the code of the channel still opens it.

### Edge Cases

- WhatsApp is not installed: the link opens WhatsApp's own page in the browser.
- No internet: WhatsApp's own app still opens and says so itself. Our button is not blocked.
- The group is full or closed: the organizer changes or removes the link, and the page says "The organizer will write to you".
- Only one of the two public links is saved: the box shows only that one, and its words fit.
- The volunteers' link leaks: the organizer resets it in WhatsApp and pastes the new one. "Approve new members" stops strangers meanwhile.
- The age is not known: the person sees the group, and the organizer sees "Birth date not known" as today.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The channel link MUST be part of the site settings and MAY be public. Only `https://whatsapp.com/channel/…` and
  `https://www.whatsapp.com/channel/…` are accepted. Anything after `?` is cut off.
- **FR-002**: The link of the volunteers' group MUST belong to one event. Only `https://chat.whatsapp.com/…` is accepted.
- **FR-003**: The link of the volunteers' group MUST be sent only to organizers of the event and to its approved volunteers who are not
  under 18, never in a public answer, a list of events, an offline copy or the history. A test MUST prove it. This is so as long as it is
  not also the group for everybody (FR-012).
- **FR-004**: The page MUST say that phone numbers are seen in the group before WhatsApp opens for the first time.
- **FR-005**: At most one large box per page. What was opened on this phone MUST become a line in it.
- **FR-006**: The site MUST NOT claim that somebody follows or has joined, and MUST NOT send names or numbers to WhatsApp.
- **FR-007**: Links MUST open in a new window without telling WhatsApp which page the person came from.
- **FR-008**: All words MUST be in English and Hindi. "Follow" is for the channel, "Join" for the group, "Send" for sharing.
- **FR-009**: Texts for the channel MUST hold only what is public on the site.
- **FR-010**: The contact number in the site settings stays as it is: shown at the bottom and on "About" if it is filled in, nowhere else.
- **FR-011**: The link of the group for everybody MUST be part of the site settings and MAY be public. The same links as in FR-002 are accepted.
- **FR-012**: One group MAY be for everybody and for the volunteers. The site settings and the Volunteers page MUST take the same link, in any
  order. The site MUST NOT leave anybody out of such a group. A test MUST prove it.
- **FR-013**: A link into the group for everybody MUST stand only beside the words that everyone there sees the number, and that the channel is
  better for children. These words are advice: they MUST NOT forbid anybody to join.
- **FR-014**: On an event day the way into the channel MUST be on the first screen of a phone. It MUST NOT take a line from the scores and MUST
  NOT cover anything.
- **FR-015**: The code of the channel on paper MUST open WhatsApp itself, and that of the group the page of the site with both.

### Key Entities

- **Site settings**: two more fields, the link of the channel and that of the group for everybody.
- **Event**: one more field, the group link of its volunteers.

## What the owner does in WhatsApp

1. Create the channel, with the logo and the community's name. Add a second admin; channel admins can see each other's numbers.
2. Create a group for everybody. The volunteers can use the same one, or get a group of their own. Let only admins change the group. While
   **Approve new members** is on, an admin has to let in each person: turn it off in the group for everybody if nobody shall wait, and on in a
   group only for volunteers.
3. Paste the links of the channel and of the group for everybody in Workspace → Site settings, and the volunteers' link on the event's
   Volunteers page. The first post should be in the channel before people come.
4. Good measure: two or three posts a day before the event, one for each important moment on the two days.

## Success Criteria *(mandatory)*

- **SC-001**: From the front page to the channel in one tap, and to "Follow" in two.
- **SC-002**: On 1 January the channel has at least half as many followers as there are people with an entry (WhatsApp shows the number).
- **SC-003**: All approved adult volunteers are in the group on 1 January.
- **SC-004**: No page or answer for others contains the link of a group that is only for the volunteers.
- **SC-005**: On an event day the channel is one tap away on a phone of 360 by 640, and as many live matches as before are on the first screen.

## Order of building

1. Links, front page, after an entry, bottom of the pages, the volunteers' group (stories 1 to 3): with the structure of the public site.
2. Lines on results and news, and the ready texts (story 4): with news from templates (013).
3. The group for everybody, the button during the event, the page `/whatsapp` and the poster (story 5): on 27 December 2026.
4. A code on the first page of the printed lists: later.

## Left out

Posting by itself, a WhatsApp number that answers by itself, messages to single people, groups for each game or village, and
showing the number of followers.
