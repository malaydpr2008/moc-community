# Implementation Plan: Public site redesign

**Date**: 2026-12-22 | **Spec**: [spec.md](spec.md) | **Decisions**: [0006](../../docs/adr/0006-we-manage-the-event.md), [0008](../../docs/adr/0008-one-person-one-number.md)

## Approach

The addresses, the data and the rules stay. New is what visitors see: the current event is the first page, lists have
thin lines instead of cards, and each person has a page. The API gets three small additions and no migration.

## The look

Approved by the owner on 2026-12-22 from pictures of home, list, person, registration and schedule.

- White, one strong color, no gradients. The colors are variables in `globals.css`, for light and dark.
- `components/domain/site/plain-list.tsx` has the titles, the list rows, the links and the colored block of every
  public page. New public pages use these.
- Text is 16 px or more, and everything that can be pressed is 48 px or more.

## Places

| Address | Shows |
|---|---|
| `/` | The current event. Without one: the community, the next event and past events |
| `/events/<slug>` | The same page for any other event |
| `/events/<slug>/participants` | People by name. `?view=games` has the full list by game, where staff edit |
| `/events/<slug>/people/<number>` | One person: games, times, invoice, "This is me", "Report a mistake" (`noindex`) |
| `/events/<slug>/schedule` | One day at a time, "on now" first |
| `/events/<slug>/register` | The registration; `?step=` keeps the back button of the phone working |
| `/events/<slug>/results`, `/draws` | Lead to the new place |

`lib/nav.ts` decides the menus, the marked entry and the back arrow for phone and computer. A place without content is
not in the menu, and a tab without content is not on the game page.

## API

| Change | Why |
|---|---|
| `GET festivals/<slug>/intake/people/` | Signed-in members: themselves and their linked children, and what is missing in their details |
| `for_member_id` when a registration is sent | Registers a linked child. Anybody else is refused |
| `open_categories_count`, `only_open_category`, `people_count` | Honest numbers for visitors (FR-015) |

## Registration

1. Visitors choose first: sign in, or "No thanks, register as a guest". The answers survive signing in.
2. Signed-in members answer "Who are you registering?". Only "Myself" links the entry to the account. An entry for
   someone else stays free for "This is me".
3. Only details that are missing are asked. The birth date (or age) and the gender are always needed for a new person,
   because the categories depend on them.
4. Games that do not fit are in a closed list with the reason. The fee and the limits show while choosing.

## Offline

The home page, participants, person and schedule read the copy on the phone and say so. Registration says that it needs
the internet, and keeps the answers.

## Checks

API tests on SQLite, web types, lint, texts, unit tests and production build. Browser run at 360 px and 1280 px in both
languages as visitor, guest, member and organizer, light and dark, and without internet.
