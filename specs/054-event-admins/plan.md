# Implementation Plan: Event admins

**Created**: 2026-12-23 | **Spec**: [spec.md](spec.md) | **Decision**: [ADR 0016](../../docs/adr/0016-event-admins.md)

## Roles with a time

`RoleAssignment` (accounts/0012) has `starts_at`, `ends_at`, `paused_at` and `area`. Its normal manager gives only roles that hold
now, so every existing check respects the end without a change. `RoleAssignment.everything` gives all rows, for pages that manage
roles. `accounts/role_time.py` judges a change from a phone by the time it was made. A stop (`paused_at`) counts at once.

New roles: `EVENT_ADMIN` and `MATCH_STARTER`. Neither is in an existing list of staff roles, so nothing opens by accident.

| Question | Where |
|---|---|
| When do the rights begin and end? | `events/services/event_days.py` |
| Which phase is it for this person? | `event_admin_phase` in `events/permissions.py`: `PREPARE`, `LIVE`, `CORRECT` or none |
| Naming, tasks, stopping, "what they did" | `events/services/event_admins.py` |
| Calling and late players | `events/services/match_day.py` |
| Who is told, and when | `events/services/needs.py`, called by the live page at most once a minute |

## Alerts

Steps after 0, 5 and 10 minutes on event days, and after 0, 3 and 24 hours before them. Each step sends at most one alert in five
minutes, about everything new. During a break nothing counts as late.

## Pages

`/work/events/<slug>/admins` is only for site admins, with the parts "choose" and "Everything at a glance" behind the `#` of the
address. Giving a task is part of the Volunteers page. Everything else is Control ([046](../046-quick-control/plan.md)).

## Practice event

`events/services/practice.py` makes one hidden event (`Festival.is_practice`) and copies the games of the current event. It has no pages
of its own but `/work/settings/practice`, so every change of the site is there too. "Start over" empties the same event and fills it
again (`empty_event` in `clean_up.py`), because event admins and alerts belong to the event. Two rules in the database keep it single and
hidden. Control itself starts the alerts, because nobody opens the public live page of a hidden event.
