from django.contrib import admin

from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    JudgeScore,
    Match,
    PerformanceEntry,
    RegistrationRequest,
    Team,
    TeamMember,
)


@admin.register(Festival)
class FestivalAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "status", "is_published", "is_casual_bucket", "start_date")
    list_filter = ("status", "is_published", "is_casual_bucket")
    search_fields = ("title", "slug", "venue")


@admin.register(ActivityModule)
class ActivityModuleAdmin(admin.ModelAdmin):
    list_display = ("name", "festival", "kind", "template_type", "display_order")
    list_filter = ("kind", "template_type")
    search_fields = ("name", "slug")


@admin.register(EventCategory)
class EventCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "module", "entry_type", "format", "registration_open")
    list_filter = ("entry_type", "format", "registration_open")


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "captain_member")


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ("team", "member", "guest_name", "role_label")


@admin.register(EventRegistration)
class EventRegistrationAdmin(admin.ModelAdmin):
    list_display = ("category", "member", "team", "status", "seed_number")
    list_filter = ("status",)


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ("category", "round_label", "status", "winner_side", "is_draw", "updated_at")
    list_filter = ("status", "is_draw")


@admin.register(PerformanceEntry)
class PerformanceEntryAdmin(admin.ModelAdmin):
    list_display = (
        "order_number",
        "category",
        "registration",
        "title_or_topic",
        "status",
        "computed_total_score",
        "final_rank",
    )
    list_filter = ("status",)
    search_fields = ("title_or_topic", "award_label")


@admin.register(JudgeScore)
class JudgeScoreAdmin(admin.ModelAdmin):
    list_display = ("entry", "judge_member", "total_score", "is_submitted", "updated_at")
    list_filter = ("is_submitted",)


@admin.register(RegistrationRequest)
class RegistrationRequestAdmin(admin.ModelAdmin):
    list_display = (
        "reference_code",
        "festival",
        "request_type",
        "status",
        "full_name",
        "created_at",
    )
    list_filter = ("status", "request_type")
    search_fields = ("reference_code", "full_name", "village_unit")
