"""URL routing for Slice 03 Events, Fixtures, Match Scoring & Casual APIs."""

from django.urls import path

from events.views import (
    CasualMatchDetailUpdateView,
    CasualMatchListCreateView,
    CategoryCulturalResultsView,
    CategoryDetailView,
    CategoryGenerateBracketView,
    CategoryGenerateRoundRobinView,
    CategoryJudgeSheetView,
    CategoryMatchCreateView,
    CategoryPerformanceListCreateView,
    CategoryPopulateLineupView,
    CategoryPublishWinnersView,
    CategoryRegistrationListCreateView,
    CategoryStandingsView,
    CategoryUnpublishWinnersView,
    CurrentFestivalView,
    FestivalDetailView,
    FestivalListCreateView,
    FestivalMakeCurrentView,
    FestivalModuleCreateView,
    FestivalModuleDetailView,
    FestivalOfflineBundleView,
    FestivalSectionsView,
    FestivalWinnersView,
    HomeView,
    MatchDetailUpdateView,
    ModuleCategoryCreateView,
    ModuleDetailUpdateDeleteView,
    ModulePresetListView,
    PerformanceDetailUpdateDeleteView,
    PerformanceJudgeScoreUpsertView,
    RegistrationUpdateView,
    StatsGameRankingView,
    StatsRankingsView,
    WorkAssignmentsView,
)

urlpatterns = [
    path("module-presets/", ModulePresetListView.as_view(), name="module-presets"),
    path("festivals/", FestivalListCreateView.as_view(), name="festival-list-create"),
    path("home/", HomeView.as_view(), name="home"),
    path("festivals/current/", CurrentFestivalView.as_view(), name="festival-current"),
    path("festivals/<slug:slug>/", FestivalDetailView.as_view(), name="festival-detail"),
    path(
        "festivals/<slug:slug>/make-current/",
        FestivalMakeCurrentView.as_view(),
        name="festival-make-current",
    ),
    path(
        "festivals/<slug:slug>/sections/",
        FestivalSectionsView.as_view(),
        name="festival-sections",
    ),
    path(
        "festivals/<slug:slug>/winners/",
        FestivalWinnersView.as_view(),
        name="festival-winners",
    ),
    path("stats/rankings/", StatsRankingsView.as_view(), name="stats-rankings"),
    path(
        "stats/rankings/<slug:module_slug>/",
        StatsGameRankingView.as_view(),
        name="stats-game-ranking",
    ),
    path(
        "festivals/<slug:slug>/offline-bundle/",
        FestivalOfflineBundleView.as_view(),
        name="festival-offline-bundle",
    ),
    path(
        "festivals/<slug:slug>/modules/",
        FestivalModuleCreateView.as_view(),
        name="festival-module-create",
    ),
    path(
        "festivals/<slug:slug>/modules/<slug:module_slug>/",
        FestivalModuleDetailView.as_view(),
        name="festival-module-detail",
    ),
    path(
        "modules/<uuid:module_id>/",
        ModuleDetailUpdateDeleteView.as_view(),
        name="module-detail",
    ),
    path(
        "modules/<uuid:module_id>/categories/",
        ModuleCategoryCreateView.as_view(),
        name="module-category-create",
    ),
    path(
        "categories/<uuid:category_id>/",
        CategoryDetailView.as_view(),
        name="category-detail",
    ),
    path(
        "categories/<uuid:category_id>/registrations/",
        CategoryRegistrationListCreateView.as_view(),
        name="category-registration-list-create",
    ),
    path(
        "registrations/<uuid:registration_id>/",
        RegistrationUpdateView.as_view(),
        name="registration-update",
    ),
    path(
        "categories/<uuid:category_id>/generate-bracket/",
        CategoryGenerateBracketView.as_view(),
        name="category-generate-bracket",
    ),
    path(
        "categories/<uuid:category_id>/generate-round-robin/",
        CategoryGenerateRoundRobinView.as_view(),
        name="category-generate-round-robin",
    ),
    path(
        "categories/<uuid:category_id>/standings/",
        CategoryStandingsView.as_view(),
        name="category-standings",
    ),
    path(
        "categories/<uuid:category_id>/matches/",
        CategoryMatchCreateView.as_view(),
        name="category-match-create",
    ),
    path("matches/<uuid:match_id>/", MatchDetailUpdateView.as_view(), name="match-detail"),
    path("casual/matches/", CasualMatchListCreateView.as_view(), name="casual-match-list-create"),
    path(
        "casual/matches/<uuid:match_id>/",
        CasualMatchDetailUpdateView.as_view(),
        name="casual-match-update",
    ),
    path("work/assignments/", WorkAssignmentsView.as_view(), name="work-assignments"),
    # Slice 04: Cultural Lineup, Judge Rubric & Winner Publication
    path(
        "categories/<uuid:category_id>/performances/",
        CategoryPerformanceListCreateView.as_view(),
        name="category-performance-list-create",
    ),
    path(
        "categories/<uuid:category_id>/populate-lineup/",
        CategoryPopulateLineupView.as_view(),
        name="category-populate-lineup",
    ),
    path(
        "performances/<uuid:entry_id>/",
        PerformanceDetailUpdateDeleteView.as_view(),
        name="performance-detail-update-delete",
    ),
    path(
        "categories/<uuid:category_id>/judge-sheet/",
        CategoryJudgeSheetView.as_view(),
        name="category-judge-sheet",
    ),
    path(
        "performances/<uuid:entry_id>/judge-score/",
        PerformanceJudgeScoreUpsertView.as_view(),
        name="performance-judge-score-upsert",
    ),
    path(
        "categories/<uuid:category_id>/cultural-results/",
        CategoryCulturalResultsView.as_view(),
        name="category-cultural-results",
    ),
    path(
        "categories/<uuid:category_id>/publish-winners/",
        CategoryPublishWinnersView.as_view(),
        name="category-publish-winners",
    ),
    path(
        "categories/<uuid:category_id>/unpublish-winners/",
        CategoryUnpublishWinnersView.as_view(),
        name="category-unpublish-winners",
    ),
]
