"""Free phone alerts with Web Push (spec 019, Part C).

Alerts go straight from the API to the browsers' push services, after the change is saved, in a
background thread (no extra container). Each subscription gets one alert per key, e.g.
"live:<match>", so a match never alerts twice for the same thing. Expired subscriptions (404/410
from the push service) are removed.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import RoleAssignment
from events.models import (
    ControlAction,
    EventNotice,
    EventRegistration,
    Festival,
    Follow,
    Match,
    MatchFollow,
    MatchStep,
    PushSent,
    PushSubscription,
)
from events.services.final_score import is_missing

logger = logging.getLogger(__name__)

ACTIVE = [EventRegistration.Status.REGISTERED, EventRegistration.Status.CHECKED_IN]
DONE = (Match.Status.COMPLETED, Match.Status.WALKOVER)

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "live": "Playing now: {a} vs {b}",
        "come": "Please come: {a} vs {b}",
        "moved": "New time {time}: {a} vs {b}",
        "soon": "Starts soon, about {soon}: {a} vs {b}",
        "result": "Result: {a} vs {b}",
        "won": "{winner} won",
        "draw": "Draw",
        "notice": "Important notice",
    },
    "hi": {
        "live": "अभी खेल रहे हैं: {a} बनाम {b}",
        "come": "कृपया आइए: {a} बनाम {b}",
        "moved": "नया समय {time}: {a} बनाम {b}",
        "soon": "जल्द शुरू, लगभग {soon}: {a} बनाम {b}",
        "result": "परिणाम: {a} बनाम {b}",
        "won": "{winner} जीते",
        "draw": "बराबरी",
        "notice": "ज़रूरी सूचना",
    },
}


def enabled() -> bool:
    return bool(settings.WEBPUSH_VAPID_PUBLIC_KEY and settings.WEBPUSH_VAPID_PRIVATE_KEY)


def _lang(language: str) -> str:
    return "hi" if language == "hi" else "en"


def _pick(language: str, en: str, hi: str) -> str:
    return (hi or en) if language == "hi" else (en or hi)


def event_url(festival: Festival, language: str) -> str:
    prefix = "/hi" if language == "hi" else ""
    return f"{prefix}/events/{festival.slug}"


def own_registration_ids(member: Any, festival: Festival | None = None) -> set[str]:
    """A member's own active entries: solo ones and the teams they play in."""
    if member is None:
        return set()
    regs = EventRegistration.objects.filter(
        Q(member=member) | Q(team__members__member=member), status__in=ACTIVE
    )
    if festival is not None:
        regs = regs.filter(category__module__festival=festival)
    return {str(pk) for pk in regs.values_list("id", flat=True)}


def member_follow_ids(member: Any, festival: Festival | None = None) -> set[str]:
    if member is None:
        return set()
    follows = Follow.objects.filter(member=member)
    if festival is not None:
        follows = follows.filter(registration__category__module__festival=festival)
    return {str(pk) for pk in follows.values_list("registration_id", flat=True)}


def member_match_ids(member: Any, festival: Festival) -> set[str]:
    """Matches this member wants to hear of when they go live."""
    if member is None:
        return set()
    rows = MatchFollow.objects.filter(member=member, match__category__module__festival=festival)
    return {str(pk) for pk in rows.values_list("match_id", flat=True)}


def followed_ids(subscription: PushSubscription) -> set[str]:
    ids = {str(i) for i in (subscription.follows or [])}
    member = subscription.member
    return (
        ids
        | member_follow_ids(member, subscription.festival)
        | own_registration_ids(member, subscription.festival)
    )


def _send_one(subscription: PushSubscription, payload: dict[str, Any]) -> None:
    from pywebpush import WebPushException, webpush

    try:
        webpush(
            subscription_info={
                "endpoint": subscription.endpoint,
                "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
            },
            data=json.dumps(payload),
            vapid_private_key=settings.WEBPUSH_VAPID_PRIVATE_KEY,
            vapid_claims={"sub": settings.WEBPUSH_VAPID_SUBJECT or "mailto:admin@localhost"},
            ttl=3600,
            timeout=10,
        )
    except WebPushException as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        if code in (404, 410):
            subscription.delete()
        else:
            logger.warning("push failed with status %s", code)
    except Exception:  # noqa: BLE001  (an alert must never break the site)
        logger.warning("push failed", exc_info=True)


def deliver(
    subscriptions: Iterable[PushSubscription],
    key: str,
    build: Callable[[str], dict[str, Any]],
) -> int:
    """Send `build(language)` to each subscription that has not had `key` yet. Returns the count."""
    sent = 0
    for subscription in subscriptions:
        _, created = PushSent.objects.get_or_create(subscription=subscription, key=key)
        if not created:
            continue
        _send_one(subscription, build(_lang(subscription.language)))
        sent += 1
    return sent


