# Feature Specification: English and Hindi boxes for everything staff type

**Feature Branch**: `020-bilingual-content`

**Created**: 2026-12-19

**Status**: Requested by the owner 2026-12-19; built before spec 019 because staff are entering the 2–3 January 2027
event now

**Input**: owner, 2026-12-19: "the only issue we face now is with hindi and english. we sometimes have only one option
to fill and there is either no hindi or no english version to it. we should provide both options for admin works
though we should not force people to write both but providing both is good for readers if we do so."

## Why

The site's own words (menus, buttons, messages) are already in English and Hindi. But the words staff type, such as an
event's name, place and description, a game's name and rules, or a group's name, have only one box. Readers on the
Hindi site see English (or the other way round), and staff have no place for the second language. Site settings
already have two boxes for the name, but the Hindi name has a fixed default, so filling only the English name leaves
"हमारा समाज" on the Hindi site.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Staff can fill English, Hindi or both (Priority: P1)

Every text a reader sees that staff type in Workspace has two boxes side by side: **English** and **हिंदी**, with the
hint "Fill one or both." At least one of the two must be filled when the text is required (for example an event's
name); the other stays optional. This applies to:

- Event: name, short name, place, description (create form and event details card).
- Game (activity): name and rules (add form and a new "Names and rules" editor for an existing game).
- Group (category): name (add form and a rename editor for an existing group).
- Site settings: samaj name, tagline, About (already two boxes; neither is forced any more, but at least one name is).

Game presets bring both languages (for example Carrom / कैरम), so staff rarely type a game's name.

**Acceptance**:
1. An Organizer types only हिंदी in an event's name and saves: saved; the English site shows the Hindi name.
2. Both boxes empty for a required name: refused with "Fill at least one: English or Hindi."
3. An existing game can be given its Hindi name and Hindi rules later.

### User Story 2 - Readers see their language, else the other one (Priority: P1)

On the English site a reader sees the English text, and the Hindi text when there is no English one. On the Hindi site
it is the other way round. This holds everywhere the text appears: home, events list, the event's pages, winners,
rankings, menus and bottom bar, page titles and link previews, Workspace lists, and the install name of the app.

**Acceptance**:
1. An event with English and Hindi names shows the Hindi one on `/hi/...` pages and in the Hindi page title.
2. An event with only an English description shows that description on the Hindi site (not an empty space).
3. The samaj name filled only in English shows in English on the Hindi site (no fixed "हमारा समाज").

### Edge Cases

- Existing events, games and groups keep their text as the English text; nothing is lost.
- The web address (slug) of an event or game is made once from its first name and never changes; a Hindi-only name
  gives a plain address such as `/events/event` (made unique), which stays valid.
- People's names, team names, performance titles and judge comments stay single-language: they are written once in
  whatever language the person uses.
- Offline copies saved before this change have no Hindi fields: they show the English text until the next sync.

## Requirements *(mandatory)*

- **FR-001**: Festival gains `title_hi`, `short_name_hi`, `venue_hi`, `description_hi`; ActivityModule gains `name_hi`,
  `rules_summary_hi`; EventCategory gains `name_hi`. All optional; `title` and `name` may be empty when the Hindi one is
  filled; one of the pair is required.
- **FR-002**: Site settings: `name_en` and `name_hi` may each be empty, at least one is required; the fixed Hindi
  default is removed (an untouched default Hindi name is cleared by the migration).
- **FR-003**: The API returns both languages wherever it returns these texts, including inside winners, rankings,
  sections, recent games and match details (`*_hi` beside each name).
- **FR-004**: The web picks the reader's language with fallback to the other, through one helper used everywhere.
- **FR-005**: Every Workspace form for these texts shows English and Hindi boxes; existing games and groups can be
  renamed and given Hindi text.
- **FR-006**: Game presets carry Hindi names and rules.
- **FR-007**: Nothing else changes: offline scoring, permissions and addresses work as before.

## Success Criteria

- **SC-001**: The owner fills the current event's Hindi name and description, and `/hi` shows them; `/` shows English.
- **SC-002**: No Workspace form for reader-facing text has a single language box.
- **SC-003**: `just ci` green, with tests for the one-of-two rule, the fallback, and the site-name migration.
