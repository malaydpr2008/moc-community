# Implementation Plan: WhatsApp channel and volunteers' group

**Created**: 2026-12-23 | **Spec**: [spec.md](spec.md) | **Decision**: [ADR 0015](../../docs/adr/0015-whatsapp-channel-and-group.md)

Stories 1 to 3 are built here. Story 4 (ready texts) comes with news from templates (013), the printed codes with spec 047.

## Where the links live

| | Channel | Group |
|---|---|---|
| Field | `SiteSettings.whatsapp_channel` (core/0006) | `Festival.volunteer_group_link` (events/0045) |
| Sent by | `GET /api/v1/site/`, public | Only `volunteer/` for the person and `volunteers/` for organizers, both `private, no-store` |
| Changed by | Admin, in the site settings | Organizers of the event: `PUT /api/v1/festivals/<slug>/volunteers/group/` |
| History | None, like the other site settings | "changed", never the link (`PRIVATE_FIELDS`) |

`apps/api/core/whatsapp.py` cleans and checks both links. `apps/web/src/lib/whatsapp.ts` has the same rules, so that the reason
comes at once and in the reader's language. The group link is in no serializer of events, so it cannot slip into lists, the live
page or the offline copy.

## Who gets the group link

`volunteers.mine()`: at least one approved task, not declined, and not under 18 on the first day of the event. A new task that waits
does not take the group away. Under 18: `ask_parents` instead of the link. The age itself is never sent.

## Alerts

- First link of an event: one alert to everyone who may see it. A fixed key makes sure it never comes twice.
- A volunteer takes the offer back: the alert to the organizers adds "take them out of the WhatsApp group too".

## On the phone

`useOpened` notes in `localStorage` only that a link was opened, never the link. The channel's box then becomes a line. WhatsApp's
own app opens without internet and says itself what is missing, so our buttons are never blocked.
