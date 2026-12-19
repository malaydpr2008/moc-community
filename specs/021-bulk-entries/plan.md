# Implementation Plan: Enter many participants into games at once

**Branch**: `021-bulk-entries` | **Date**: 2026-12-19 | **Spec**: [spec.md](spec.md)

## Summary

A tick list per singles group, and an Entries column in the participant import (spec 010), so the event's entries
can be made in minutes. One PR, before the event on 2–3 January 2027.

## Technical Context

- Django + DRF (`apps/api`), Next.js (`apps/web`); no new dependencies, no new tables.
- Permission `can_enter_people(profile, module)`: `can_score_module` (global Admin/Organizer, the event's
  Organizers, the game's Scorers) or the Participant manager role.
- Testing: pytest (bulk add, repeats, group type, rights, deleted cards; import entries in English and Hindi, single
  group shortcut, not found, team group, repeat import, sample's second sheet); tsc, eslint, i18n parity, build; a
  local run.

## Design

- **Bulk endpoint** `POST /api/v1/categories/{id}/registrations/bulk/` `{member_ids: [...]}` (max 500) →
  `{added, already, skipped}` and the group's entries. One transaction; `status=REGISTERED`, `registered_by`.
- **Who fits a group**: the web compares the person's `age_group` and `gender` with the group's
  `age_group_filter` and `gender_filter` (empty filter = everyone); the filter is a convenience, the server does not
  enforce it (as today).
- **Import entries** (`accounts/services/member_import.py`):
  - The new `festival` form field (slug) names the event.
  - A header `Entries` / `प्रविष्टियाँ` / `Games` / `खेल` holds the entries.
  - Each entry text is split and normalised. It is matched against the event's groups by "game - group" (all
    combinations of English and Hindi names, any of the dashes). A game with one group also matches its name alone.
  - Each row gets `entries: [{text, status: new | already | not_found | team_group, game, group}]` and the counts
    gain `entries_new`.
  - On import, new entries are created for new and existing people (also when existing people are "skip": skip only
    means "leave the details"). People with problems are left out with their entries.
  - Without rights for that event, entries are refused with the reason `not_allowed`.
- **Sample sheet** `?event={slug}`: adds `Entries / प्रविष्टियाँ` with an example from the event, and a second sheet
  "Entry names" listing `Game - Group` in English and Hindi for every singles group.
- **Web**:
  - Workspace → Events → group: an **Enter many** button opens a sheet with search, the "fits this group" switch,
    ticks, and **Enter N people**.
  - The import page gets the event choice (default: the current event). The preview shows an entries count and lists
    the entries that were not found.
