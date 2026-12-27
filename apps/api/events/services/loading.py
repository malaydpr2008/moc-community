"""Games and groups with everything their serializers show, in a fixed number of questions.

Without this each group asks three times for its numbers and each game four times. A first download
made 2,000 questions that way, and the server answers only a few people at once.
"""

from __future__ import annotations

from typing import Any

from django.db.models import (
    Count,
    Exists,
    IntegerField,
    OuterRef,
    Prefetch,
    QuerySet,
    Subquery,
)
from django.db.models.functions import Coalesce

from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    JudgeScore,
    Match,
    PerformanceEntry,
)
from events.services.eligibility import ACTIVE


def _count(model: Any, **only: Any) -> Coalesce:
    rows = model.objects.filter(category=OuterRef("pk"), **only).order_by().values("category")
    return Coalesce(
        Subquery(rows.annotate(n=Count("pk")).values("n"), output_field=IntegerField()), 0
    )


def _on_now(model: Any, status: str) -> Exists:
    return Exists(model.objects.filter(category=OuterRef("pk"), status=status))


def with_numbers(groups: QuerySet[EventCategory]) -> QuerySet[EventCategory]:
    return groups.select_related("module__festival", "division").annotate(
        n_entries=_count(EventRegistration, status__in=ACTIVE),
        n_matches=_count(Match),
        n_performances=_count(PerformanceEntry),
        has_match_on=_on_now(Match, Match.Status.IN_PROGRESS),
        has_performer_on=_on_now(PerformanceEntry, PerformanceEntry.Status.PERFORMING),
    )


def with_groups(games: QuerySet[ActivityModule]) -> QuerySet[ActivityModule]:
    return (
        games.select_related("festival__info", "activity_type")
        .annotate(
            has_scores=Exists(JudgeScore.objects.filter(entry__category__module=OuterRef("pk")))
        )
        .prefetch_related(
            Prefetch("categories", queryset=with_numbers(EventCategory.objects.all()))
        )
    )


def groups_with_numbers(game: ActivityModule) -> list[EventCategory] | None:
    """The groups of a game that came through `with_groups`, else None."""
    if "categories" not in getattr(game, "_prefetched_objects_cache", {}):
        return None
    groups = list(game.categories.all())
    return groups if all(hasattr(g, "n_entries") for g in groups) else None
