# Implementation Plan: English and Hindi boxes for everything staff type

**Branch**: `020-bilingual-content` | **Date**: 2026-12-19 | **Spec**: [spec.md](spec.md)

## Summary

Add a Hindi twin field beside each reader-facing text staff type; the existing field becomes the English one. Allow
either one to be empty, but not both. Return both from the API, and pick the reader's language with fallback in one
web helper. Give every Workspace form English and Hindi boxes.

## Technical Context

**Language/Version**: Python 3.12 (`uv`) for `apps/api`; TypeScript + Node 22 (`pnpm`) for `apps/web`.

**Primary Dependencies**: unchanged. No new dependency.

**Storage**: `events_festival` + `title_hi`, `short_name_hi`, `venue_hi`, `description_hi`; `events_activitymodule` +
`name_hi`, `rules_summary_hi`; `events_eventcategory` + `name_hi`; `core_sitesettings` `name_en`/`name_hi` become
blank-allowed with default "" for Hindi. All additive; a data migration clears an untouched default Hindi site name.

**Testing**: pytest (one-of-two rule on each model's serializer, Hindi-only slug, nested `*_hi` fields, site-name
migration and fallback), node unit tests for the web helper, i18n parity, eslint, tsc, `next build`.

**Constraints**: constitution I (offline unchanged: Dexie records gain optional fields, no index change, no version
bump needed), II (no private data added), V (English and Hindi).

## Design

### Data and rules (API)

- Model fields: `title = CharField(max_length=160, blank=True)` plus `title_hi = CharField(max_length=160, blank=True,
  default="")`, and the same pattern for the others. Lengths match the English field.
- `Festival.display_title` / `ActivityModule.display_name` / `EventCategory.display_name` return the English text,
  else the Hindi one; used by `__str__`, admin and any server text (no reader-facing server text otherwise).
- Slug: from the English name, else `"event"` / `"game"` when the name has no Latin letters (Django `slugify` drops
  Devanagari); made unique as now; never changed afterwards.
- Serializers: a shared `require_one_of(attrs, instance, "title", "title_hi")` check in `validate` with the message
  "Fill at least one: English or Hindi." for the pair.
- Nested names: winners (`category_name_hi`, `module_name_hi`, `festival_title_hi`), rankings and game ranking
  (`module_name_hi`), recent games / work assignments / match details (same names), sections and current event (the
  festival serializer already carries all fields).
- Presets in `services/templates.py` gain `name_hi` and `rules_summary_hi`; `FestivalModuleCreateView` fills them as
  defaults like the English ones.
- Site settings: `validate` requires `name_en` or `name_hi`; migration `0002` sets `name_hi=""` where it still equals
  "हमारा समाज" and alters the fields.

### Web

- `lib/pick.ts`: `pick(locale, en, hi)` → the reader's language trimmed, else the other, else "". Helpers
  `festivalTitle(locale, f)`, `festivalShortName`, `festivalVenue`, `festivalDescription`, `moduleName`, `moduleRules`,
  `categoryName`, plus `pickField(locale, obj, "category_name")` for nested `x` / `x_hi` pairs. Unit tests.
- Use the helpers in every reader place (home, events, event layout and sub-pages, winners, rankings, stats, nav,
  metadata and link previews, manifest, ModuleCard, module page, FestivalHubClient, judge and score pages, Workspace
  lists). `nav.ts` `eventShortName` takes the locale.
- `site/shared.ts`: `toSiteInfo` keeps raw values; `siteName` and friends fall back both ways; `DEFAULT_SITE` used only
  when both names are empty.
- Workspace: a small `BilingualField` component (two labelled boxes, English and हिंदी, "Fill one or both" hint;
  input or textarea) used in the create event form, event details card, add game (custom), new "Names and rules"
  editor for the selected game, add group, new rename editor for the selected group, and site settings.
- Offline records (`LocalFestivalRecord`, `LocalModuleRecord`, `LocalCategoryRecord`) gain the optional `_hi` fields.

## Risks

- Many display places: missed ones show English on the Hindi site (no breakage). A grep for `.title`/`.name` on these
  records in `apps/web/src` is part of the validation.
- Empty English names in old server text paths (`str()`): covered by `display_*`.
