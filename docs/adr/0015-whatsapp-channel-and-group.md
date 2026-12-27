# 0015. WhatsApp: a channel for everyone, a group only for approved volunteers

**Status**: Accepted 2026-12-23 (the split); how the group link is protected is our proposal in [spec 053](../../specs/053-whatsapp/spec.md).
Since 2026-12-27 there is also a group for everybody: [0030](0030-a-whatsapp-group-for-everybody.md). It may be the same one:
[0031](0031-one-group-for-everybody-and-the-volunteers.md)

## Context

People here live in WhatsApp. The owner asked for links from the site into it. In a group everyone sees everyone's phone number. In a
channel followers do not see each other's. Our rule is that phone numbers are never public (constitution, privacy).

## Decision

- **Everyone** gets a link to a channel. It is public and stands in several places on the site.
- **Approved volunteers** get a link to a group of their event. The server gives it only to them and to the organizers, and not to
  people under 18.
- Before the group opens, the site says that phone numbers will be seen.
- The site stays the place where results and news live. WhatsApp carries short words and a link back.

## Consequences

- Good: many people are reached, and no stranger gets a phone number through our site.
- A link can still be passed on by a volunteer. "Approve new members" in WhatsApp is the second lock, and the owner must turn it on.
- Taking somebody out of the team does not take them out of the group. The site reminds the organizer.
- We know of no way for a website to post into a channel, so a person pastes the text the site has written.
- We depend on WhatsApp's links. If they change, only two settings have to be corrected.
