# 0032: The picture of a link is drawn on our server, with the score of the moment

**Status**: Accepted 2026-12-27 (owner: "yes, commit, push, open the pull request and merge it"). Details:
[spec 078](../../specs/078-link-cards/spec.md).

**Changes**: the sentence about WhatsApp in the consequences of [0027](0027-chosen-photos-and-news-photos-are-public.md), for the link to one photo.

## Context

A link in WhatsApp shows a picture, a title and a text. Until now most links showed the picture of the site, and every message had the same line. The
owner wants a card for each piece of news, match, programme, participant and photo, and the current score for a match that is on.

## Decision

1. **Our own server draws the pictures**, with sharp, which Next.js already brings. No outside service sees names or photos.
2. **The score of a match that is on is in the card, with its time.** Before, there was none, because a message stays as it was sent.
3. **The link to one photo shows that photo**, also when no admin or journalist has looked at it. Whoever sends the link has picked it, and the photo is
   public on the site. Where the site picks a photo by itself, 0027 stays as it is.
4. **News photos come first** for winners and for the end of a match.

## Consequences

- A card that was sent stays in the chat, also when the photo is taken down here later. A reported photo is in no new card.
- An old message shows an old score. The time beside it says so, and a tap opens the score of now.
- Drawing takes about a tenth of a second and some memory of the website's container. Two are drawn at once, and each is kept for a minute at most.
- Four font files are in the repository. The production image has no fonts of its own.

## Alternatives considered

- **`next/og`.** It is made for this, but it cannot join Hindi letters.
- **A photo without words.** Simple, but it says nothing about a match, and nothing where there is no photo.
- **An outside service.** It would see the names and photos of members.
