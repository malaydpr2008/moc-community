# Implementation Plan: WhatsApp channel and volunteers' group

**Created**: 2026-12-23, story 5 on 2026-12-27 | **Spec**: [spec.md](spec.md) | **Decisions**:
[ADR 0015](../../docs/adr/0015-whatsapp-channel-and-group.md), [ADR 0030](../../docs/adr/0030-a-whatsapp-group-for-everybody.md),
[ADR 0031](../../docs/adr/0031-one-group-for-everybody-and-the-volunteers.md)

Stories 1 to 3 are built here. Story 4 (ready texts) comes with news from templates (013), the printed codes with spec 047.

## Where the links live

| | Channel | Group for everybody | Volunteers' group |
|---|---|---|---|
| Field | `SiteSettings.whatsapp_channel` (core/0006) | `SiteSettings.whatsapp_group` (core/0010) | `Festival.volunteer_group_link` (events/0045) |
| Sent by | `GET /api/v1/site/`, public | `GET /api/v1/site/`, public | Only `volunteer/` for the person and `volunteers/` for organizers, both `private, no-store` |
| Changed by | Admin, in the site settings | Admin, in the site settings | Organizers of the event: `PUT /api/v1/festivals/<slug>/volunteers/group/` |
| History | None, like the other site settings | None, like the other site settings | "changed", never the link (`PRIVATE_FIELDS`) |

`apps/api/core/whatsapp.py` cleans and checks the links. `apps/web/src/lib/whatsapp.ts` has the same rules, so that the reason
comes at once and in the reader's language. The volunteers' link is in no serializer of events, so it cannot slip into lists, the live
page or the offline copy.

One group may be both: the two fields know nothing of each other when they are saved. Whether they hold the same link is asked when it is
shown, by `_for_everybody` in `events/services/volunteers.py`, and on the pages by comparing with the link of the site settings. So nothing has
to be put right when one of the two changes.

## The two public ways on the pages (story 5)

Everything is in `apps/web/src/components/domain/site/whatsapp.tsx`: `WhatsAppBox` with both and the words about the numbers, `ChannelLine`,
`ChannelLink`, the button of an event day, and `WhatsAppPageLink` for small places. No part of it gives out the group's link without these
words. The page is `/whatsapp`, and the poster `/work/events/<slug>/print-whatsapp`.

On an event day the box is one of the cards between the news (`feedWithout` in `lib/events/coverage.ts`). It stays while somebody comes back
from WhatsApp, so the page does not move under their eyes, and is left out at the next visit once both were opened.

## Who gets the group link

`volunteers.mine()`: at least one approved task, not declined, and not under 18 on the first day of the event. A new task that waits
does not take the group away. Under 18: `ask_parents` instead of the link. The age itself is never sent. If it is also the group for
everybody, approved people of every age get it.

## Alerts

- First link of an event: one alert to everyone who may see it. A fixed key makes sure it never comes twice.
- A volunteer takes the offer back: the alert to the organizers adds "take them out of the WhatsApp group too", but not for the group for
  everybody.

## On the phone

`useOpened` notes in `localStorage` only that a link was opened. The link of a group only for the volunteers is never kept there. The group for
everybody is noted with its public link, so that a new link is a new offer. If the volunteers use it too, both pages share this note. What was
opened becomes a line in the box. WhatsApp's own app opens without internet and says itself what is missing, so our buttons are never blocked.
