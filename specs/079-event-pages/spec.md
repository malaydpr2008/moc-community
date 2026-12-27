# 079: Five repairs of the event pages

**Status**: Built 2026-12-27, live since 2026-12-27 (PR 119).
**Decisions**: the [decision log](../../docs/14-decision-log.md) of 2026-12-27, from 72.

**Input**: owner, 2026-12-27: "I am worried about event pages when it goes live and i realize that something is missing. I cant see them right now so
please tell me". Every event page was opened on a test copy in the middle of a made-up event. No page was missing, five were weak. The owner: "yes, build
the five repairs on a new branch."

## Requirements

- **FR-001** The page "Photos of participants" shows the photos themselves, newest first, each with its name and programme. A tap opens one large, and from
  there the next. The search and the choice of a programme find photos and participants. The list of all participants stays below, for whoever adds photos.
- **FR-002** These are the photos of the front page: those that an admin or a journalist took or chose. The others stay on the pages of the
  participants ([0027](../../docs/adr/0027-chosen-photos-and-news-photos-are-public.md)). A reported or hidden photo leaves the page as it leaves the front page.
- **FR-003** The page of a game opens on the group that is on now, else on the first group with entries, as before. Whoever chooses a group stays there.
- **FR-004** The words of a notice have the full width on a phone, and its buttons stand below them.
- **FR-005** Results has a place in the bottom bar as soon as there are results. There are still at most five places: when Schedule, News and Results are all
  there, "Me" or "Sign in" is the first line of the ☰ menu. This changes FR-002 of [044](../044-community-pages/spec.md).
- **FR-006** From the practice event a button leads to its own pages, and its menu has Schedule, News and Results like that of a real event.

## Edge cases

- **Nobody chose a photo**: the page has the search and the participants, as before.
- **Two groups are on at the same time**: the first in the order of the game.
- **Before the first results**: "Me" is in the bar.
