from django.contrib import admin

from accounts.models import EmailOTPCode, MemberProfile, RoleAssignment, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "is_active", "is_staff", "is_superuser", "date_joined")
    search_fields = ("email",)


@admin.register(MemberProfile)
class MemberProfileAdmin(admin.ModelAdmin):
    list_display = (
        "full_name",
        "email",
        "age_group",
        "directory_opt_in",
        "is_guest_profile",
        "claim_code",
    )
    list_filter = ("directory_opt_in", "is_guest_profile", "age_group")
    search_fields = ("full_name", "email", "claim_code")


@admin.register(RoleAssignment)
class RoleAssignmentAdmin(admin.ModelAdmin):
    list_display = ("member", "role", "scope_festival_id", "scope_module_id", "created_at")
    list_filter = ("role",)


@admin.register(EmailOTPCode)
class EmailOTPCodeAdmin(admin.ModelAdmin):
    list_display = ("email", "expires_at", "attempts", "is_used", "created_at")
    list_filter = ("is_used",)
