"""Which API answers a phone may keep for use without internet (spec 027 FR-026/FR-035).

The service worker stores an ``/api/`` answer only when the server marks it ``public``. Everything
else, including every answer this module has never heard of, is sent as ``private, no-store``.
"""

from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

# "no-cache": the browser asks the server again each time it is online.
MAY_KEEP = "public, no-cache"
NEVER_KEEP = "private, no-store"

# The same public details for everybody, so a signed-in person may keep a copy too.
SAME_FOR_EVERYONE = frozenset(
    {
        "BracketTemplateListView",
        "CasualMatchDetailUpdateView",
        "CategoryDetailView",
        "CategoryStandingsView",
        "CurrentFestivalView",
        "DrawView",
        "FestivalAwardsView",
        "FestivalDetailView",
        "FestivalListCreateView",
        "FestivalLiveFeedView",
        "FestivalModuleDetailView",
        "FestivalNewsView",
        "FestivalNoticeListCreateView",
        "FestivalScheduleView",
        "FestivalSectionsView",
        "FestivalWinnersView",
        "HomeView",
        "InningsStatsView",
        "LibraryListView",
        "MatchDetailUpdateView",
        "MatchScorecardView",
        "NewsPostView",
        "ScheduleBreakListCreateView",
        "ScheduleTrackListCreateView",
        "SiteSettingsView",
        "StatsGameRankingView",
        "StatsRankingsView",
        "TeamGameListView",
        "WinnersListView",
    }
)
# One address, more detail for staff or the person concerned: only a visitor may keep a copy.
VISITORS_ONLY = frozenset(
    {
        "CasualMatchListCreateView",
        "CategoryPerformanceListCreateView",
        "CategoryRegistrationListCreateView",
        "FestivalFeedbackListCreateView",
        "FestivalInfoView",
        "FestivalOfflineBundleView",
        "FestivalParticipantSheetView",
        "FestivalTalentNominationOptionsView",
        "IntakeOptionsView",
        "PublicTeamView",
        "TeamDetailView",
        "TeamListView",
    }
)


def cache_rule(request: HttpRequest, response: HttpResponse) -> str:
    if request.method != "GET" or response.status_code != 200:
        return NEVER_KEEP
    match = getattr(request, "resolver_match", None)
    view = getattr(getattr(match, "func", None), "view_class", None) or getattr(
        getattr(match, "func", None), "cls", None
    )
    name = getattr(view, "__name__", "")
    if name in SAME_FOR_EVERYONE:
        return MAY_KEEP
    user = getattr(request, "user", None)
    if name in VISITORS_ONLY and not (user is not None and user.is_authenticated):
        return MAY_KEEP
    return NEVER_KEEP


class OfflineCopyMiddleware:
    """Put the rule on every API answer that does not already carry one."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if request.path.startswith("/api/") and not response.has_header("Cache-Control"):
            response["Cache-Control"] = cache_rule(request, response)
        return response
