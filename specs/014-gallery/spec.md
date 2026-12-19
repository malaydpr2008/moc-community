# Feature Specification: Gallery

**Feature Branch**: `014-gallery`

**Created**: 2026-12-19

**Status**: Draft (waits for the owner's yes on [the plan](../../docs/10-community-solution-plan.md))

**Input**: owner, 2026-12-19: "we can also have gallery."

## Why

Photos of events and gatherings live in many phones and WhatsApp groups and get lost. The samaj needs one place for
them, safe for families and children.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Make an album and upload many photos (Priority: P1)

An Editor taps **Gallery → New album**, gives a title (for example "Holi Milan 2027"), a date, optionally links an
event, chooses **Members only** (the default) or **Everyone**, and uploads photos: selects 50 photos on the phone at
once; each shows its own progress; a failed one can be retried; the upload goes on if the screen turns off and comes
back.

**Why this priority**: the gallery itself.

**Independent Test**: upload 50 phone photos on a slow connection: all arrive, each resized, in order; stopping the
connection halfway and starting again uploads only the missing ones.

**Acceptance Scenarios**:

1. **Given** an album, **When** photos are uploaded, **Then** each is resized (longest side 2048 px), gets a thumbnail,
   and its location data is removed (plan D3).
2. **Given** the same photo uploaded twice to an album, **Then** the second is skipped (same content).
3. **Given** an album linked to an event, **Then** the event page's Photos tab shows it.

---

### User Story 2 - Look at photos (Priority: P1)

**Gallery** shows albums newest first (cover photo, title, date, number of photos). An album shows a grid of
thumbnails; tapping a photo opens it full screen; swipe for the next one; the caption shows below; **Share** shares
the photo (public albums) or the album link (members-only albums ask the receiver to sign in).

**Independent Test**: on a cheap phone, an album of 200 photos opens quickly (thumbnails load as you scroll); swiping
works; a visitor can't open a members-only album or any of its photo addresses.

---

### User Story 3 - Order, captions, cover, remove (Priority: P2)

An Editor can choose the cover, write captions, change the order (drag on a computer, move buttons on a phone),
move photos to another album, and remove photos (asks first; Undo for a few seconds).

**Independent Test**: set a new cover and reorder 3 photos: the album page shows the new cover and order.

---

### User Story 4 - Members send photos for an album (Priority: P3)

When an Editor turns on **Members may add photos** for an album, signed-in members can upload photos into it; their
photos wait for an Editor's OK before others see them.

**Why this priority**: helps collect photos from many phones; needs checking, so it comes later.

**Independent Test**: a member uploads 3 photos: they see them as "waiting"; others don't; an Editor approves 2: those
2 appear.

### Edge Cases

- A very large photo (50 MP): refused above 25 MB with a clear message; below that, resized without running out of
  memory (one photo at a time; a pixel limit guards against "image bombs").
- An album made public by mistake: switching back to members-only removes public access at once (no cached public
  copies kept by our server).
- The server's disk getting full: uploads stop with a message to Admins before less than 10 GB is free.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Albums MUST have a title, date, description, cover, visibility (members, public; default members), an
  optional event, and "members may add photos" (P3).
- **FR-002**: Editors and Admins MUST be able to create, edit and delete albums and photos; Organizers MAY upload to
  albums of their own events.
- **FR-003**: Uploads MUST accept JPEG, PNG, WebP and HEIC up to 25 MB each, be resized to at most 2048 px with a
  480 px thumbnail (WebP), have EXIF removed, and be stored in the media folder on the server's HDD.
- **FR-004**: Uploads MUST be one photo per request, retryable, with duplicate detection by content hash per album.
- **FR-005**: Members-only photos MUST be served only after a permission check (the web server asks the API, or the
  API streams the file); public photos may be served directly and cached.
- **FR-006**: The gallery and album pages MUST load thumbnails lazily and work on slow phones.
- **FR-007**: Videos are YouTube links only (plan D8): an album may list YouTube links that show as video tiles.
- **FR-008**: Member uploads (P3) MUST wait for approval and be visible only to the uploader and Editors until then.

### Key Entities

- **Album** (new): title, slug, date, description, cover, visibility, event (optional), members_may_add.
- **Photo** (new): album, image, thumbnail, width, height, content hash, caption, order, uploaded_by, state (waiting,
  shown).
- **AlbumVideo** (new): album, YouTube link, title, order.

## Success Criteria *(mandatory)*

- **SC-001**: 50 photos upload from a phone on a normal 4G connection in under 5 minutes.
- **SC-002**: An album of 200 photos shows its first screen in under 2 seconds on a slow 3G profile.
- **SC-003**: No members-only photo is reachable without signing in (tests over every photo URL kind).
- **SC-004**: The API stays under its 640 MiB memory cap while 3 people upload at once (measured on the server).

## Assumptions

- About 0.4 MB per stored photo; 5,000 photos ≈ 2 GB on the HDD; the server's nightly backup includes the media
  folder (home-cloud S23).
- No face recognition and no tagging of people in this version (privacy).
