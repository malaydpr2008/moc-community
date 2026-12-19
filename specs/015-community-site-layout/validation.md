# Validation: 015 community site layout

**Merged**: PR #11 → `29cbd49` (2026-12-19), CI green (API, Web, Contract, Images)
**Live**: `v2026.12.19-8`, deployed automatically 2026-12-19 14:03 IST; all services healthy

## Automated

| Check | Result |
|---|---|
| `just ci` (names check, ruff, 73 API tests incl. 13 new, migrations, schema, i18n parity 549 keys, lint, types, web unit tests, build) | ✅ |
| CI step "No fixed samaj names in the code" (FR-011) | ✅ |
| Menu rules: visitor / member / staff, with and without a current event; sync badge rule (FR-004, FR-005) | ✅ `src/lib/nav.test.ts` |
| Current event: flag → live today → next upcoming → none; one flag at a time; drafts refused; rights (FR-001) | ✅ |
| Winners: knockout (1st, 2nd, joint 3rd), league only when finished, draft events hidden | ✅ |
| Home: grouping, current event, winners, nothing private, no drafts (FR-010) | ✅ |
| Rankings by year from casual games, unknown game 404 (FR-007) | ✅ |
| Site settings: read by all, changed by Admins only, blank name refused, image over 5 MB refused (FR-008) | ✅ |

## Local run with sample data (before merge)

Every page answered 200; titles and share previews came from the settings, without repeating the name; Hindi pages
showed Hindi menus and the Hindi name; old addresses answered 308 to the new ones.

## Live (2026-12-19, after deploy)

| Address | Result |
|---|---|
| `/`, `/hi`, `/events`, `/stats`, `/about`, `/members`, `/manifest.webmanifest` | 200 |
| `/directory` → `/members`, `/casual` → `/stats`, `/hi/casual/new` → `/hi/stats/log` | 308 ✅ |
| `/api/v1/site/`, `/festivals/current/`, `/home/`, `/stats/rankings/` | 200 |
| Title of `/` | "Our samaj" — the neutral default until an Admin fills in Site settings ✅ |

## Still open

- **T029** Lighthouse on `/` and an event page — to run once the event and site settings have real content.
- **SC-004** the owner's check on phone and computer, after filling in **Workspace → Site settings** and creating the
  event for 2–3 January 2027 (then "Make this the current event").
