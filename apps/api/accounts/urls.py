"""URL patterns for Slice 01 accounts, profiles, directory, guests, and admin roles."""

from django.urls import path

from accounts.views import (
    AdminMemberDeleteView,
    AdminMemberListView,
    AdminMemberRestoreView,
    AdminMergeGuestView,
    AdminRoleAssignView,
    AdminRoleRevokeView,
    AuthSessionView,
    AuthStartView,
    ClaimGuestProfileView,
    DirectoryListView,
    GuestListCreateView,
    HistoryListView,
    LogoutView,
    MemberCheckView,
    MemberImportSampleView,
    MemberImportView,
    MyAvatarUploadView,
    MyProfileView,
)

urlpatterns = [
    path("auth/session/", AuthSessionView.as_view(), name="auth-session"),
    path("auth/start/", AuthStartView.as_view(), name="auth-start"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MyProfileView.as_view(), name="my-profile"),
    path("me/avatar/", MyAvatarUploadView.as_view(), name="my-avatar"),
    path("me/claim-profile/", ClaimGuestProfileView.as_view(), name="claim-guest-profile"),
    path("directory/", DirectoryListView.as_view(), name="community-directory"),
    path("members/", DirectoryListView.as_view(), name="find-samaj-people"),
    path("guests/", GuestListCreateView.as_view(), name="walkin-guests"),
    path("admin/members/", AdminMemberListView.as_view(), name="admin-members"),
    path("admin/members/check/", MemberCheckView.as_view(), name="admin-member-check"),
    path("admin/members/import/", MemberImportView.as_view(), name="admin-member-import"),
    path(
        "admin/members/import/sample/",
        MemberImportSampleView.as_view(),
        name="admin-member-import-sample",
    ),
    path(
        "admin/members/<uuid:member_id>/",
        AdminMemberDeleteView.as_view(),
        name="admin-member-delete",
    ),
    path(
        "admin/members/<uuid:member_id>/restore/",
        AdminMemberRestoreView.as_view(),
        name="admin-member-restore",
    ),
    path("admin/history/", HistoryListView.as_view(), name="admin-history"),
    path(
        "admin/guests/<uuid:guest_id>/merge/",
        AdminMergeGuestView.as_view(),
        name="admin-merge-guest",
    ),
    path("admin/roles/", AdminRoleAssignView.as_view(), name="admin-assign-role"),
    path("admin/roles/<uuid:role_id>/", AdminRoleRevokeView.as_view(), name="admin-revoke-role"),
]
