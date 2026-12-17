"""URL routing for Slice 03 Events, Fixtures, Match Scoring & Casual APIs."""

from django.urls import path

from events.views import (
    CasualMatchDetailUpdateView,
    CasualMatchListCreateView,
    CategoryDetailView,
    CategoryGenerateBracketView,
    CategoryGenerateRoundRobinView,
    CategoryMatchCreateView,
    CategoryRegistrationListCreateView,
    CategoryStandingsView,
    FestivalDetailView,
    FestivalListCreateView,
    FestivalModuleCreateView,
    FestivalModuleDetailView,
    FestivalOfflineBundleView,
    MatchDetailUpdateView,
    ModuleCategoryCreateView,
    ModuleDetailUpdateDeleteView,
    ModulePresetListView,
    RegistrationUpdateView,
    WorkAssignmentsView,
)

urlpatterns = [
    path("module-presets/", ModulePresetListView.as_view(), name="module-presets"),
    path("festivals/", FestivalListCreateView.as_view(), name="festival-list-create"),
    path("festivals/<slug:slug>/", FestivalDetailView.as_view(), name="festival-detail"),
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
]