def _run_later(job: Callable[[], None]) -> None:
    """Run `job` after the current save is committed, in the background (inline in tests)."""

    def run() -> None:
        try:
            job()
        except Exception:  # noqa: BLE001
            logger.warning("push job failed", exc_info=True)
        finally:
            if not settings.WEBPUSH_INLINE:
                connection.close()

    def start() -> None:
        if settings.WEBPUSH_INLINE:
            run()
        else:
            threading.Thread(target=run, daemon=True).start()

    transaction.on_commit(start)


def _game(match: Match, language: str) -> str:
    category = match.category
    module = category.module
    game = _pick(language, module.name, module.name_hi)
    group = _pick(language, category.name, category.name_hi)
    parts = [game, group if group and group != game else "", match.court_or_table]
    return " · ".join(p for p in parts if p)


def _clock(at: datetime | None) -> str:
    if at is None:
        return ""
    at = timezone.localtime(at, ZoneInfo(settings.COMMUNITY_TIME_ZONE))
    return f"{at.hour % 12 or 12}:{at.minute:02d}"


def _match_payload(
    match: Match, kind: str, language: str, *, own_page: bool = False
) -> dict[str, Any]:
    text = TEXTS[language]
    names = {
        "a": match.side_a_name,
        "b": match.side_b_name,
        "time": _clock(match.scheduled_at),
        "soon": _clock(match.soon_at),
    }
    body = _game(match, language)
    if kind == "result":
        if match.is_draw:
            body = f"{text['draw']} · {body}"
        elif match.winner_side in ("A", "B"):
            winner = match.side_a_name if match.winner_side == "A" else match.side_b_name
            body = f"{text['won'].format(winner=winner)} · {body}"
    festival = match.category.module.festival
    return {
        "title": text[kind].format(**names),
        "body": body,
        "url": event_url(festival, language) + (f"/matches/{match.id}" if own_page else ""),
        "tag": f"match:{match.id}",
    }


def match_subscribers(match: Match) -> list[PushSubscription]:
    sides = {str(i) for i in (match.side_a_registration_id, match.side_b_registration_id) if i}
    if not sides:
        return []
    festival = match.category.module.festival
    subs = PushSubscription.objects.filter(festival=festival).select_related("member", "festival")
    return [s for s in subs if followed_ids(s) & sides]


def waiting_for(match: Match) -> list[PushSubscription]:
    """Phones that turned on the alert of this one match."""
    subs = PushSubscription.objects.filter(festival=match.category.module.festival)
    members = set(MatchFollow.objects.filter(match=match).values_list("member_id", flat=True))
    return [s for s in subs if s.member_id in members or str(match.pk) in (s.matches or [])]


STILL = {"live": [Match.Status.IN_PROGRESS], "result": list(DONE)}


def notify_match(match_id: Any, kind: str, *, wait: int = 0, key: str = "") -> None:
    """Queue a "live" or "result" alert for the followers of a match's players. With `wait`
    seconds for Undo: it goes out only if it is still true then."""
    if not enabled():
        return

    def job() -> None:
        if wait and not settings.WEBPUSH_INLINE:
            time.sleep(wait)
        match = (
            Match.objects.select_related("category__module__festival").filter(id=match_id).first()
        )
        if match is None or match.category.module.festival.is_casual_bucket:
            return
        if wait and match.status not in STILL.get(kind, [match.status]):
            return
        alert = key or f"{kind}:{match.id}"
        if kind == "result" and not key:
            if is_missing(match.score_payload):
                return
            # Opened again: whoever heard a wrong result hears the right one too.
            again = match.steps.filter(kind=MatchStep.Kind.REOPEN).count()
            alert += f":{again}" if again else ""
        if kind == "live":
            # First these: their alert opens the match itself. Nobody gets two.
            deliver(
                waiting_for(match),
                alert,
                lambda language: _match_payload(match, kind, language, own_page=True),
            )
        deliver(
            match_subscribers(match),
            alert,
            lambda language: _match_payload(match, kind, language),
        )
        if kind == "live":
            from events.services.scoring_jobs import tell_live

            tell_live(match)

    _run_later(job)


def notify_soon(match_id: Any, begins: datetime, *, wait: int = 0) -> None:
    """An event admin announced it (spec 057): the phones of its players, of their followers and of
    everybody who chose this match ring once for each time that was announced."""
    if not enabled():
        return

    def job() -> None:
        if wait and not settings.WEBPUSH_INLINE:
            time.sleep(wait)
        match = (
            Match.objects.select_related("category__module__festival").filter(id=match_id).first()
        )
        if match is None or match.soon_at != begins or match.status != Match.Status.SCHEDULED:
            return  # Taken back, announced for another time, or on already.
        key = f"starts-soon:{match.id}:{begins:%d%H%M}"
        for phones, own_page in ((waiting_for(match), True), (match_subscribers(match), False)):
            deliver(
                phones,
                key,
                lambda language, own=own_page: _match_payload(
                    match, "soon", language, own_page=own
                ),
            )

    _run_later(job)


