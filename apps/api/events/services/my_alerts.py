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
from events.services.push import own_registration_ids

Role = RoleAssignment.Role
Task = VolunteerRequest.Task

KINDS = [
    ("SCORE_NOW", "The match I score is live"),
    ("SCORE_NEXT", "A match I am going to score"),
    ("PLAY_NOW", "My own match is live"),
    ("PLAY_NEXT", "My own match begins soon"),
    ("NEEDS", "Things in Control that need me"),
    ("SCORERS", "People who want to score"),
    ("IN_TEAM", "I am in the team of volunteers"),
    ("CONTROLS", "I may do more now"),
    ("NEWS_POSTED", "My news is on the site"),
]
SOON = timedelta(hours=1)
FRESH = timedelta(days=3)  # An answer is news for this long.
MOST = 5
# How often an open page asks again, in seconds. Whoever waits for something asks more often.
OFTEN, SELDOM = 20, 90


def alerts_for(member: MemberProfile, *, needs: int = 0) -> dict[str, Any]:
    """`needs` is the number of the Control button, which the view knows."""
    festival = current_festival()
    items = _to_score(member)
    jobs = bool(items)
    waits = False
    if festival is not None:
        items += _to_play(member, festival)
        if needs:
            items.append(_line("NEEDS", "", festival, _control(festival), count=needs))
        if can_decide_volunteers(member, festival.pk):
            waits = True
            if asking := scoring_jobs.waiting_people(festival)["waiting"]:
                url = f"{_control(festival)}#scorers"
                items.append(_line("SCORERS", "", festival, url, count=asking))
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
        "practice": festival.is_practice,
    }


def _match_line(
    kind: str, festival: Festival, place: dict[str, Any], item: dict[str, Any], url: str
) -> dict[str, Any]:
    return _line(
        kind,
        item["id"],
        festival,
        url,
        at=item["planned_at"],
        game=place["module_name"],
        game_hi=place["module_name_hi"],
        place=place["name"],
        place_hi=place["name_hi"],
        side_a=item["side_a"],
        side_b=item["side_b"],
    )


def _open_items(festival: Festival, wanted: set[str]) -> list[tuple[dict[str, Any], Any]]:
    """The same matches, times and names as Control, from its short-lived copy."""
    if not wanted:
        return []
    places, _ = places_of(festival)
    return [(p, i) for p in places for i in p["items"] if i["id"] in wanted]


def _sorted(lines: list[dict[str, Any]], first: str) -> list[dict[str, Any]]:
    far = timezone.now() + timedelta(days=3650)
    return sorted(lines, key=lambda r: (r["kind"] != first, r["at"] or far))[:MOST]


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
            # The points page itself, without a search. A race has its places in Control.
            straight = live and item["kind"] == "MATCH"
            url = f"/work/score/{item['id']}" if straight else _control(festival)
            kind = "SCORE_NOW" if live else "SCORE_NEXT"
            out.append(_match_line(kind, festival, place, item, url))
    return _sorted(out, "SCORE_NOW")


def _to_play(member: MemberProfile, festival: Festival) -> list[dict[str, Any]]:
    mine = own_registration_ids(member, festival)
    if not mine:
        return []
    ids = Match.objects.filter(
        Q(side_a_registration__in=mine) | Q(side_b_registration__in=mine),
        status__in=[Match.Status.SCHEDULED, Match.Status.IN_PROGRESS],
        category__module__festival=festival,
    ).values_list("pk", flat=True)
    until: datetime = timezone.now() + SOON
    out = []
    for place, item in _open_items(festival, {str(pk) for pk in ids}):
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
                text=post.heading or post.line,
                text_hi=post.heading or post.line_hi,
            )
        )
    return out, offers
