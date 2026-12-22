# Feature Specification: WhatsApp channel and volunteers' group

**Feature Branch**: `feat/spec-053-whatsapp`

**Created**: 2026-12-23

**Status**: Approved by the owner on 2026-12-23. Stories 1 to 3 are built ([tasks](tasks.md)). Pictures: row "WhatsApp" on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8)

**Input**: Owner, 2026-12-23: "plan a channel for everyone, and a group only for approved volunteers. we should put them on
front page as well as some other strategic places. plan it all well."

**Related**: [ADR 0015](../../docs/adr/0015-whatsapp-channel-and-group.md), volunteers
[051](../051-volunteers-and-duty/spec.md), news [013](../013-news-feed-and-sharing/spec.md), alerts [048](../048-alerts/spec.md)

## The idea

Almost everyone here uses WhatsApp every day, and few open a website every day. So the channel brings people back to the site, and
the site brings people into the channel. The group is for work: the organizer and the approved volunteers talk there.

| | Channel | Group |
|---|---|---|
| For | Everyone | Approved volunteers of one event |
| Who writes | Only its admins | Everyone in it |
| Phone numbers | Followers do not see each other's. An admin sees a follower's number only if it is a saved contact | Everyone in it sees everyone's |
| Link on the site | Public | Only for approved people, on their own page |
| Belongs to | The community, it stays after the event | One event, it can be closed after it |

## Where the channel is shown

The question for each place was: does the person want to hear more **at this moment**?

| Place | How | Why there |
|---|---|---|
| Front page, first screen | "Follow channel" in the row with "Download app" and "Share". It takes the place of "WhatsApp" there, which only shared the page | Seen without scrolling, and two WhatsApp signs side by side would confuse |
| Front page, after the name search | Large green box | People have just looked for a name and want to know when it is their turn |
| After an entry is sent | Large green box | The strongest moment: they are in, and wait for news |
| During the event, under "on now" | One line | "Results as they come" |
| Winners page | One line at the end | They like the result and want the next one |
| Each news post, at the end | One line | Like the end of an article |
| "Me" | One line | People who have entries |
| Bottom of every public page, and "About" | A link | Where people look for contacts |
| Printed notices and the first page of the printed lists | A code to scan | Reaches people in the hall who do not know the site. After the code of spec 047 exists |

**Not shown**: in the Workspace, while scoring, on the sign-in and welcome pages, in the entry form before it is sent, and on
private pages of other people. There it would interrupt.

**Rules against too much**: one large box on a page at most. Once a phone has opened the channel, its large boxes become one
small line. The site cannot know whether the person really followed, so it says only "You opened the channel".

## Where the group is shown

Only on the Volunteer page of a person who is approved, and through the alert "Thank you, you are in the team", which opens that
page. Not on the front page: a link that anybody can copy would let strangers see the volunteers' phone numbers. On the front page the
way into the group is the **Volunteer** button.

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

### Edge Cases

- WhatsApp is not installed: the link opens WhatsApp's own page in the browser.
- No internet: WhatsApp's own app still opens and says so itself. Our button is not blocked.
- The group is full or closed: the organizer changes or removes the link, and the page says "The organizer will write to you".
- The group link leaks: the organizer resets it in WhatsApp and pastes the new one. "Approve new members" stops strangers meanwhile.
- The age is not known: the person sees the group, and the organizer sees "Birth date not known" as today.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The channel link MUST be part of the site settings and MAY be public. Only `https://whatsapp.com/channel/…` and
  `https://www.whatsapp.com/channel/…` are accepted. Anything after `?` is cut off.
- **FR-002**: The group link MUST belong to one event. Only `https://chat.whatsapp.com/…` is accepted.
- **FR-003**: The group link MUST be sent only to organizers of the event and to its approved volunteers who are not under 18, never
  in a public answer, a list of events, an offline copy or the history. A test MUST prove it.
- **FR-004**: The page MUST say that phone numbers are seen in the group before WhatsApp opens for the first time.
- **FR-005**: At most one large box per page, and it MUST become a line after it was used on this phone.
- **FR-006**: The site MUST NOT claim that somebody follows or has joined, and MUST NOT send names or numbers to WhatsApp.
- **FR-007**: Links MUST open in a new window without telling WhatsApp which page the person came from.
- **FR-008**: All words MUST be in English and Hindi. "Follow" is for the channel, "Join" for the group, "Send" for sharing.
- **FR-009**: Texts for the channel MUST hold only what is public on the site.
- **FR-010**: The contact number in the site settings stays as it is: shown at the bottom and on "About" if it is filled in, nowhere else.

### Key Entities

- **Site settings**: one more field, the channel link.
- **Event**: one more field, the group link of its volunteers.

## What the owner does in WhatsApp

1. Create the channel, with the logo and the community's name. Add a second admin; channel admins can see each other's numbers.
2. Create the group "Volunteers", turn on **Approve new members**, and let only admins add people and change the group.
3. Paste the channel link in Workspace → Site settings, and the group link on the event's Volunteers page. The first post should be
   in the channel before people come.
4. Good measure: two or three posts a day before the event, one for each important moment on the two days.

## Success Criteria *(mandatory)*

- **SC-001**: From the front page to the channel in one tap, and to "Follow" in two.
- **SC-002**: On 1 January the channel has at least half as many followers as there are people with an entry (WhatsApp shows the number).
- **SC-003**: All approved adult volunteers are in the group on 1 January.
- **SC-004**: No page or answer for others contains the group link.

## Order of building

1. Links, front page, after an entry, bottom of the pages, the volunteers' group (stories 1 to 3): with the structure of the public site.
2. Lines on results and news, and the ready texts (story 4): with news from templates (013).
3. Codes on paper: with spec 047.

## Left out

Posting by itself, a WhatsApp number that answers by itself, messages to single people, groups for each game or village, and
showing the number of followers.
