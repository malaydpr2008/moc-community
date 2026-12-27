# Feature Specification: News feed and sharing

**Feature Branch**: `013-news-feed-and-sharing`

**Created**: 2026-12-19

**Status**: Draft, waits for the owner's yes. Changed on 2026-12-22: news has its own page, results write drafts (now P1), and
helpers send photos and news (story 6). Pictures: row "Alerts and news" on the
[design canvas](https://claude.ai/artifact/LC1v82VPZ57kx16SEs98V8).
Story 7 is in the row "News from ready lines", drawn on 2026-12-23, approved and built the same day ([plan](plan.md),
[tasks](tasks.md)), not on the live site yet.

**Replaced in part**: FR-009 is replaced by decision [0027](../../docs/adr/0027-chosen-photos-and-news-photos-are-public.md) on 2026-12-25: the photo of new news
is for everybody, unless the writer or an admin keeps it for members. [Spec 080](../080-professional-news/spec.md) builds stories 3 and 4 since 2026-12-27: one
story on top, and ready stories instead of drafts, which replaces FR-012. It also changes story 7: a story needs no photo when it has words, and has headline and text in
both languages.

**Before 2 January**: stories 1, 4, 5, 6 and 7 in their small form: photo, short words, post, share. Formatting, planned posts,
pinning, albums and the preview picture come after the event.

**Addition by the owner, 2026-12-23**: "we can provide our journalist a readymade templates and allow them to choose a punch
line followed by their own heading and description if they want. they'll take and upload pic within that news." (story 7)

**Input**: owner, 2026-12-19: "we want to make our home page a news feed for community and allow sharing."

## Why

The site has no way to tell the samaj anything: no news, no announcements. News reaches people today only through
WhatsApp forwards that get lost.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Write and publish news (Priority: P1)

An Editor taps **Write news**, types a title and the text (with simple buttons for bold, list and link), adds photos
from the phone (several at once), optionally links an event, and taps **Publish** (or **Save draft**, or **Publish
later** at a set time). The post appears at the top of the home page feed and on `/news`.

**Why this priority**: the home page becomes a news feed.

**Independent Test**: an Editor publishes a post with 3 photos from a phone; it is first on the home feed and opens on
its own page; a visitor sees it; a draft is seen only by Editors.

**Acceptance Scenarios**:

1. **Given** a post, **When** it is published as members-only, **Then** visitors see neither the post nor its photos.
2. **Given** a photo of 8 MB from the phone, **When** added, **Then** it is resized (longest side 2048 px), its
   location data removed, and the post loads quickly on slow internet.
3. **Given** text written in Hindi, **Then** it shows exactly as typed (constitution V).

---

### User Story 2 - Share to WhatsApp with a good preview (Priority: P1)

Every post has a **Share** button: on a phone it opens the phone's share sheet (WhatsApp first on Android); on a
computer it offers WhatsApp and Copy link. The shared link shows a preview card with the post's photo, title and the
samaj's logo.

**Why this priority**: most members will meet the site through WhatsApp links.

**Independent Test**: share a post to WhatsApp: the preview shows the photo, the title and the logo; a post with no
photo shows the samaj's cover with the title.

---

### User Story 3 - Pinned announcements (Priority: P1)

An Editor marks a post **Pin on top** until a date. Pinned posts show first, with a coloured band, and stop being
pinned after that date by themselves.

**Independent Test**: pin a post until tomorrow: it is first today; after the date it is in its normal place.

---

### User Story 4 - Automatic posts from events (Priority: P1)

When an Organizer publishes an event, opens entries, or publishes winners, the site prepares a news post (title,
short text, the event's cover, a link) as a **draft for an Editor's OK** (owner's question 4 in the plan). The
Editor checks it, edits if needed, and publishes. A setting can make these publish by themselves.

**Why this priority**: keeps the feed alive without extra typing; needs spec 011.

**Independent Test**: publish winners of a group: a draft post "Winners: Carrom — Open" appears with 1st/2nd/3rd and
their photos; publishing it puts it on the feed.

---

### User Story 5 - The feed (Priority: P1)

`/news` and the home page show posts newest first: photo, title, two lines of text, date, event link, Share. **More
news** loads the next ones. Filters: All, Announcements, Results, Events.

**Independent Test**: 25 posts: the home shows the latest 10; More news shows the next 10; the Results filter shows
only winners' posts.

---

### User Story 6 - Photos and news from helpers (Priority: P1)

A person whom the organizer allowed ([spec 047](../047-helpers/spec.md)) takes a photo at a court and taps **Send**. The place and
match are known already. The organizer opens **News to look at** and has three buttons: Post it, Change words, Do not post.

**Why this priority**: one organizer cannot take photos at eight places.

**Independent Test**: a helper sends three photos, one of them without internet; the organizer posts one, changes one and
refuses one; a visitor sees only what was posted.

**Acceptance Scenarios**:

1. **Given** a finished match, **When** its winner is saved, **Then** one draft in both languages is ready, with the names and the
   score if there is one.
2. **Given** a helper's photo of the same match, **When** it arrives, **Then** it is offered as the photo of that draft, not as a
   second post.
3. **Given** the result is corrected, **When** the draft is not posted yet, **Then** its words follow. When it is posted, the
   organizer is asked to correct it.
4. **Given** more than 10 drafts of early rounds, **When** the organizer opens the list, **Then** finals and winners come first, and
   the rest can be dropped with one tap.
5. **Given** a helper who may post without asking, **When** they send, **Then** the post appears at once and is marked with their
   name for the organizer.

---

### User Story 7 - News from a template (Priority: P1)

A person who may send news taps **New news** and sees one page, from top to bottom:

1. **What happened?** A template: winner, close match, on the stage, a moment of the event, announcement.
2. **The photo**: take one or choose from the phone, without leaving the page.
3. **A punch line**: three to six ready ones to tap. The names, the game and the score are filled in from the match.
4. **Your own words**, if wanted: a heading and a description. Both may stay empty.

Below it they see the news as readers will see it, and tap **Send**. It then waits for the organizer's OK like in story 6.

**Why this priority**: people who can take a good photo are often not writers. Two taps and a photo must be enough.

**Independent Test**: three people who never wrote news each send one with a photo in under a minute, one of them in Hindi.

**Acceptance Scenarios**:

1. **Given** a chosen template, photo and punch line, **When** Send is tapped without own words, **Then** the news is complete.
2. **Given** an own heading, **When** the news is shown, **Then** the punch line stands above it as a short line.
3. **Given** a punch line with a winner, **When** the match has no result yet, **Then** this punch line is not offered.
4. **Given** a punch line was chosen, **When** the news is read in the other language, **Then** the punch line is in that language. Own words
   stay as written.
5. **Given** no internet, **When** Send is tapped, **Then** the news waits on the phone with its photo and goes out later.

### Edge Cases

- Someone asks to have a photo taken down: the organizer sees it under "Needs you" and hides it with one tap.

- An Editor deletes a post that was shared: the link shows "This news was removed" with a link to the home page.
- A post's linked event is deleted: the post stays, without the link.
- Two Editors edit the same draft: the later save asks to reload (no silent overwrite).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Posts MUST have a title, text (a safe subset: paragraphs, bold, italic, lists, links), up to 20
  photos, an optional event and album, a kind (news, announcement, result, event), visibility (public, members), state
  (draft, scheduled, published), pin-until, published time and author.
- **FR-002**: Editors and Admins MUST be able to write, edit, publish, schedule, pin, unpublish and delete posts;
  Organizers MUST be able to write, post, change and hide news of their own event. Helpers with this right MAY send
  photos and news for their place or event, which wait for an OK unless the organizer decided otherwise.
- **FR-003**: Photos MUST be resized to at most 2048 px, given a 480 px thumbnail, and have EXIF data (including
  location) removed; formats JPEG, PNG, WebP, HEIC accepted.
- **FR-004**: Every post MUST have a share link with an Open Graph preview image (photo, title, logo), made with
  Next.js `ImageResponse` and the local fonts (spec 009).
- **FR-005**: Event publish, entries open and winners published MUST create draft posts (or published ones if the
  setting is on), never duplicates for the same event and step.
- **FR-006**: The feed API MUST be paged and cached briefly; members-only posts MUST never be sent to visitors.
- **FR-007**: Text MUST be cleaned on the server (no scripts, no unsafe links).
- **FR-008**: No comments in this version (plan D1).
- **FR-009**: A photo MUST be for members only, unless an organizer or editor opens it. Words of a post MAY be public without it.
- **FR-010**: A photo that waits MUST be seen only by its sender and the organizers, and MUST be deleted when it is refused.
- **FR-011**: Photos MUST be made smaller on the phone and MUST wait there safely without internet.
- **FR-012**: Drafts MUST be written for winners of a game and for finals. An organizer MUST be able to add semi-finals or all
  matches.

- **FR-013**: Templates and punch lines MUST be data in English and Hindi. Editors and admins MUST be able to add, change and
  hide them on the site. Changing one MUST NOT change news that was sent.
- **FR-014**: Punch lines MUST praise and never mock the losing side. They MUST use only names, village, game, place and score.
- **FR-015**: The punch line, the heading and the description MUST be stored apart. Only the photo and a punch line are needed.

### Key Entities

- **NewsTemplate** (new): kind, name, order, in use. **PunchLine** (new): template, text in both languages with places for
  names and score, in use.

- **Post** (new): slug, title, body, kind, visibility, state, pinned_until, published_at, author, event (optional),
  album (optional).
- **PostImage** (new): post, image, thumbnail, width, height, order, caption.
- **SiteSetting** (from spec 015, or a small setting here): "automatic posts publish by themselves" (default off).

## Success Criteria *(mandatory)*

- **SC-001**: An Editor publishes a post with photos on a phone in under 2 minutes (owner's check).
- **SC-002**: A shared link shows a preview card on WhatsApp (owner's check).
- **SC-003**: The home feed loads in under 2 seconds on a slow 3G profile (Lighthouse).
- **SC-004**: No members-only post or photo is reachable without signing in (tests, including direct photo URLs).

## Assumptions

- Members-only photos are served through the API with a permission check, not as plain public media files.
- HEIC photos (iPhone) are converted with `pillow-heif` (new small dependency).
