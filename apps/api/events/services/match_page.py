"""The two answers for the page of a match. A link in a message brings many people to one match at
the same moment, so each answer is made once for all of them. A save gives the match a new version,
and with that a new answer at once."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from core.kept import kept
from events.models import Match
from events.services.control_matches import own_words
from events.services.innings import player_names
from events.services.link_cards import of_match
from events.services.live_score import live_summary
from events.services.names import entry_name

# For what changes without a new version of the match, such as the name of a player.
KEPT_SECONDS = 10


def find(match_id: Any) -> Match | None:
    """Only so much of a match as says who may see it and which version it has."""
    return (
        Match.objects.filter(pk=match_id)
        .select_related("category__module__festival")
        .only("version", "status", "category__module__festival__is_published")
        .first()
    )


def kept_answer(match: Match, part: str, make: Callable[[Match], Any]) -> Any:
    """What `make` gives for the whole match."""

    def anew() -> Any:
        return make(
            Match.objects.select_related(
                "category__module__festival",
                "side_a_registration__member",
                "side_a_registration__team",
                "side_b_registration__member",
                "side_b_registration__team",
            ).get(pk=match.pk)
        )

    return kept(f"moc_community:match:{match.pk}:{match.version}:{part}", KEPT_SECONDS, anew)


def scorecard(match: Match) -> dict[str, Any]:
    festival = match.category.module.festival
    return {
        "match": match,
        "players": player_names(match),
        "side_a_name_hi": entry_name(match.side_a_registration)[1],
        "side_b_name_hi": entry_name(match.side_b_registration)[1],
        "words": "" if match.status == Match.Status.WALKOVER else own_words(match),
        "festival_title": festival.title,
        "festival_title_hi": festival.title_hi,
        "photo": of_match(match),
    }


def live(match: Match) -> dict[str, Any]:
    return live_summary(match, player_names(match))
