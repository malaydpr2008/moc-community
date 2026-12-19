# Feature Specification: News feed and sharing

**Feature Branch**: `013-news-feed-and-sharing`

**Created**: 2026-12-19

**Status**: Draft (waits for the owner's yes on [the plan](../../docs/10-community-solution-plan.md))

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

### User Story 4 - Automatic posts from events (Priority: P2)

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

### Edge Cases

- An Editor deletes a post that was shared: the link shows "This news was removed" with a link to the home page.
- A post's linked event is deleted: the post stays, without the link.
- Two Editors edit the same draft: the later save asks to reload (no silent overwrite).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Posts MUST have a title, text (a safe subset: paragraphs, bold, italic, lists, links), up to 20
  photos, an optional event and album, a kind (news, announcement, result, event), visibility (public, members), state
  (draft, scheduled, published), pin-until, published time and author.
- **FR-002**: Editors and Admins MUST be able to write, edit, publish, schedule, pin, unpublish and delete posts;
  Organizers MAY write posts linked to their own events as drafts.
- **FR-003**: Photos MUST be resized to at most 2048 px, given a 480 px thumbnail, and have EXIF data (including
  location) removed; formats JPEG, PNG, WebP, HEIC accepted.
- **FR-004**: Every post MUST have a share link with an Open Graph preview image (photo, title, logo), made with
  Next.js `ImageResponse` and the local fonts (spec 009).
- **FR-005**: Event publish, entries open and winners published MUST create draft posts (or published ones if the
  setting is on), never duplicates for the same event and step.
- **FR-006**: The feed API MUST be paged and cached briefly; members-only posts MUST never be sent to visitors.
- **FR-007**: Text MUST be cleaned on the server (no scripts, no unsafe links).
- **FR-008**: No comments in this version (plan D1).

### Key Entities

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
