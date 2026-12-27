# 078: A card of its own for every link

**Status**: Built 2026-12-27, not live yet. The owner decides when it goes live.
**Decisions**: [0032](../../docs/adr/0032-pictures-of-links-are-drawn-here.md) and the [decision log](../../docs/14-decision-log.md) of 2026-12-27.

**Input**: owner, 2026-12-27: "do we have proper informative cards for sharing link which is relavant to that perticular post instead of the same
message over and over again", and then: "1. we need good formating for our journalist's made up news. 2. for matches with necessary information live
or finished or upcoming. 3. other events like rangoli , drawing and all to either share event or individual participant or some individual pic.
consider ivent headers and short description and participant name with a short tag attached."

## What a card is

When somebody sends a link in WhatsApp, the chat shows a picture, a title and a short text. The picture is drawn here for this one link. On top it has the
logo and the name of the event, then a short tag, the title and few words, and small at the bottom the name of the website.

| Link to | Tag | Large | Below, and beside |
|---|---|---|---|
| News | Its kind | The journalist's heading | The journalist's words and photo |
| A match that comes | Upcoming | Both names | Day, time and place |
| A match that is on | LIVE and the time | Both names and the score, each set | What is needed to win, or the set that is played |
| A match that is over | Result | Both names and the score, or the photo of the journalist | Who won and by how much |
| A photo | The place, or "Participant" | The name | The programme, the village, the photo |
| Winners of a group | Winners | The game | The names in their places, and a photo |
| A participant | Their best place, LIVE, or "Participant" | The name | What they take part in, village, when it is their turn, and a photo |
| A programme or game | On stage now, LIVE, the day and time, or Winners | Its name | Its short rules, how many entries, up to three photos |
| The event, and the front page while something is on | LIVE and the time | The scores of up to three matches | How many more are on |
| The event at other times | Its days | Its name | The place, a few words, its picture |

## Requirements

- **FR-001** Each of these links has its own picture, title and text, in the language of the link.
- **FR-002** A score always has its time beside it, because a message stays as it was sent. Nothing in a card says "today".
- **FR-003** What a card says is never older than some seconds.
- **FR-004** A card has only what everybody can read on the site: names, villages, games, places, times, scores and public photos.
- **FR-005** Where the site picks a photo by itself, it takes one that an admin or a journalist took or chose. The link to one photo shows that photo,
  whoever took it. A photo for members only, one that was reported and one that was taken down are in no new card.
- **FR-006** Without a photo the card has the first letter of the person or an ornament, and no empty place.
- **FR-007** Long names stay inside the picture and never lie on each other. Hindi is written with its joined letters. Letters that the fonts do not have, such
  as emojis, are left out of the picture and stay in the title.
- **FR-008** A picture is 1200 × 630 and below 300 KB. WhatsApp leaves out what is larger than 600 KB. The picture from the site settings is sent as a small copy.
- **FR-009** The line of the website ("what it is") stands small in the picture and in the site's own invitation, and no more in every message.
- **FR-010** Links that are sent from pages of an event get a mark that changes each minute, so WhatsApp asks again and does not show an older card.
- **FR-011** When a picture cannot be drawn, the site's ordinary picture comes. No page depends on the drawing.
- **FR-012** Many phones that ask at once get one drawing. No more than two are drawn at the same time, and none is kept longer than a minute.
- **FR-013** A photo on the page of a participant can be sent by itself.

## Edge cases

- **A match that somebody forgot to end**: after the event it is not live. In the card of the event a match that nobody touched for long is left out.
- **An event that is no longer there**, or a photo that was taken down: no new picture. The page says that there is nothing.
- **A card that was already sent** does not change. That is how WhatsApp works.
- **A practice event** opens for nobody, so its pages are not shared.