def notify_moved(action_id: Any, match_ids: list[Any], *, wait: int = 0) -> None:
    """Times were moved: one alert for each phone, about the first match it follows (spec 046)."""
    if not enabled() or not match_ids:
        return

    def job() -> None:
        if wait and not settings.WEBPUSH_INLINE:
            time.sleep(wait)
        if ControlAction.objects.filter(pk=action_id, undone_at__isnull=False).exists():
            return
        matches = Match.objects.filter(pk__in=match_ids).select_related(
            "category__module__festival"
        )
        for match in matches.order_by("scheduled_at"):
            deliver(
                match_subscribers(match),
                f"moved:{action_id}",
                lambda language, m=match: _match_payload(m, "moved", language),
            )

    _run_later(job)


def notify_notice(notice: EventNotice) -> None:
    """Queue an alert for an important notice to every phone that turned alerts on for the event."""
    if not enabled() or not notice.important:
        return
    notice_id = notice.id

    def job() -> None:
        item = EventNotice.objects.select_related("festival").filter(id=notice_id).first()
        if item is None or item.is_removed:
            return
        festival = item.festival

        def build(language: str) -> dict[str, Any]:
            title = _pick(language, festival.short_name, festival.short_name_hi) or _pick(
                language, festival.title, festival.title_hi
            )
            return {
                "title": f"{TEXTS[language]['notice']} · {title}"
                if title
                else TEXTS[language]["notice"],
                "body": _pick(language, item.text, item.text_hi),
                "url": event_url(festival, language),
                "tag": f"notice:{item.id}",
            }

        deliver(PushSubscription.objects.filter(festival=festival), f"notice:{item.id}", build)

    _run_later(job)


def something_new(kind: str, festival: Festival) -> None:
    """Remember that there is something to tell the staff of this event about."""
    cache.set(f"moc_community:{kind}-new:{festival.pk}", 1, 24 * 3600)


def time_to_tell(kind: str, festival: Festival, every: int) -> bool:
    """True when there is something new and the last alert of this kind is `every` seconds old.
    What came in between is told by the next call, which the live page makes."""
    fresh = f"moc_community:{kind}-new:{festival.pk}"
    if not enabled() or not cache.get(fresh):
        return False
    if not cache.add(f"moc_community:{kind}-told:{festival.pk}", 1, every):
        return False
    cache.delete(fresh)
    return True


def staff_phones(festival: Festival, *, editors: bool = False) -> list[PushSubscription]:
    """Phones of the people who run this event; with `editors` also of the site's Editors."""
    managers = Q(scope_festival_id__isnull=True) | Q(scope_festival_id=festival.pk)
    who = managers & Q(role__in=[RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER])
    if editors:
        who |= Q(role=RoleAssignment.Role.EDITOR, scope_festival_id__isnull=True)
    roles = RoleAssignment.objects.filter(who, scope_module_id__isnull=True)
    return list(
        PushSubscription.objects.filter(festival=festival, member_id__in=roles.values("member_id"))
    )


def event_admin_phones(festival: Festival, area: str = "") -> list[PushSubscription]:
    """Phones of the event admins at work, or only of those whose area this is (ADR 0016)."""
    roles = RoleAssignment.objects.filter(
        role=RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=festival.pk
    )
    if area:
        roles = roles.filter(area=area)
    return list(
        PushSubscription.objects.filter(festival=festival, member_id__in=roles.values("member_id"))
    )


def first_phones(festival: Festival, area: str, *, editors: bool = False) -> list[PushSubscription]:
    """Who hears of it first: the event admin of this area, else all of them, else the Organizers.
    The others hear of it when nobody deals with it (services/needs.py)."""
    return (
        event_admin_phones(festival, area)
        or event_admin_phones(festival)
        or staff_phones(festival, editors=editors)
    )


# --- signal receivers: a followed match going live or getting a result ---------------------------

from django.db.models.signals import post_init, post_save  # noqa: E402
from django.dispatch import receiver  # noqa: E402

FINISHED = {Match.Status.COMPLETED, Match.Status.WALKOVER}


@receiver(post_init, sender=Match)
def _remember_status(sender: type[Match], instance: Match, **kwargs: Any) -> None:
    instance._push_status = instance.status  # type: ignore[attr-defined]


@receiver(post_save, sender=Match)
def _match_saved(sender: type[Match], instance: Match, created: bool, **kwargs: Any) -> None:
    before = getattr(instance, "_push_status", None)
    now = instance.status
    instance._push_status = now  # type: ignore[attr-defined]
    if getattr(instance, "_push_quiet", False):
        return  # Quick control tells people itself, once the time for Undo has passed.
    if before == now and not created:
        return
    if now == Match.Status.IN_PROGRESS:
        notify_match(instance.id, "live")
    elif now in FINISHED and before not in FINISHED:
        notify_match(instance.id, "result")
