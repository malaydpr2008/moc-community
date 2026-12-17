"""URL patterns for Slice 02 sync push/pull and Admin conflict review."""

from django.urls import path

from sync_engine.views import (
    ConflictListView,
    ConflictResolveView,
    SyncPullView,
    SyncPushView,
)

urlpatterns = [
    path("sync/push/", SyncPushView.as_view(), name="sync-push"),
    path("sync/pull/", SyncPullView.as_view(), name="sync-pull"),
    path("conflicts/", ConflictListView.as_view(), name="sync-conflicts-list"),
    path(
        "conflicts/<uuid:conflict_id>/resolve/",
        ConflictResolveView.as_view(),
        name="sync-conflicts-resolve",
    ),
]
