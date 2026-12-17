"""URL patterns for Slice 01 accounts, profiles, directory, guests, and admin roles."""

from django.urls import path

from accounts.views import (
    AdminMemberListView,
    AdminMergeGuestView,
    AdminRoleAssignView,
    AdminRoleRevokeView,
    AuthSessionView,
    ClaimGuestProfileView,
    DirectoryListView,
    GuestListCreateView,
    LogoutView,
    MyAvatarUploadView,
    MyProfileView,
    OTPRequestView,
    OTPVerifyView,
)

urlpatterns = [
    path("auth/session/", AuthSessionView.as_view(), name="auth-session"),
    path("auth/otp/request/", OTPRequestView.as_view(), name="auth-otp-request"),
    path("auth/otp/verify/", OTPVerifyView.as_view(), name="auth-otp-verify"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MyProfileView.as_view(), name="my-profile"),
    path("me/avatar/", MyAvatarUploadView.as_view(), name="my-avatar"),
    path("me/claim-profile/", ClaimGuestProfileView.as_view(), name="claim-guest-profile"),
    path("directory/", DirectoryListView.as_view(), name="community-directory"),
    path("guests/", GuestListCreateView.as_view(), name="walkin-guests"),
    path("admin/members/", AdminMemberListView.as_view(), name="admin-members"),
    path(
        "admin/guests/<uuid:guest_id>/merge/",
        AdminMergeGuestView.as_view(),
        name="admin-merge-guest",
    ),
    path("admin/roles/", AdminRoleAssignView.as_view(), name="admin-assign-role"),
    path("admin/roles/<uuid:role_id>/", AdminRoleRevokeView.as_view(), name="admin-revoke-role"),
]
