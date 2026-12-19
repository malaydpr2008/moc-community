# Tasks: English and Hindi boxes for everything staff type

**Input**: [spec.md](spec.md), [plan.md](plan.md).

## Phase 1: API

- [x] T001 Model fields `*_hi` on Festival, ActivityModule, EventCategory; English fields blank-allowed; `display_*`; slug fallback; migration
- [x] T002 SiteSettings: names blank-allowed, no Hindi default; data migration clears the untouched default; one-of-two check
- [x] T003 Serializers: `_hi` fields; one-of-two check for event name, game name, group name
- [x] T004 Nested `_hi` names in winners, rankings, game ranking, recent games, work assignments, match details
- [x] T005 Presets with Hindi names and rules; module create fills them
- [x] T006 Tests: one-of-two rule, Hindi-only slug, nested fields, presets, site-name migration and check
- [x] T007 Regenerate `packages/api-client`

## Phase 2: Web reading (US2)

- [x] T008 `lib/pick.ts` helpers + unit tests
- [x] T009 Site name, tagline, About fall back both ways (`site/shared.ts`)
- [x] T010 Use the helpers on home, events index, event layout and sub-pages, winners, rankings, stats pages, nav and bottom bar
- [x] T011 Page titles, link previews and manifest in the reader's language
- [x] T012 ModuleCard, module page, FestivalHubClient, judge and score pages, Workspace lists

## Phase 3: Workspace forms (US1)

- [x] T013 `BilingualField` component
- [x] T014 Create event form and event details card: name, short name, place, description in both languages
- [x] T015 Add game (custom) in both languages; "Names and rules" editor for the selected game
- [x] T016 Add group in both languages; rename editor for the selected group
- [x] T017 Site settings: neither name forced, at least one; hints
- [x] T018 Offline record types gain the `_hi` fields; messages in English and Hindi (parity)

## Phase 4: Finish

- [x] T019 `just ci` green; local run checking `/` and `/hi` for an event with both, English-only and Hindi-only texts
- [x] T020 PR, merge on green, deploy check, `validation.md` (done except the owner's check, SC-001)

## Build notes

- Slug fallback is `event` / `game` (was `festival` / `module`) when a name has no Latin letters.
- Games made from a preset before this change get the preset's Hindi name and rules by migration
  (`events.0004`), matched on the English name and rules text; the casual games bucket too.
- Menus: `pickShortName` uses the reader's own short name, else shortens the reader's own full name, and
  only then borrows the other language's short name.
- Local run: `/` and `/hi` checked with an event in both languages (Hindi-only description), an event
  with a Hindi-only name, and a samaj name in English only: each page shows the reader's language, else
  the other; other-language text appears only inside the page's data, not on screen.
