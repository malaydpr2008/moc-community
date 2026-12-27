"""Spec 056: what concerns one member right now, for the bell on every page.

Nothing is stored: each line is read from what is true at this moment, so it can never be out of
date and disappears by itself. Somebody who only watches has no lines.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.db.models import Q
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from events.models import Festival, Match, NewsPost, VolunteerRequest
from events.permissions import can_decide_volunteers
from events.services import scoring_jobs, volunteer_controls
from events.services.control_board import places_of
from events.services.current import current_festival
from events.services.push import member_match_ids, own_registration_ids

Role = RoleAssignment.Role
Task = VolunteerRequest.Task

KINDS = [
    ("SCORE_NOW", "The match I score is live"),
    ("SCORE_SOON", "The match I score begins in a few minutes"),
    ("SCORE_NEXT", "A match I am going to score"),
    ("CAN_SCORE", "A match that begins soon needs a scorer"),
    ("ASKED", "I asked to score a match that begins soon"),
    ("STARTS_SOON", "An event admin announced that a match starts soon"),
    ("PLAY_NOW", "My own match is live"),
    ("PLAY_NEXT", "My own match begins soon"),
    ("WATCH_NOW", "A match I wait for is live"),
    ("NEEDS", "Things in Control that need me"),
    ("SCORERS", "People who want to score, for each match they asked for"),
    ("IN_TEAM", "I am in the team of volunteers"),
    ("CONTROLS", "I may do more now"),
    ("NEWS_POSTED", "My news is on the site"),
]
SOON = timedelta(hours=1)
ANNOUNCED = timedelta(minutes=30)  # An announced match that nobody started leaves the bell then.
FRESH = timedelta(days=3)  # An answer is news for this long.
MOST = 5
MOST_ANNOUNCED = 8
# How often an open page asks again, in seconds. Whoever waits for something asks more often.
OFTEN, SELDOM = 20, 90


def alerts_for(member: MemberProfile, *, needs: int = 0) -> dict[str, Any]:
    """`needs` is the number of the Control button, which the view knows."""
    festival = current_festival()
    items = _to_score(member)
    jobs = bool(items)
    items += (looking := _needs_scorer(member))
    waits = bool(looking)
    if festival is not None:
        items += _announced(member, festival, {i["item_id"] for i in items})
        items += _to_play(member, festival, {i["item_id"] for i in items if i["mine"]})
        items += _to_watch(member, festival, {i["url"] for i in items})
        if needs:
            items.append(_line("NEEDS", "", festival, _control(festival), count=needs))
        if can_decide_volunteers(member, festival.pk):
            waits = True
            items += _wants_to_score(festival)
        answers, open_offer = _answers(member, festival)
        # Whoever has a match to score knows that they are in the team for scoring.
        items += [a for a in answers if not (jobs and a["words"] == [Task.SCORER])]
        waits = waits or open_offer
    return {"items": items, "again_in": OFTEN if jobs or waits else SELDOM}


def _control(festival: Festival) -> str:
    return f"/work/events/{festival.slug}/control"


def _line(kind: str, key: Any, festival: Festival, url: str, **more: Any) -> dict[str, Any]:
    """`id` changes when there is something new to say, so that the bell counts it again."""
    count = more.get("count", 0)
    return {
        "id": ":".join(str(p) for p in (kind, festival.pk, key, count or "") if p != ""),
        "kind": kind,
        "url": url,
        "count": count,
        "at": more.get("at"),
        "words": more.get("words", []),
        "text": more.get("text", ""),
        "text_hi": more.get("text_hi", ""),
        "game": more.get("game", ""),
        "game_hi": more.get("game_hi", ""),
        "place": more.get("place", ""),
        "place_hi": more.get("place_hi", ""),
        "side_a": more.get("side_a", ""),
        "side_b": more.get("side_b", ""),
        "event": festival.slug,
        "item_id": more.get("item_id"),
        "practice": festival.is_practice,
        "mine": more.get("mine", False),
    }


def _match_line(
    kind: str,
    festival: Festival,
    place: dict[str, Any],
    item: dict[str, Any],
    url: str,
    *,
    mine: bool = False,
    count: int = 0,
    new: str = "",
) -> dict[str, Any]:
    # Announced for another time is something new to say. So is a new request (`new`), also when
    # somebody else asked for this match before and left it.
    again = f":{item['soon_at']:%H%M}" if kind == "STARTS_SOON" else new and f":{new}"
    round_too = kind in ("STARTS_SOON", "SCORERS")
    return _line(
        kind,
        f"{item['id']}{again}",
        festival,
        url,
        at=item["soon_at"] or item["planned_at"],
        mine=mine,
        count=count,
        game=place["module_name"],
        game_hi=place["module_name_hi"],
        text=_and(item["group_name"], item["round_label"]) if round_too else "",
        text_hi=_and(
            item["group_name_hi"] or item["group_name"],
            item["round_label_hi"] or item["round_label"],
        )
        if round_too
        else "",
        place=place["name"],
        place_hi=place["name_hi"],
        # On a stage it is whoever performs now: a programme is known by its game and group.
        side_a="" if item["kind"] == "PROGRAMME" else item["side_a"],
        side_b=item["side_b"],
        item_id=item["id"],
    )


def _and(*parts: str) -> str:
    return ", ".join(p for p in parts if p)


def _open_items(festival: Festival, wanted: set[str]) -> list[tuple[dict[str, Any], Any]]:
    """The same matches, times and names as Control, from its short-lived copy."""
    if not wanted:
        return []
    places, _ = places_of(festival)
    return [(p, i) for p in places for i in p["items"] if i["id"] in wanted]


def _sorted(lines: list[dict[str, Any]], *first: str) -> list[dict[str, Any]]:
    far = timezone.now() + timedelta(days=3650)

    def rank(kind: str) -> int:
        return first.index(kind) if kind in first else len(first)

    return sorted(lines, key=lambda r: (rank(r["kind"]), r["at"] or far))[:MOST]


def _to_score(member: MemberProfile) -> list[dict[str, Any]]:
    """Matches this person scores, in any event: also in the practice event."""
    jobs: dict[UUID, set[str]] = defaultdict(set)
    for event_id, item_id in RoleAssignment.everything.filter(
        role=Role.MATCH_SCORER, member=member, ends_at__isnull=True, scope_item_id__isnull=False
    ).values_list("scope_festival_id", "scope_item_id"):
        jobs[event_id].add(str(item_id))
    out = []
    for festival in Festival.objects.filter(pk__in=jobs):
        for place, item in _open_items(festival, jobs[festival.pk]):
            live = item["status"] == "LIVE"
            # The page itself, without a search. A race has its places in Control.
            if item["kind"] == "PROGRAMME":
                url = f"/work/events/{festival.slug}/stage/{item['id']}"
            elif live and item["kind"] == "MATCH":
                url = f"/work/score/{item['id']}"
            else:
                url = _control(festival)
            kind = "SCORE_NOW" if live else "SCORE_SOON" if item["ready_at"] else "SCORE_NEXT"
            out.append(_match_line(kind, festival, place, item, url))
    return _sorted(out, "SCORE_NOW", "SCORE_SOON")


def _wants_to_score(festival: Festival) -> list[dict[str, Any]]:
    """For the admins: one line for each match somebody asked for, so that they read which one it is
    and answer with one tap. Who it is stands behind that tap. The rest is one number."""
    wanted = scoring_jobs.asked(festival)
    lines = _sorted(
        [
            _match_line(
                "SCORERS",
                festival,
                place,
                item,
                scoring_jobs.scorer_page(festival, item["id"]),
                count=len(wanted[item["id"]]),
                new=f"{max(r.asked_at for r in wanted[item['id']]).timestamp():.0f}",
            )
            for place, item in _open_items(festival, set(wanted))
        ]
    )
    shown = {i["item_id"] for i in lines}
    more = sum(len(rows) for key, rows in wanted.items() if key not in shown)
    if more := more + scoring_jobs.waiting_people(festival)["no_match"]:
        url = scoring_jobs.admin_page(festival)
        lines.append(_line("SCORERS", "", festival, url, count=more))
    return lines


def _needs_scorer(member: MemberProfile) -> list[dict[str, Any]]:
    """For volunteers who score: a match that begins soon and has nobody. Also in the practice
    event, so that it can be tried there."""
    out = []
    offers = VolunteerRequest.objects.filter(member=member).exclude(
        status=VolunteerRequest.Status.DECLINED
    )
    for festival in Festival.objects.filter(pk__in=offers.values("festival")):
        found = {str(m.pk): asked for m, asked in scoring_jobs.looking(festival, member)}
        for place, item in _open_items(festival, set(found)):
            kind = "ASKED" if found[item["id"]] else "CAN_SCORE"
            url = f"/events/{festival.slug}/volunteer"
            out.append(_match_line(kind, festival, place, item, url))
    return _sorted(out, "ASKED")


def _to_watch(member: MemberProfile, festival: Festival, shown: set[str]) -> list[dict[str, Any]]:
    """A match they turned the alert on for, while it is live."""
    wanted = member_match_ids(member, festival)
    out = []
    for place, item in _open_items(festival, wanted):
        url = f"/events/{festival.slug}/matches/{item['id']}"
        mine = {url, f"/work/score/{item['id']}"} & shown  # They play or score it themselves.
        if item["status"] == "LIVE" and not mine:
            out.append(_match_line("WATCH_NOW", festival, place, item, url))
    return _sorted(out, "WATCH_NOW")


def _own_matches(member: MemberProfile, festival: Festival) -> set[str]:
    mine = own_registration_ids(member, festival)
    if not mine:
        return set()
    ids = Match.objects.filter(
        Q(side_a_registration__in=mine) | Q(side_b_registration__in=mine),
        status__in=[Match.Status.SCHEDULED, Match.Status.IN_PROGRESS],
        category__module__festival=festival,
    ).values_list("pk", flat=True)
    return {str(pk) for pk in ids}


def _announced(
    member: MemberProfile, festival: Festival, shown: set[str | None]
) -> list[dict[str, Any]]:
    """ "Starts soon" for every member (spec 057), own matches first. Whoever scores one of them has
    a line for it already."""
    if festival.is_practice or not festival.is_published:
        return []
    now = timezone.now()
    rows = Match.objects.filter(
        category__module__festival=festival,
        status=Match.Status.SCHEDULED,
        aside_at__isnull=True,
        soon_at__gt=now - ANNOUNCED,
    ).values_list("pk", flat=True)
    wanted = {str(pk) for pk in rows} - shown
    own = _own_matches(member, festival) if wanted else set()
    out = [
        _match_line(
            "STARTS_SOON",
            festival,
            place,
            item,
            f"/events/{festival.slug}/matches/{item['id']}",
            mine=item["id"] in own,
        )
        for place, item in _open_items(festival, wanted)
        if item["soon_at"] and item["status"] == "READY"
    ]
    return sorted(out, key=lambda r: (not r["mine"], r["at"]))[:MOST_ANNOUNCED]


def _to_play(
    member: MemberProfile, festival: Festival, announced: set[str | None]
) -> list[dict[str, Any]]:
    ids = _own_matches(member, festival) - announced
    until: datetime = timezone.now() + SOON
    out = []
    for place, item in _open_items(festival, ids):
        live = item["status"] == "LIVE"
        if live or (item["planned_at"] and item["planned_at"] <= until):
            url = f"/events/{festival.slug}/matches/{item['id']}"
            kind = "PLAY_NOW" if live else "PLAY_NEXT"
            out.append(_match_line(kind, festival, place, item, url))
    return _sorted(out, "PLAY_NOW")


def _answers(member: MemberProfile, festival: Festival) -> tuple[list[dict[str, Any]], bool]:
    """Answers of the last days, and whether this person still waits for one. A "no" is not told
    here either: they read it on the volunteer page (spec 051)."""
    since = timezone.now() - FRESH
    out: list[dict[str, Any]] = []
    row = VolunteerRequest.objects.filter(festival=festival, member=member).first()
    offers = row is not None and row.status != VolunteerRequest.Status.DECLINED
    if (
        row is not None
        and row.status == VolunteerRequest.Status.APPROVED
        and row.decided_at
        and row.decided_at >= since
        and row.approved_tasks
    ):
        words = [t for t in Task.values if t in row.approved_tasks]
        url = f"/events/{festival.slug}/volunteer"
        key = row.decided_at.isoformat()
        out.append(_line("IN_TEAM", key, festival, url, words=words))
    new = [
        r
        for r in volunteer_controls.rows(festival).filter(member=member, created_at__gte=since)
        if not r.ends_at or r.ends_at > timezone.now()
    ]
    if new:
        have = {r.role for r in new}
        words = [c for c in volunteer_controls.CONTROLS if c in have]
        writes = have <= {Role.JOURNALIST, Role.TRUSTED_WRITER}
        url = f"/work/events/{festival.slug}/news/new" if writes else _control(festival)
        key = max(r.created_at for r in new).isoformat()
        out.append(_line("CONTROLS", key, festival, url, words=words))
    # Their own post that somebody else said yes to.
    news = (
        NewsPost.objects.filter(
            festival=festival, author=member, state=NewsPost.State.POSTED, decided_at__gte=since
        )
        .exclude(decided_by=member)
        .order_by("-decided_at")[:2]
    )
    for post in news:
        out.append(
            _line(
                "NEWS_POSTED",
                post.pk,
                festival,
                f"/events/{festival.slug}/news/{post.pk}",
                text=post.heading or post.heading_hi or post.line,
                text_hi=post.heading_hi or post.heading or post.line_hi,
            )
        )
    return out, offers
