# Implementation Plan: The event page as the live hub

**Branch**: `019-event-live-hub` (part A), `019-event-live-hub-b`, `019-event-live-hub-c` | **Date**: 2026-12-19 |
**Spec**: [spec.md](spec.md)

## Summary

Make the event's Overview a live hub that refreshes itself, with organizer notices, a proper schedule, a TV mode for
the venue, an Info desk page, follows and opt-in phone alerts. Built in three parts so the most important ones are
live first, all before the event on 2–3 January 2027:

- **Part A (P1)**: live feed + hub (US1), notices (US2), schedule (US3), events index live now + search (US8).
- **Part B (P2)**: TV mode (US6), Info desk with places (US7).
- **Part C (P2)**: follow (US4), phone alerts (US5).
- **Part D (owner request, 2026-12-19)**: Editors keep the Info desk (US7); event-only roles on the members page (FR-013).

## Technical Context

**Language/Version**: Python 3.12 (`uv`) for `apps/api`; TypeScript + Node 22 (`pnpm`) for `apps/web`.

**Primary Dependencies**: unchanged for A and B; Part C adds `pywebpush` (API) and a push handler in the existing
Serwist service worker.

**Storage**: new tables `events_eventnotice` (A), `events_eventinfo` (B), `events_follow` and
`events_pushsubscription` + `events_pushsent` (C). `accounts_roleassignment.role` gains `EDITOR`.

**Testing**: pytest (feed contents and version, unchanged reply, delayed and stale flags, notices rights, privacy),
node unit tests for the web's time and state helpers, i18n parity, eslint, tsc, `next build`; a local run with live,
scheduled and finished matches.

**Constraints**: constitution I (scoring stays offline-first; the hub only reads), II (public data: names, photos,
results only; contact phones only with consent), IV (polling stops when the page is hidden), V (English and Hindi,
notices bilingual like spec 020).

## Design

### Part A

- **Live feed** `GET /api/v1/festivals/{slug}/live/?v={version}`, public, for a published event:
  - `version`: a short hash of today's date and, for the event, the latest `updated_at` and count of matches,
    performances and notices. When `v` matches, the reply is `{"version": …, "unchanged": true}` (tiny).
  - `phase`: before / during / after / undated (spec 015 `phase_of`).
  - `notices`: the latest 20 not removed, newest first.
  - `live`: matches `IN_PROGRESS` and performances `PERFORMING`, each as a `LiveItem`.
  - `up_next`: up to 8 matches `SCHEDULED` with both sides known, by `scheduled_at` (unscheduled after, by round).
  - `just_finished`: up to 8 matches `COMPLETED`/`WALKOVER` (not byes), latest first.
  - `highlights`: groups whose winners were decided today (spec 015 `festival_winners`, filtered by date).
  - `LiveItem`: kind, id, module and category names (en + hi), module slug, round label, place, scheduled_at,
    status, `delayed` (scheduled 10+ minutes ago and not started), `stale` (live and unchanged for 20+ minutes),
    sides' names and photos, score summary and payload, template type, winner side; for performances: performer,
    title, order number, rank when published.
  - Cached 5 s in Redis per event (the version check is one query).
- **Notices**: `EventNotice` (festival, text, text_hi, important, module optional, author, created_at, edited_at,
  is_removed). `GET/POST /festivals/{slug}/notices/`, `PATCH/DELETE /notices/{id}/` (delete = removed). Rights: the
  event's Organizers (`can_manage_festival`) and global **Editors** (new role `EDITOR`).
- **Hub (web)**: `LiveHub` client component on the event Overview, above the activities:
  - before: countdown ("Starts in 3 days"), up next / schedule preview, notices.
  - during: notice band, Live now, Up next, Just finished, Today's highlights, quick links.
  - after: winners first (spec 015 grid), then just finished.
  - Polls every 15 s while visible with `?v=`; "Updated 10 s ago"; offline: keeps the last data, "Offline — last
    updated 11:02". Organizers and Editors see "Post a notice" (bilingual boxes, Important switch, activity).
- **Schedule (web)**: the Schedule sub-page gets filters (day, activity, place), state badges (Upcoming, Live,
  Finished with result, Delayed, Cancelled), a "Now" button and, for staff, a **Move** form (time and place) using
  the existing match update. Places come from the matches' `court_or_table` values (Part B adds named places).
- **Events index (US8)**: Live now cards show "4 matches live" (`live_counts` per live event in the home payload);
  search by name and filters by year and activity on the client.
- The event menu always shows Schedule while the event has matches; a **Notices** list sits on the Overview.

### Part B

- **TV mode** `/events/{slug}/tv`: a full-screen layer over the app shell; cycles every 12 s through Live now, Up
  next, Just finished, a running group's standings or bracket summary, today's medals, notices; an important notice
  interrupts for 30 s. Text 36 px and up, the logo and event name always shown, a clock. Its settings (screens,
  pinned screen, seconds) are kept on that computer (local storage), since one TV computer runs one screen; this
  replaces the spec's `TvScreenSetting` table. Uses the same live feed; no memory growth (one timer, replaced data).
- **Info** sub-page: `EventInfo` (one per event; bilingual texts): how to reach, map link, timings, facilities (food,
  water, first aid, parking), places list (name, where), Q&A list, contacts (name, role, phone only when "agreed to
  show" is ticked). Edited by Organizers and Editors on the Info page (`can_edit_event_info`). The places list feeds the schedule's place picker.

### Part C

- **Follow**: on the device (local storage list of registration ids and the event) and, for signed-in members, a
  `Follow` row per item. Members' own registrations count as followed. The hub shows **My event** on top.
- **Alerts**: `GET /api/v1/push/key/` (public key), `POST /api/v1/push/subscribe/` (endpoint, keys, event, followed
  ids), `POST /api/v1/push/unsubscribe/`. Sent with `pywebpush` after commit, in a background thread (no new
  container): important notices (event subscribers), a followed match going live, a followed match's result.
  "10 minutes before" alerts are checked when the live feed is read (at most once a minute per event). `PushSent`
  keeps one alert per subscription, match and kind (the grouping rule). Expired subscriptions (404/410) are removed.
  iPhone without the installed app: the button explains how to install.

## Risks

- Polling load: 15 s × visitors; the feed is cached 5 s and the unchanged reply is tiny.
- Alerts depend on the server keys (done, R36) and the browser; tested on Android Chrome first.
