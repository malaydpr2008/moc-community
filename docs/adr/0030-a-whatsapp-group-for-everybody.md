# 0030: A WhatsApp group for everybody, beside the channel

**Status**: Accepted 2026-12-27 (owner) for point 1. Points 2 to 5 protect phone numbers and are our choice, told to the owner. Details:
[decision log](../14-decision-log.md), 2026-12-27, 49 to 58, and [spec 053](../../specs/053-whatsapp/spec.md), story 5.
Point 3 and what follows from it are replaced by [0031](0031-one-group-for-everybody-and-the-volunteers.md) since the same day.

**Changes**: [0015](0015-whatsapp-channel-and-group.md) allowed a group only for approved volunteers. What it says about the volunteers' own
group stays.

## Context

Since 23 December 2026 the site offers a channel to everyone and a group only to approved volunteers. In a group everyone sees everyone's phone
number, in a channel followers do not see each other's. On 27 December the owner asked for more: "we have our channel link which i want people
to click and join during event. another is a group which i want people to join. we want our audiance to join these groups therefore our website
should expose them as well as attract people."

## Decision

1. **The website offers two ways to everybody: the channel and a group.** Both links are site settings, and only a site admin changes them.
   Without a link nothing about it is shown.
2. **The channel comes first and opens with one tap.** The link into the group stands only where the words beside it say that everyone there
   sees your number, and that the channel is better for children: in the large box and on the page `/whatsapp`. Small places lead to that page.
3. **A group is for everybody or for the volunteers, never for both.** The server refuses to save the group of the volunteers as the public
   one, and the public one for the volunteers, and says why.
4. **The volunteers' link stays as private as before**: only organizers and approved adults get it.
5. **The site knows only that a link was opened on this phone.** It never says that somebody follows or has joined, and it tells WhatsApp
   nothing about the person.

## Consequences

- People can talk with each other and not only read. Whoever joins shows their number to people they do not know. The site can only say so
  before.
- A public link can be read by robots too. "Approve new members" in WhatsApp is the real lock, and the owner must turn it on.
- A group [holds 1,024 people](https://www.thestar.com.my/tech/tech-news/2022/10/11/whatsapp-raises-group-chat-member-limit-to-1024). When it is
  full, or its link was reset, a new link goes into the settings. The code for the group on the printed poster leads to our page, so the sheets
  on the walls stay right.
- The volunteers need a group of their own.
- Somebody has to post in the channel. An empty one attracts nobody.

## Alternatives considered

- **Only the channel.** Safest for the numbers, but nobody can answer there, and the owner wants people to join a group too.
- **One group for the volunteers and the audience.** One less to look after. But every visitor could then see the numbers that the volunteers
  gave for their work.
- **A question before the group opens, as for the volunteers.** It asks for one more tap from each person. Here the words stand right below the
  button, so everybody sees them before.
