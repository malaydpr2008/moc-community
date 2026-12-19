# Validation: English and Hindi boxes for everything staff type

**Release**: v2026.12.19-11 (commit 9cbc048, PR #14), deployed 2026-12-19 19:26 IST; all services healthy.

## Checks

| Check | Result |
|---|---|
| `just ci` (80 API tests incl. `test_bilingual.py`, 10 web unit tests, i18n parity 574 keys, lint, types, build) | Pass |
| GitHub CI on PR #14 (API, Web, Contract, Images) | Pass |
| Local run: event in both languages with a Hindi-only description, event with a Hindi-only name, English-only samaj name | `/` and `/hi` each show their language, else the other; page titles follow |
| Local run: menus | English uses the English short name, Hindi the Hindi one |
| Live: migrations | The site's real names untouched (both filled by the owner); the current event's 8 games made from presets got their Hindi names |
| Live: `/`, `/hi`, `/hi/work/festivals` | 200; Hindi page title in Hindi |

## Success criteria

- **SC-001** (owner fills the current event's Hindi name and description; `/hi` shows them): waiting for the owner.
- **SC-002** (no single-language box for reader-facing text in Workspace): met. Event, game, group and site
  settings forms all have English and Hindi boxes.
- **SC-003** (`just ci` green with tests for the rule, the fallback and the migration): met.

## Not covered

- People's names, team names, performance titles, judge comments and match round labels stay single-language
  (by design, spec edge cases).
