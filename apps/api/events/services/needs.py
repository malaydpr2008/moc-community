"""ADR 0016: what needs somebody now, and who hears of it. First the event admin of the area, then
all of them, then the owner. Without event admins the Organizers hear of it at once.

Nothing here comes from the clock (ADR 0020): a match that is late or takes long asks nobody."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from django.core.cache import cache
from django.db.models import Min
from django.utils import timezone

from accounts.models import RoleAssignment
from events.models import (
    BracketTemplate,
    Draw,
    Festival,
    NewsPost,
    PushSubscription,
    VolunteerRequest,
)
from events.services import other_results, push
from events.services.control_board import places_of
from events.services.current import phase_of

Area = RoleAssignment.Area
Role = RoleAssignment.Role
# After how long the next ones are told: on the event days, and before them.
STEPS = {
    "during": (timedelta(0), timedelta(minutes=5), timedelta(minutes=10)),
    "before": (timedelta(0), timedelta(hours=3), timedelta(hours=24)),
}
QUIET = 5 * 60  # At most one alert per step in this time; it speaks of everything that waits.
AREAS = {
    "VOLUNTEERS": Area.PEOPLE,
    "GROUPS": Area.GAMES,
    "RESULTS": Area.GAMES,
    "WINNERS": Area.STAGE,
    "NEWS": Area.STAGE,
}

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "GROUPS": "All group matches are done: {what}",
        "RESULTS": "Two different results: {what}",
        "WINNERS": "The winners can be posted: {what}",
        "NEWS": "News waits for an OK",
        "VOLUNTEERS": "People want to help",
        "many": "{count} things need you",
        "body": "Tap to open Control.",
    },
    "hi": {
        "GROUPS": "ग्रुप के सभी मैच हो गए: {what}",
        "RESULTS": "दो अलग परिणाम: {what}",
        "WINNERS": "विजेता प्रकाशित कर सकते हैं: {what}",
        "NEWS": "समाचार मंज़ूरी के इंतज़ार में है",
        "VOLUNTEERS": "लोग सेवा देना चाहते हैं",
        "many": "{count} काम आपका इंतज़ार कर रहे हैं",
        "body": "कंट्रोल खोलने के लिए दबाएँ।",
    },
}


def _need(kind: str, key: Any, since: datetime, **more: Any) -> dict[str, Any]:
    return {
        "key": f"{kind}:{key}",
        "kind": kind,
        "area": AREAS[kind],
        "since": since,
        "place": "",
        "item_id": None,
        "module_id": None,
        "what": "",
        "what_hi": "",
        "count": 1,
        "results": [],
        **more,
    }


def _what(place: dict[str, Any], item: dict[str, Any] | None) -> tuple[str, str]:
    def line(suffix: str) -> str:
        game = place[f"module_name{suffix}"] or place["module_name"] or place["module_name_hi"]
        spot = place[f"name{suffix}"] or place["name"]
        sides = " – ".join(s for s in (item["side_a"], item["side_b"]) if s) if item else ""
        return ", ".join(p for p in (game, spot, sides) if p)

    return line(""), line("_hi")


def needs_of(festival: Festival, now: datetime | None = None) -> list[dict[str, Any]]:
    now = now or timezone.now()
    out: list[dict[str, Any]] = []
    waiting = VolunteerRequest.objects.filter(
        festival=festival,
        status=VolunteerRequest.Status.WAITING,
        member__deleted_at__isnull=True,
    )
    # Whoever only wants to score waits on the page "Scorers", not between the important things.
    asked = [
        r.asked_at
        for r in waiting
        if set(r.tasks) - set(r.approved_tasks or []) != {VolunteerRequest.Task.SCORER}
    ]
    if asked:
        since = min(asked)
        out.append(_need("VOLUNTEERS", since.isoformat(), since, count=len(asked)))
    news = NewsPost.objects.filter(festival=festival, state=NewsPost.State.WAITING)
    if count := news.count():
        since = news.aggregate(first=Min("created_at"))["first"]
        out.append(_need("NEWS", since.isoformat(), since, count=count))
    out += _results(festival)
    if phase_of(festival) != "during":
        return out

    places, _ = places_of(festival)
    for place in places:
        more = {"place": place["key"], "module_id": place["module_id"]}
        if place["winners_ready"]:
            what, what_hi = _what(place, None)
            since = _first_seen(f"WINNERS:{place['key']}", now)
            out.append(
                _need(
                    "WINNERS",
                    place["key"],
                    since,
                    **more,
                    item_id=place["category_id"],
                    what=what,
                    what_hi=what_hi,
                )
            )
    out += _groups_done(festival, now)
    return out


def _results(festival: Festival) -> list[dict[str, Any]]:
    """Two phones sent different results for one match: an admin looks at both."""
    out = []
    for match_id, rows in other_results.waiting(festival).items():
        match = rows[0].match
        module = match.category.module
        sides = f"{match.side_a_name} – {match.side_b_name}"
        name, name_hi = module.name or module.name_hi, module.name_hi or module.name
        out.append(
            _need(
                "RESULTS",
                match_id,
                rows[0].came_at,
                item_id=str(match_id),
                module_id=str(module.pk),
                what=", ".join(n for n in (name, match.court_or_table, sides) if n),
                what_hi=", ".join(n for n in (name_hi, match.court_or_table, sides) if n),
                results=other_results.side_by_side(rows),
            )
        )
    return out


def _first_seen(key: str, now: datetime) -> datetime:
    """For things that no field dates: when we first noticed them."""
    name = f"moc_community:need-seen:{key}"
    cache.add(name, now, 24 * 3600)
    return cache.get(name) or now


def _groups_done(festival: Festival, now: datetime) -> list[dict[str, Any]]:
    from events.services.draws import groups_progress

    out = []
    for draw in Draw.objects.filter(
        category__module__festival=festival,
        kind=BracketTemplate.Kind.GROUPS_KNOCKOUT,
        state=Draw.State.LOCKED,
    ).select_related("category__module"):
        progress = groups_progress(draw)
        if not progress["groups_done"] or progress["knockout_filled"]:
            continue
        category = draw.category
        module = category.module
        out.append(
            _need(
                "GROUPS",
                draw.pk,
                _first_seen(f"GROUPS:{draw.pk}", now),
                item_id=str(category.pk),
                module_id=str(module.pk),
                what=", ".join(n for n in (module.name or module.name_hi, category.name) if n),
                what_hi=", ".join(
                    n
                    for n in (module.name_hi or module.name, category.name_hi or category.name)
                    if n
                ),
            )
        )
    return out


# ---- Alerts --------------------------------------------------------------------------------


def tick(festival: Festival) -> None:
    """Called by the live page, at most once a minute for each event."""
    if not push.enabled() or not cache.add(f"moc_community:needs-tick:{festival.pk}", 1, 60):
        return
    phase = phase_of(festival)
    if phase not in STEPS:
        return
    now = timezone.now()
    needs = needs_of(festival, now)
    admins = bool(push.event_admin_phones(festival))
    for step, after in enumerate(STEPS[phase]):
        due = [n for n in needs if now - n["since"] >= after]
        if step == 0:
            # Volunteers and news have their own first alert, with the name and the line.
            due = [n for n in due if n["kind"] not in ("VOLUNTEERS", "NEWS")]
            for area in Area.values:
                mine = [n for n in due if n["area"] == area]
                _alert(
                    festival, f"0:{area}", mine, lambda area=area: push.first_phones(festival, area)
                )
        elif admins and step == 1:
            _alert(festival, "1", due, lambda: push.event_admin_phones(festival))
        elif step == 2:
            _alert(festival, "2", due, lambda: push.staff_phones(festival))


def _alert(
    festival: Festival,
    step: str,
    due: list[dict[str, Any]],
    phones: Callable[[], list[PushSubscription]],
) -> None:
    """One alert for everything new at this step. What comes meanwhile waits for the next."""

    def told(need: dict[str, Any]) -> str:
        return f"moc_community:need-told:{festival.pk}:{step}:{need['key']}"

    new = [n for n in due if cache.get(told(n)) is None]
    if not new or not cache.add(f"moc_community:needs-quiet:{festival.pk}:{step}", 1, QUIET):
        return
    for need in new:
        cache.set(told(need), 1, 24 * 3600)
    key = f"need:{step}:{timezone.now().timestamp()}"

    def build(language: str) -> dict[str, Any]:
        text = TEXTS[language]
        first = new[0]
        what = push._pick(language, first["what"], first["what_hi"])
        return {
            "title": text[first["kind"]].format(what=what)
            if len(new) == 1
            else text["many"].format(count=len(new)),
            "body": text["body"],
            "url": f"{'/hi' if language == 'hi' else ''}/work/events/{festival.slug}/control",
            "tag": f"needs:{festival.pk}",
        }

    push._run_later(lambda: push.deliver(phones(), key, build))
