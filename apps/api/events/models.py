"""Domain models for Festivals, Activity Modules, Categories, Teams, Registrations & Matches."""

from __future__ import annotations

import secrets
import uuid
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.text import slugify

# Addresses under /festivals/ and /events/ that an event slug must not take (spec 015).
RESERVED_FESTIVAL_SLUGS = {"current", "casual"}


class Festival(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        OPEN_FOR_REGISTRATION = "OPEN_FOR_REGISTRATION", "Open for digitization"
        REGISTRATION_CLOSED = "REGISTRATION_CLOSED", "Digitization closed"
        LIVE = "LIVE", "Live"
        COMPLETED = "COMPLETED", "Completed"
        ARCHIVED = "ARCHIVED", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Spec 020: each reader-facing text has an English field and a Hindi twin; one of the two is
    # required (checked by the serializers), and readers see their language, else the other one.
    title = models.CharField(max_length=160, blank=True)
    title_hi = models.CharField(max_length=160, blank=True, default="")
    slug = models.SlugField(max_length=160, unique=True)
    description = models.TextField(blank=True)
    description_hi = models.TextField(blank=True, default="")
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    venue = models.CharField(max_length=200, blank=True)
    venue_hi = models.CharField(max_length=200, blank=True, default="")
    is_published = models.BooleanField(default=False)
    is_casual_bucket = models.BooleanField(default=False)
    # Spec 054 story 5: made-up people, to try everything. The database never lets it go public.
    is_practice = models.BooleanField(default=False)
    # Spec 046 FR-008: when Control says late, and how much more than usual is too long.
    late_minutes = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1), MaxValueValidator(60)]
    )
    long_percent = models.PositiveSmallIntegerField(
        default=33, validators=[MinValueValidator(10), MaxValueValidator(200)]
    )
    # Spec 015: one event at a time is the "current" one shown in front; its cover and short name
    # are used by the home page, the menu and the event mini-site header.
    is_current = models.BooleanField(default=False)
    cover = models.ImageField(upload_to="festivals/", null=True, blank=True)
    short_name = models.CharField(max_length=40, blank=True, default="")
    short_name_hi = models.CharField(max_length=40, blank=True, default="")
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.DRAFT)

    class WhoCanJoin(models.TextChoices):
        MEMBERS = "MEMBERS", "Members join themselves"
        STAFF = "STAFF", "Only staff enter people"

    # Spec 011 Part B / Spec 022 FR-003: new events default to staff-entered lists.
    who_can_join = models.CharField(
        max_length=8, choices=WhoCanJoin.choices, default=WhoCanJoin.STAFF
    )
    # Spec 023: independent switch enabling the public no-login registration/correction form.
    public_intake_open = models.BooleanField(default=False)
    # Spec 024: per-person distinct activity limits (null = unlimited).
    max_sports_per_person = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        default=2,
        validators=[MinValueValidator(1), MaxValueValidator(50)],
    )
    max_cultural_per_person = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        # Spec 032 FR-013: no limit on cultural events unless an organizer sets one.
        default=None,
        validators=[MinValueValidator(1), MaxValueValidator(50)],
    )
    # Spec 033 FR-007: main games and cultural events together (null = unlimited).
    max_total_per_person = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        default=None,
        validators=[MinValueValidator(1), MaxValueValidator(50)],
    )
    entries_open_at = models.DateTimeField(null=True, blank=True)
    entries_close_at = models.DateTimeField(null=True, blank=True)
    # ADR 0017: the final lists are in; only a site Admin changes them and nobody withdraws.
    lists_locked = models.BooleanField(default=False)
    # Spec 032 FR-016: who runs the event, at the top of every document. Data, never code.
    organizer_name = models.CharField(max_length=200, blank=True, default="")
    organizer_name_hi = models.CharField(max_length=200, blank=True, default="")
    # The picture beside that name. The logo of the site is not used for it: it can be another's.
    organizer_logo = models.ImageField(upload_to="festivals/", null=True, blank=True)
    nominations_open = models.BooleanField(default=False)
    # Spec 051: tasks the organizers need nobody for (VolunteerRequest.Task); all of them: closed.
    volunteer_tasks_off = models.JSONField(default=list, blank=True)
    # Spec 041: hours, places and minutes, as they were set for the plan of the days.
    plan_settings = models.JSONField(default=dict, blank=True)
    # Spec 053: private. Only organizers and approved adult volunteers may ever get it.
    volunteer_group_link = models.CharField(max_length=200, blank=True, default="")
    nominations_close_at = models.DateTimeField(null=True, blank=True)
    nomination_instructions = models.TextField(blank=True, default="")
    nomination_instructions_hi = models.TextField(blank=True, default="")
    nomination_categories = models.JSONField(default=list, blank=True)
    # Spec 011 Part D: the New event helper's step (1-5) to come back to; 0 = set up.
    setup_step = models.PositiveSmallIntegerField(default=0)
    # Spec 011: the kind of event, from the library (null = not chosen).
    event_type = models.ForeignKey(
        "events.EventType",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="festivals",
    )
    created_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_festivals",
    )
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_casual_bucket"],
                condition=Q(is_casual_bucket=True),
                name="unique_single_casual_bucket",
            ),
            models.UniqueConstraint(
                fields=["is_current"],
                condition=Q(is_current=True),
                name="unique_single_current_festival",
            ),
            models.UniqueConstraint(
                fields=["is_practice"],
                condition=Q(is_practice=True),
                name="unique_single_practice_event",
            ),
            models.CheckConstraint(
                condition=Q(is_practice=False) | Q(is_published=False, is_current=False),
                name="practice_event_stays_hidden",
            ),
        ]

    def clean(self) -> None:
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date cannot be before start date."})

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            base = slugify(self.title)[:140] or "event"
            if base in RESERVED_FESTIVAL_SLUGS:
                base = f"{base}-event"
            candidate = base
            counter = 2
            while Festival.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base}-{counter}"
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    @property
    def display_title(self) -> str:
        return self.title or self.title_hi

    def __str__(self) -> str:
        return self.display_title


class ActivityModule(models.Model):
    class Kind(models.TextChoices):
        GAME = "GAME", "Game"
        CULTURAL = "CULTURAL", "Cultural"
        # Spec 032 FR-011: never counts toward a limit, no maximum, one open group.
        FUN = "FUN", "Fun game"
        OTHER = "OTHER", "Other"

    class TemplateType(models.TextChoices):
        SETS_POINTS = "SETS_POINTS", "Sets & Points"
        WIN_DRAW_LOSS = "WIN_DRAW_LOSS", "Win / Draw / Loss"
        CRICKET_INNINGS = "CRICKET_INNINGS", "Cricket Innings"
        GENERIC_SCORE = "GENERIC_SCORE", "Generic Score"
        JUDGE_RUBRIC = "JUDGE_RUBRIC", "Judge Rubric"
        PARTICIPATION = "PARTICIPATION", "Participation"

    class LiveStatus(models.TextChoices):
        UPCOMING = "UPCOMING", "Upcoming"
        LIVE = "LIVE", "Live"
        COMPLETED = "COMPLETED", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(Festival, on_delete=models.CASCADE, related_name="modules")
    name = models.CharField(max_length=120, blank=True)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    slug = models.SlugField(max_length=120)
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.GAME)
    template_type = models.CharField(
        max_length=32, choices=TemplateType.choices, default=TemplateType.SETS_POINTS
    )
    template_config = models.JSONField(default=dict, blank=True)
    rules_summary = models.TextField(blank=True)
    rules_summary_hi = models.TextField(blank=True, default="")
    display_order = models.PositiveIntegerField(default=0)
    # Spec 028: per-activity deadline, cap exemption and the questions of the form.
    entries_close_at = models.DateTimeField(null=True, blank=True)
    counts_toward_cap = models.BooleanField(default=True)
    # Spec 032 FR-015: an organizer can keep a game off the public sign-up form.
    on_entry_form = models.BooleanField(default=True)
    intake_prompts = models.JSONField(default=list, blank=True)
    rules_declaration_required = models.BooleanField(default=False)
    rules_declaration_text = models.CharField(max_length=300, blank=True, default="")
    rules_declaration_text_hi = models.CharField(max_length=300, blank=True, default="")
    # Spec 024: operational "Mark Live" switch governing public spotlight & active editing.
    live_status = models.CharField(
        max_length=16, choices=LiveStatus.choices, default=LiveStatus.UPCOMING
    )
    live_started_at = models.DateTimeField(null=True, blank=True)
    live_ended_at = models.DateTimeField(null=True, blank=True)
    live_updated_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="live_status_updates",
    )
    # Spec 011: the library activity this was made from. Its rules were copied, so later
    # library changes don't change this event.
    activity_type = models.ForeignKey(
        "events.ActivityType",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="modules",
    )
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["festival", "slug"], name="unique_module_slug_per_festival"
            ),
        ]

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            base = slugify(self.name)[:100] or "game"
            candidate = base
            counter = 2
            while (
                ActivityModule.objects.filter(festival=self.festival, slug=candidate)
                .exclude(pk=self.pk)
                .exists()
            ):
                candidate = f"{base}-{counter}"
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    @property
    def display_name(self) -> str:
        return self.name or self.name_hi

    def __str__(self) -> str:
        return f"{self.festival.display_title} — {self.display_name}"


class EventCategory(models.Model):
    class EntryType(models.TextChoices):
        SOLO = "SOLO", "Solo"
        DOUBLES = "DOUBLES", "Doubles"
        TEAM = "TEAM", "Team"
        GROUP = "GROUP", "Group"

    class Format(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        KNOCKOUT = "KNOCKOUT", "Knockout"
        ROUND_ROBIN = "ROUND_ROBIN", "Round-Robin"
        GROUPS_KNOCKOUT = "GROUPS_KNOCKOUT", "Groups, then knockout"
        DIRECT_PODIUM = "DIRECT_PODIUM", "Direct Podium / Heats"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    module = models.ForeignKey(ActivityModule, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=120, blank=True)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    entry_type = models.CharField(max_length=16, choices=EntryType.choices, default=EntryType.SOLO)
    format = models.CharField(max_length=16, choices=Format.choices, default=Format.MANUAL)
    age_group_filter = models.CharField(max_length=32, blank=True)
    gender_filter = models.CharField(max_length=32, blank=True)
    # Spec 022: snapshot limits copied from combined CategoryModule building blocks.
    age_min = models.PositiveIntegerField(null=True, blank=True)
    age_max = models.PositiveIntegerField(null=True, blank=True)
    module_signature = models.CharField(max_length=200, blank=True, default="")
    source_modules = models.ManyToManyField(
        "events.CategoryModule",
        blank=True,
        related_name="categories",
    )
    # Spec 011: the library group (who fits). Null = only the old filters above.
    division = models.ForeignKey(
        "events.Division",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="categories",
    )
    max_participants = models.PositiveIntegerField(null=True, blank=True)
    # Spec 017: team entries. Null = no lower limit / the team game's usual numbers.
    squad_min = models.PositiveIntegerField(null=True, blank=True)
    squad_max = models.PositiveIntegerField(null=True, blank=True)
    playing = models.PositiveIntegerField(null=True, blank=True)
    registration_open = models.BooleanField(default=True)
    winners_published = models.BooleanField(default=False)
    winners_published_at = models.DateTimeField(null=True, blank=True)
    # Spec 030: Stage Calling Queue lock & session metadata.
    calling_queue_locked = models.BooleanField(default=False)
    calling_queue_locked_at = models.DateTimeField(null=True, blank=True)
    calling_session_starts_at = models.DateTimeField(null=True, blank=True)
    calling_slot_duration_minutes = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(180)],
    )
    calling_stage_label = models.CharField(max_length=120, blank=True, default="")
    calling_stage_label_hi = models.CharField(max_length=120, blank=True, default="")
    # Spec 062: a stage programme begins and ends by a tap of its scorer or an admin.
    stage_started_at = models.DateTimeField(null=True, blank=True)
    stage_over_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "name"]

    @property
    def display_name(self) -> str:
        return self.name or self.name_hi

    @property
    def is_stage(self) -> bool:
        """One after the other on a stage, without places (spec 062). A group that ends with first,
        second and third place is a race, whatever the style of its game."""
        styles = ActivityModule.TemplateType
        return self.format != self.Format.DIRECT_PODIUM and self.module.template_type in (
            styles.JUDGE_RUBRIC,
            styles.PARTICIPATION,
        )

    def __str__(self) -> str:
        return f"{self.module.display_name} — {self.display_name}"


class Team(models.Model):
    """One entry's squad in one group. Spec 017: copied from a lasting team when it enters."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.ForeignKey(EventCategory, on_delete=models.CASCADE, related_name="teams")
    lasting_team = models.ForeignKey(
        "events.LastingTeam",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="entry_squads",
    )
    name = models.CharField(max_length=120)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    captain_member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="captained_teams",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class TeamMember(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="members")
    member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="team_memberships",
    )
    guest_name = models.CharField(max_length=120, blank=True)
    role_label = models.CharField(max_length=60, blank=True)
    # Spec 017: team-role codes from the team game (e.g. ["captain", "keeper"]).
    roles = models.JSONField(default=list, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(member__isnull=False) | ~Q(guest_name=""),
                name="team_member_requires_member_or_guest_name",
            ),
        ]

    @property
    def display_name(self) -> str:
        if self.member is not None:
            return self.member.full_name
        return self.guest_name

    def __str__(self) -> str:
        return f"{self.team.name}: {self.display_name}"


class TeamGame(models.Model):
    """Spec 017: a game played by lasting teams, with its team roles (data, not code)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    name_hi = models.CharField(max_length=120, blank=True, default="")
    # [{"code": "captain", "en": "Captain", "hi": "कप्तान", "one": true}, ...]
    roles = models.JSONField(default=list, blank=True)
    playing = models.PositiveIntegerField(default=11)
    squad_max = models.PositiveIntegerField(default=15)
    active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self) -> str:
        return self.name or self.name_hi


class LastingTeam(models.Model):
    """Spec 017: a team that keeps its squad across events, run by its team manager."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    game = models.ForeignKey(TeamGame, on_delete=models.PROTECT, related_name="teams")
    name = models.CharField(max_length=120)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    name_hi = models.CharField(max_length=120, blank=True, default="")
    short_name = models.CharField(max_length=12, blank=True, default="")
    slug = models.SlugField(max_length=140, unique=True)
    logo = models.ImageField(upload_to="teams/", null=True, blank=True)
    colour = models.CharField(max_length=9, blank=True, default="")
    area = models.CharField(max_length=120, blank=True, default="")
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teams_started",
    )
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            base = slugify(self.name)[:120] or "team"
            candidate, counter = base, 2
            while LastingTeam.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base}-{counter}"
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class LastingTeamPlayer(models.Model):
    """Spec 017: a person in a lasting team's squad; `left_at` set when they leave."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey(LastingTeam, on_delete=models.CASCADE, related_name="players")
    member = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.CASCADE, related_name="lasting_teams"
    )
    roles = models.JSONField(default=list, blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["team", "member"],
                condition=Q(left_at__isnull=True),
                name="one_open_squad_place_per_person",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.team.name}: {self.member.full_name}"


class EventRegistration(models.Model):
    class Status(models.TextChoices):
        REGISTERED = "REGISTERED", "Digitized"
        CHECKED_IN = "CHECKED_IN", "Checked In"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"
        DISQUALIFIED = "DISQUALIFIED", "Disqualified"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.ForeignKey(
        EventCategory, on_delete=models.CASCADE, related_name="registrations"
    )
    member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="event_registrations",
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="registrations",
    )
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.REGISTERED)
    seed_number = models.PositiveIntegerField(null=True, blank=True)
    performance_title = models.CharField(max_length=200, blank=True, default="")
    # Spec 023: explicit "Looking for a partner" flag on unpaired DOUBLES entries (member set).
    needs_partner = models.BooleanField(default=False)
    requested_partner_name = models.CharField(max_length=150, blank=True, default="")
    # Spec 025: staff-only operational remarks (never exposed in public APIs or public exports).
    notes = models.TextField(blank=True, default="")
    # Spec 028: custom intake prompt answers (staff/owner unless prompt.is_public) & declaration.
    custom_intake_responses = models.JSONField(default=dict, blank=True)
    rules_declaration_accepted_at = models.DateTimeField(null=True, blank=True)
    registered_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_registrations",
    )
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["seed_number", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(member__isnull=False) & Q(team__isnull=True))
                | (Q(member__isnull=True) & Q(team__isnull=False)),
                name="registration_exactly_one_of_member_or_team",
            ),
            models.UniqueConstraint(
                fields=["category", "member"],
                condition=Q(member__isnull=False, status__in=["REGISTERED", "CHECKED_IN"]),
                name="unique_active_solo_registration_per_category",
            ),
            models.UniqueConstraint(
                fields=["category", "team"],
                condition=Q(team__isnull=False, status__in=["REGISTERED", "CHECKED_IN"]),
                name="unique_active_team_registration_per_category",
            ),
            models.CheckConstraint(
                condition=Q(needs_partner=False) | Q(member__isnull=False),
                name="needs_partner_requires_member",
            ),
        ]
        indexes = [
            models.Index(
                fields=["category", "needs_partner"],
                condition=Q(needs_partner=True),
                name="idx_reg_cat_needs_partner",
            ),
        ]

    @property
    def display_name(self) -> str:
        if self.team is not None:
            return self.team.name
        if self.member is not None:
            return self.member.full_name
        return "TBD"

    def __str__(self) -> str:
        return f"{self.category.display_name}: {self.display_name}"


class MatchLineup(models.Model):
    """Spec 017 Part C: one side's playing players (batting order), captain and keeper."""

    class Side(models.TextChoices):
        A = "A", "A"
        B = "B", "B"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    match = models.ForeignKey("events.Match", on_delete=models.CASCADE, related_name="lineups")
    side = models.CharField(max_length=1, choices=Side.choices)
    players = models.JSONField(default=list, blank=True)  # member ids, in order
    captain = models.UUIDField(null=True, blank=True)
    keeper = models.UUIDField(null=True, blank=True)
    updated_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["match", "side"], name="one_lineup_per_match_side"),
        ]

    def __str__(self) -> str:
        return f"{self.match_id} {self.side}: {len(self.players)}"


class BracketTemplate(models.Model):
    """Spec 012: a bracket shape kept as data (starter templates come from a data migration)."""

    class Kind(models.TextChoices):
        KNOCKOUT = "KNOCKOUT", "Knockout"
        LEAGUE = "LEAGUE", "League"
        GROUPS_KNOCKOUT = "GROUPS_KNOCKOUT", "Groups, then knockout"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    name_hi = models.CharField(max_length=120, blank=True, default="")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    # places (null = fits any number), min_entries, max_entries, third_place, groups, advance,
    # crossover [["A1", "B2"], ...],
    # round_names [{"en": "Final", "hi": "फ़ाइनल"}, ...] counted back from the final.
    structure = models.JSONField(default=dict, blank=True)
    is_starter = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=100)
    created_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bracket_templates",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self) -> str:
        return self.name or self.name_hi


class Draw(models.Model):
    """Spec 012: a group's draw: a copy of the template, slot placements, then locked matches."""

    class State(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        LOCKED = "LOCKED", "Locked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.OneToOneField(EventCategory, on_delete=models.CASCADE, related_name="draw")
    template = models.ForeignKey(
        BracketTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name="draws"
    )
    kind = models.CharField(max_length=16, choices=BracketTemplate.Kind.choices)
    template_name = models.CharField(max_length=120, blank=True, default="")
    template_name_hi = models.CharField(max_length=120, blank=True, default="")
    structure = models.JSONField(default=dict, blank=True)
    places = models.PositiveIntegerField(default=0)
    # Each slot: a registration id (str), "BYE", or None (empty).
    slots = models.JSONField(default=list, blank=True)
    groups = models.JSONField(default=dict, blank=True)
    # Log of fills: {"how": "hand" | "seeding" | "lots", "by": name, "at": iso, "order": [ids]}.
    fills = models.JSONField(default=list, blank=True)
    state = models.CharField(max_length=8, choices=State.choices, default=State.DRAFT)
    locked_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="locked_draws",
    )
    locked_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Draw: {self.category}"


class Match(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        WALKOVER = "WALKOVER", "Walkover"
        CANCELLED = "CANCELLED", "Cancelled"

    class Side(models.TextChoices):
        NONE = "", "None"
        A = "A", "Side A"
        B = "B", "Side B"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.ForeignKey(EventCategory, on_delete=models.CASCADE, related_name="matches")
    draw = models.ForeignKey(
        Draw, on_delete=models.SET_NULL, null=True, blank=True, related_name="matches"
    )
    # Spec 012: "" (plain), GROUP, KNOCKOUT, THIRD (the 3rd-place match).
    stage = models.CharField(max_length=10, blank=True, default="")
    group_label = models.CharField(max_length=8, blank=True, default="")
    round_label = models.CharField(max_length=64, default="Match")
    round_label_hi = models.CharField(max_length=64, blank=True, default="")
    round_number = models.PositiveIntegerField(default=1)
    bracket_position = models.PositiveIntegerField(null=True, blank=True)
    next_match = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="previous_matches",
    )
    next_match_slot = models.CharField(
        max_length=1, choices=Side.choices, default=Side.NONE, blank=True
    )
    scheduled_at = models.DateTimeField(null=True, blank=True)
    court_or_table = models.CharField(max_length=64, blank=True)
    side_a_registration = models.ForeignKey(
        EventRegistration,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="matches_as_side_a",
    )
    side_b_registration = models.ForeignKey(
        EventRegistration,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="matches_as_side_b",
    )
    side_a_label = models.CharField(max_length=120, blank=True)
    side_b_label = models.CharField(max_length=120, blank=True)
    score_payload = models.JSONField(default=dict, blank=True)
    winner_registration = models.ForeignKey(
        EventRegistration,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="matches_won",
    )
    winner_side = models.CharField(
        max_length=1, choices=Side.choices, default=Side.NONE, blank=True
    )
    is_draw = models.BooleanField(default=False)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.SCHEDULED)
    notes = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_matches",
    )
    # Spec 046: set by quick control. `aside_at`: nobody came, so the next match goes first.
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    aside_at = models.DateTimeField(null=True, blank=True)
    # Spec 056: "Get ready" was tapped a few minutes before play. The match looks for a scorer.
    ready_at = models.DateTimeField(null=True, blank=True)
    # Spec 057: "Starts soon" was announced. About when the match begins.
    soon_at = models.DateTimeField(null=True, blank=True)
    # Spec 018: one Scorer edits the scorecard at a time (others may take it over).
    scoring_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    scoring_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["round_number", "bracket_position", "-updated_at"]

    @property
    def side_a_name(self) -> str:
        if self.side_a_registration is not None:
            return self.side_a_registration.display_name
        if not self.side_a_label and self.score_payload and self.score_payload.get("bye"):
            return "BYE"  # Two BYEs met: nobody comes out of this match.
        return self.side_a_label or "TBD"

    @property
    def side_b_name(self) -> str:
        if self.side_b_registration is not None:
            return self.side_b_registration.display_name
        if self.score_payload and self.score_payload.get("bye"):
            return "BYE"
        return self.side_b_label or "TBD"

    def __str__(self) -> str:
        sides = f"{self.side_a_name} vs {self.side_b_name}"
        return f"{self.category.display_name} [{self.round_label}]: {sides}"


class PerformanceEntry(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        UP_NEXT = "UP_NEXT", "Up Next"
        PERFORMING = "PERFORMING", "Performing"
        COMPLETED = "COMPLETED", "Completed"
        ABSENT = "ABSENT", "Absent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.ForeignKey(
        EventCategory, on_delete=models.CASCADE, related_name="performances"
    )
    registration = models.ForeignKey(
        EventRegistration, on_delete=models.CASCADE, related_name="performance_entries"
    )
    title_or_topic = models.CharField(max_length=200, blank=True, default="")
    order_number = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.SCHEDULED)
    computed_total_score = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    final_rank = models.PositiveIntegerField(null=True, blank=True)
    award_label = models.CharField(max_length=120, blank=True, default="")
    remarks = models.TextField(blank=True, default="")
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order_number", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["category", "registration"],
                name="unique_performance_per_registration_in_category",
            ),
        ]

    def clean(self) -> None:
        if self.registration_id and self.category_id:
            if self.registration.category_id != self.category_id:
                raise ValidationError({"registration": "Entry must belong to the same category."})

    @property
    def performer_name(self) -> str:
        return self.registration.display_name

    def __str__(self) -> str:
        return f"#{self.order_number} {self.performer_name} ({self.category.display_name})"


class JudgeScore(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entry = models.ForeignKey(
        PerformanceEntry, on_delete=models.CASCADE, related_name="judge_scores"
    )
    judge_member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.CASCADE,
        related_name="judge_scores",
    )
    criterion_scores = models.JSONField(default=dict, blank=True)
    total_score = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal("0.00"))
    comment = models.TextField(blank=True, default="")
    is_submitted = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["entry__order_number", "updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["entry", "judge_member"],
                name="unique_judge_score_per_entry_and_judge",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.judge_member.full_name} → {self.entry.performer_name}: {self.total_score}"


class EventNotice(models.Model):
    """Spec 019: a short live notice on the event page ("Lunch break till 2 pm"), bilingual."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(Festival, on_delete=models.CASCADE, related_name="notices")
    # Spec 028: optional circular number and bilingual titles for full-length official circulars.
    circular_number = models.CharField(max_length=40, blank=True, default="")
    title = models.CharField(max_length=160, blank=True, default="")
    title_hi = models.CharField(max_length=160, blank=True, default="")
    text = models.TextField(max_length=3000, blank=True, default="")
    text_hi = models.TextField(max_length=3000, blank=True, default="")
    important = models.BooleanField(default=False)
    module = models.ForeignKey(
        ActivityModule, on_delete=models.SET_NULL, null=True, blank=True, related_name="notices"
    )
    author = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="event_notices",
    )
    is_removed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return (self.text or self.text_hi)[:60]


class EventInfo(models.Model):
    """Spec 019 US7: the event's help desk (reach, places, timings, facilities, Q&A, contacts).

    Texts are bilingual (spec 020). Lists are JSON:
    places [{name, name_hi, where, where_hi}], qa [{q, q_hi, a, a_hi}],
    contacts [{name, role, role_hi, phone, show_phone}]; a phone is public only with show_phone.
    """

    festival = models.OneToOneField(Festival, on_delete=models.CASCADE, related_name="info")
    how_to_reach = models.TextField(blank=True, default="")
    how_to_reach_hi = models.TextField(blank=True, default="")
    map_link = models.URLField(max_length=500, blank=True, default="")
    timings = models.TextField(blank=True, default="")
    timings_hi = models.TextField(blank=True, default="")
    facilities = models.TextField(blank=True, default="")
    facilities_hi = models.TextField(blank=True, default="")
    places = models.JSONField(default=list, blank=True)
    qa = models.JSONField(default=list, blank=True)
    contacts = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Info: {self.festival.display_title}"

    @property
    def has_content(self) -> bool:
        texts = [self.how_to_reach, self.how_to_reach_hi, self.map_link, self.timings]
        texts += [self.timings_hi, self.facilities, self.facilities_hi]
        return any(t.strip() for t in texts) or bool(self.places or self.qa or self.contacts)


class Follow(models.Model):
    """A member following a player or team (one registration) to see them in My event (spec 019)."""

    member = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.CASCADE, related_name="follows"
    )
    registration = models.ForeignKey(
        EventRegistration, on_delete=models.CASCADE, related_name="followers"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["member", "registration"], name="unique_follow")
        ]


class MatchFollow(models.Model):
    """Spec 056: "tell me when this match goes live"."""

    member = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.CASCADE, related_name="match_follows"
    )
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="followers")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["member", "match"], name="unique_match_follow")
        ]


class PushSubscription(models.Model):
    """One browser that turned on phone alerts for one event (Web Push, spec 019).

    `follows` holds the registration ids followed on that device; a signed-in member's follows and
    own entries are added when alerts are sent.
    """

    festival = models.ForeignKey(
        Festival, on_delete=models.CASCADE, related_name="push_subscriptions"
    )
    endpoint = models.URLField(max_length=1000)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    language = models.CharField(max_length=5, default="en")
    member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="push_subscriptions",
    )
    follows = models.JSONField(default=list, blank=True)
    # Matches a visitor waits for on this device; members have `MatchFollow`.
    matches = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["festival", "endpoint"], name="unique_push_per_event")
        ]


class PushSent(models.Model):
    """One alert sent to one subscription; the key (e.g. "live:<match>") keeps it to one each."""

    subscription = models.ForeignKey(
        PushSubscription, on_delete=models.CASCADE, related_name="sent"
    )
    key = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["subscription", "key"], name="unique_push_sent")
        ]


class ActivityType(models.Model):
    """Spec 011: one game or programme of the samaj's library (data, not code)."""

    class EntryKind(models.TextChoices):
        SOLO = "SOLO", "One person"
        DOUBLES = "DOUBLES", "Pair"
        TEAM = "TEAM", "Team"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    name_hi = models.CharField(max_length=120, blank=True, default="")
    slug = models.SlugField(max_length=60, unique=True)
    icon = models.CharField(max_length=16, blank=True, default="")
    colour = models.CharField(max_length=9, blank=True, default="")
    kind = models.CharField(
        max_length=16, choices=ActivityModule.Kind.choices, default=ActivityModule.Kind.GAME
    )
    template_type = models.CharField(
        max_length=32,
        choices=ActivityModule.TemplateType.choices,
        default=ActivityModule.TemplateType.GENERIC_SCORE,
    )
    template_config = models.JSONField(default=dict, blank=True)
    rules_summary = models.TextField(blank=True, default="")
    rules_summary_hi = models.TextField(blank=True, default="")
    entry_kind = models.CharField(max_length=8, choices=EntryKind.choices, default=EntryKind.SOLO)
    active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self) -> str:
        return self.name or self.name_hi


class Division(models.Model):
    """Spec 011: a group of people an activity may be for, e.g. by age and gender."""

    class Gender(models.TextChoices):
        ANY = "", "Anyone"
        MALE = "MALE", "Male"
        FEMALE = "FEMALE", "Female"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    name_hi = models.CharField(max_length=120, blank=True, default="")
    slug = models.SlugField(max_length=60, unique=True)
    # Age in whole years on the event's first day; null = no limit.
    age_min = models.PositiveIntegerField(null=True, blank=True)
    age_max = models.PositiveIntegerField(null=True, blank=True)
    gender = models.CharField(max_length=8, choices=Gender.choices, blank=True, default="")
    active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self) -> str:
        return self.name or self.name_hi


class EventType(models.Model):
    """Spec 011: a kind of event (library data)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    name_hi = models.CharField(max_length=120, blank=True, default="")
    slug = models.SlugField(max_length=60, unique=True)
    icon = models.CharField(max_length=16, blank=True, default="")
    active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self) -> str:
        return self.name or self.name_hi


class EventAward(models.Model):
    """Spec 018 Part D: an award of an event (e.g. best bowler), suggested from the figures and
    chosen by the Organizer; shown on the event's Winners page once published."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(Festival, on_delete=models.CASCADE, related_name="awards")
    title = models.CharField(max_length=160, blank=True, default="")
    title_hi = models.CharField(max_length=160, blank=True, default="")
    member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # Someone not in the list (e.g. a guest player): the name as written.
    name = models.CharField(max_length=150, blank=True, default="")
    name_hi = models.CharField(max_length=150, blank=True, default="")
    note = models.CharField(max_length=200, blank=True, default="")
    note_hi = models.CharField(max_length=200, blank=True, default="")
    published = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "created_at"]

    @property
    def winner_name(self) -> str:
        return self.member.full_name if self.member else (self.name or self.name_hi)

    @property
    def winner_name_hi(self) -> str:
        """The Hindi name when there is one (empty: readers see winner_name)."""
        return self.member.full_name_hi if self.member else self.name_hi

    def __str__(self) -> str:
        return f"{self.title or self.title_hi}: {self.winner_name}"


class CategoryModule(models.Model):
    """Spec 022: reusable category building block in one of three library lists."""

    class Dimension(models.TextChoices):
        FORMAT = "FORMAT", "Play format"
        GROUP = "GROUP", "Group"
        AGE_TIER = "AGE_TIER", "Age tier"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dimension = models.CharField(max_length=16, choices=Dimension.choices)
    name = models.CharField(max_length=120, blank=True)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    slug = models.SlugField(max_length=60)
    entry_type = models.CharField(
        max_length=16,
        choices=EventCategory.EntryType.choices,
        blank=True,
        default="",
    )
    gender = models.CharField(
        max_length=8,
        choices=Division.Gender.choices,
        blank=True,
        default="",
    )
    age_min = models.PositiveIntegerField(null=True, blank=True)
    age_max = models.PositiveIntegerField(null=True, blank=True)
    is_default_neutral = models.BooleanField(default=False)
    # Spec 025: optional bilingual display overrides for GROUP blocks.
    youth_name = models.CharField(max_length=120, blank=True, default="")
    youth_name_hi = models.CharField(max_length=120, blank=True, default="")
    doubles_name = models.CharField(max_length=120, blank=True, default="")
    doubles_name_hi = models.CharField(max_length=120, blank=True, default="")
    active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["dimension", "display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["dimension", "slug"],
                name="unique_category_module_slug_per_dimension",
            ),
        ]

    def clean(self) -> None:
        if not (self.name or "").strip() and not (self.name_hi or "").strip():
            raise ValidationError({"name": "Fill at least one: English or Hindi."})
        has_group_labels = any(
            (getattr(self, field) or "").strip()
            for field in ("youth_name", "youth_name_hi", "doubles_name", "doubles_name_hi")
        )
        if self.dimension != self.Dimension.GROUP and has_group_labels:
            raise ValidationError(
                "Youth and doubles display labels are allowed only on Group building blocks."
            )
        if self.dimension != self.Dimension.AGE_TIER and self.is_default_neutral:
            raise ValidationError(
                {"is_default_neutral": "Default neutral flag is allowed only on Age tier blocks."}
            )
        if self.dimension == self.Dimension.FORMAT:
            if not self.entry_type:
                raise ValidationError({"entry_type": "Play format requires an entry style."})
            if self.gender or self.age_min is not None or self.age_max is not None:
                raise ValidationError("Play format cannot carry gender or age limits.")
        elif self.dimension == self.Dimension.GROUP:
            if self.entry_type or self.age_min is not None or self.age_max is not None:
                raise ValidationError("Group cannot carry entry style or age limits.")
        elif self.dimension == self.Dimension.AGE_TIER:
            if self.entry_type or self.gender:
                raise ValidationError("Age tier cannot carry entry style or gender.")
            if (
                self.age_min is not None
                and self.age_max is not None
                and self.age_min > self.age_max
            ):
                raise ValidationError({"age_max": "Maximum age cannot be below minimum age."})

    def __str__(self) -> str:
        return f"{self.dimension}: {self.name or self.name_hi}"


class CategoryPodium(models.Model):
    """Spec 022 FR-006: explicit 1st/2nd/3rd winners picked directly from a category's list."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.ForeignKey(
        EventCategory,
        on_delete=models.CASCADE,
        related_name="manual_podium",
    )
    rank = models.PositiveSmallIntegerField()
    registration = models.ForeignKey(
        EventRegistration,
        on_delete=models.CASCADE,
        related_name="podium_places",
    )
    # Spec 030: result remarks, recorder attribution & offline sync metadata.
    result_note = models.CharField(max_length=120, blank=True, default="")
    recorded_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_podiums",
    )
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["rank", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(rank__in=[1, 2, 3]),
                name="category_podium_rank_1_to_3",
            ),
            models.UniqueConstraint(
                fields=["category", "registration"],
                name="unique_podium_registration_per_category",
            ),
        ]

    def clean(self) -> None:
        if (
            self.registration_id
            and self.category_id
            and self.registration.category_id != self.category_id
        ):
            raise ValidationError({"registration": "Winner must belong to the same category list."})

    def __str__(self) -> str:
        return f"#{self.rank} {self.registration.display_name} ({self.category.display_name})"


class DirectPodiumHeat(models.Model):
    """Spec 030: optional multi-heat / multi-round grouping within a DIRECT_PODIUM category."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.ForeignKey(
        EventCategory,
        on_delete=models.CASCADE,
        related_name="podium_heats",
    )
    round_number = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    heat_number = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    label = models.CharField(max_length=80, blank=True, default="")
    is_final = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    participant_registration_ids = models.JSONField(default=list, blank=True)
    qualifier_registration_ids = models.JSONField(default=list, blank=True)
    notes = models.CharField(max_length=300, blank=True, default="")
    recorded_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_podium_heats",
    )
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["round_number", "heat_number", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["category", "round_number", "heat_number"],
                name="unique_podium_heat_per_cat_round",
            ),
        ]
        indexes = [
            models.Index(
                fields=["category", "round_number", "heat_number"],
                name="idx_podium_heat_cat_round",
            ),
        ]

    def __str__(self) -> str:
        name = self.label or f"R{self.round_number} H{self.heat_number}"
        return f"{self.category.display_name} — {name} ({self.status})"


class RegistrationRequest(models.Model):
    """Spec 023: public no-login registration, add-event, or correction intake item."""

    class RequestType(models.TextChoices):
        NEW = "NEW", "New entry"
        ADD_EVENTS = "ADD_EVENTS", "Add events"
        CORRECTION = "CORRECTION", "Correction"

    class Status(models.TextChoices):
        WAITING = "WAITING", "Waiting"
        AUTO_ADDED = "AUTO_ADDED", "Auto-added"
        APPROVED = "APPROVED", "Approved"
        MERGED = "MERGED", "Merged"
        REJECTED = "REJECTED", "Rejected"
        UNDONE = "UNDONE", "Undone"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(
        Festival,
        on_delete=models.CASCADE,
        related_name="registration_requests",
    )
    reference_code = models.CharField(max_length=12, unique=True)
    request_type = models.CharField(
        max_length=16, choices=RequestType.choices, default=RequestType.NEW
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.WAITING)

    # Participant snapshot (verbatim EN/HI; phone/DOB/approx_age/father/district never public)
    full_name = models.CharField(max_length=150)
    father_or_spouse_name = models.CharField(max_length=150, blank=True, default="")
    gender = models.CharField(max_length=24, blank=True, default="")
    date_of_birth = models.DateField(null=True, blank=True)
    approx_age = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(120)],
    )
    village_unit = models.CharField(max_length=120, blank=True, default="")
    district = models.CharField(max_length=120, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    phone_raw = models.CharField(max_length=40, blank=True, default="")

    # Submitter contact for on-behalf submissions (staff-only)
    is_on_behalf = models.BooleanField(default=False)
    submitted_by_name = models.CharField(max_length=150, blank=True, default="")
    submitted_by_phone = models.CharField(max_length=20, blank=True, default="")
    submitted_by_phone_raw = models.CharField(max_length=40, blank=True, default="")
    # Spec 034: optional, of the person or the parent who fills in the form. Only a card made by
    # this same sign-up gets it, never a card that was there before (ADR 0005).
    email = models.EmailField(blank=True, default="")

    # Requested activities & review metadata
    items = models.JSONField(default=list, blank=True)
    correction_note = models.TextField(max_length=1000, blank=True, default="")
    warnings = models.JSONField(default=list, blank=True)
    matched_member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="intake_requests",
    )
    created_registration_ids = models.JSONField(default=list, blank=True)
    idempotency_key = models.CharField(max_length=64, blank=True, default="")
    # Spec 032 FR-029: sent after the last date; only staff can add it.
    is_late = models.BooleanField(default=False)

    reviewed_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_intake_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True, default="")

    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["festival", "status", "-created_at"],
                name="idx_intake_fest_status_created",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["festival", "idempotency_key"],
                condition=~Q(idempotency_key=""),
                name="unique_intake_idempotency_per_festival",
            ),
            models.CheckConstraint(
                condition=Q(approx_age__isnull=True)
                | (Q(approx_age__gte=1) & Q(approx_age__lte=120)),
                name="intake_approx_age_1_to_120",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.reference_code} — {self.full_name} ({self.status})"


class ScheduleBreak(models.Model):
    """Spec 024: shared event-wide break (e.g. Lunch Break) pausing parallel tracks."""

    class State(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        ACTIVE = "ACTIVE", "Active"
        RESUMED = "RESUMED", "Resumed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(
        Festival,
        on_delete=models.CASCADE,
        related_name="schedule_breaks",
    )
    day_number = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    title = models.CharField(max_length=120, default="Lunch Break")
    title_hi = models.CharField(max_length=120, blank=True, default="भोजन अवकाश")
    planned_duration_minutes = models.PositiveSmallIntegerField(
        default=60,
        validators=[MinValueValidator(5), MaxValueValidator(240)],
    )
    state = models.CharField(max_length=16, choices=State.choices, default=State.PLANNED)
    actual_started_at = models.DateTimeField(null=True, blank=True)
    actual_resumed_at = models.DateTimeField(null=True, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["day_number", "display_order", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(day_number__gte=1),
                name="schedule_break_day_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(planned_duration_minutes__gte=5) & Q(planned_duration_minutes__lte=240),
                name="schedule_break_duration_5_to_240",
            ),
        ]

    def __str__(self) -> str:
        return f"Day {self.day_number}: {self.title or self.title_hi} ({self.state})"


class ScheduleTrack(models.Model):
    """Spec 024: parallel court/table/stage lane in an event-day dynamic schedule."""

    class State(models.TextChoices):
        NOT_STARTED = "NOT_STARTED", "Not Started"
        RUNNING = "RUNNING", "Running"
        PAUSED_BREAK = "PAUSED_BREAK", "Paused for Break"
        COMPLETED = "COMPLETED", "Completed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(
        Festival,
        on_delete=models.CASCADE,
        related_name="schedule_tracks",
    )
    activity_module = models.ForeignKey(
        ActivityModule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="schedule_tracks",
    )
    title = models.CharField(max_length=120)
    title_hi = models.CharField(max_length=120, blank=True, default="")
    day_number = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    default_item_minutes = models.PositiveSmallIntegerField(
        default=15,
        validators=[MinValueValidator(1), MaxValueValidator(360)],
    )
    state = models.CharField(max_length=16, choices=State.choices, default=State.NOT_STARTED)
    planned_start_time = models.TimeField(null=True, blank=True)
    anchor_started_at = models.DateTimeField(null=True, blank=True)
    # Spec 041: made by the plan of the days, so a new plan may replace it.
    from_plan = models.BooleanField(default=False)
    active_offset_minutes = models.IntegerField(
        default=0,
        validators=[MinValueValidator(-360), MaxValueValidator(360)],
    )
    display_order = models.PositiveIntegerField(default=0)
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["day_number", "display_order", "created_at"]
        indexes = [
            models.Index(
                fields=["festival", "day_number", "display_order"],
                name="idx_sched_track_fest_day_ord",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(day_number__gte=1),
                name="schedule_track_day_gte_1",
            ),
            models.CheckConstraint(
                condition=Q(default_item_minutes__gte=1) & Q(default_item_minutes__lte=360),
                name="schedule_track_default_min_1_to_360",
            ),
            models.CheckConstraint(
                condition=Q(active_offset_minutes__gte=-360) & Q(active_offset_minutes__lte=360),
                name="schedule_track_offset_neg360_to_360",
            ),
        ]

    def __str__(self) -> str:
        return f"Day {self.day_number}: {self.title or self.title_hi}"


class ScheduleBlock(models.Model):
    """Spec 024: ordered timed item inside a parallel ScheduleTrack."""

    class State(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        SKIPPED = "SKIPPED", "Skipped"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    track = models.ForeignKey(
        ScheduleTrack,
        on_delete=models.CASCADE,
        related_name="blocks",
    )
    category = models.ForeignKey(
        EventCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="schedule_blocks",
    )
    match = models.ForeignKey(
        Match,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="schedule_blocks",
    )
    performance = models.ForeignKey(
        PerformanceEntry,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="schedule_blocks",
    )
    title = models.CharField(max_length=160, blank=True, default="")
    title_hi = models.CharField(max_length=160, blank=True, default="")
    order_index = models.PositiveIntegerField(default=0)
    duration_minutes = models.PositiveSmallIntegerField(
        default=15,
        validators=[MinValueValidator(1), MaxValueValidator(360)],
    )
    state = models.CharField(max_length=16, choices=State.choices, default=State.QUEUED)
    actual_started_at = models.DateTimeField(null=True, blank=True)
    actual_ended_at = models.DateTimeField(null=True, blank=True)
    after_break = models.ForeignKey(
        ScheduleBreak,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="following_blocks",
    )
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order_index", "created_at"]
        indexes = [
            models.Index(
                fields=["track", "order_index"],
                name="idx_sched_block_track_ord",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(duration_minutes__gte=1) & Q(duration_minutes__lte=360),
                name="schedule_block_duration_1_to_360",
            ),
        ]

    def __str__(self) -> str:
        label = self.title or self.title_hi or "Block"
        return f"#{self.order_index} {label} ({self.state})"


class RegistrationEditSuggestion(models.Model):
    """Spec 026: organizer-reviewed edit suggestion targeting an EventRegistration."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_code = models.CharField(max_length=20, unique=True)
    festival = models.ForeignKey(
        Festival,
        on_delete=models.CASCADE,
        related_name="edit_suggestions",
    )
    registration = models.ForeignKey(
        EventRegistration,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="edit_suggestions",
    )
    target_member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="targeted_edit_suggestions",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    submitted_by_member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_edit_suggestions",
    )
    submitter_name = models.CharField(max_length=150, blank=True, default="")
    # Staff-only callback phone for guest submitters (never exposed publicly).
    submitter_phone = models.CharField(max_length=20, blank=True, default="")
    before_snapshot = models.JSONField(default=dict, blank=True)
    proposed_changes = models.JSONField(default=dict, blank=True)
    reason_note = models.TextField(max_length=500, blank=True, default="")
    reviewed_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_edit_suggestions",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["festival", "status", "-created_at"],
                name="idx_edit_sugg_fest_status",
            ),
            models.Index(
                fields=["registration", "status"],
                name="idx_edit_sugg_reg_status",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.reference_code} ({self.status})"


class EventFeedbackNote(models.Model):
    """Spec 026: signed-in community member comments, critiques & improvement notes."""

    class Topic(models.TextChoices):
        IMPROVEMENT = "IMPROVEMENT", "Improvement / Idea"
        QUESTION = "QUESTION", "Question"
        CRITIQUE = "CRITIQUE", "Critique / Issue"
        APPRECIATION = "APPRECIATION", "Appreciation"

    class Status(models.TextChoices):
        VISIBLE = "VISIBLE", "Visible"
        HIDDEN = "HIDDEN", "Hidden"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(
        Festival,
        on_delete=models.CASCADE,
        related_name="feedback_notes",
    )
    module = models.ForeignKey(
        ActivityModule,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="feedback_notes",
    )
    author = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.CASCADE,
        related_name="feedback_notes",
    )
    topic = models.CharField(max_length=16, choices=Topic.choices, default=Topic.IMPROVEMENT)
    body = models.TextField(max_length=1000)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.VISIBLE)
    organizer_reply = models.TextField(max_length=1000, blank=True, default="")
    replied_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replied_feedback_notes",
    )
    replied_at = models.DateTimeField(null=True, blank=True)
    moderated_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="moderated_feedback_notes",
    )
    moderated_at = models.DateTimeField(null=True, blank=True)
    moderation_reason = models.CharField(max_length=300, blank=True, default="")
    edited_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["festival", "status", "-created_at"],
                name="idx_feedback_fest_status",
            ),
            models.Index(
                fields=["module", "status", "-created_at"],
                name="idx_feedback_mod_status",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.topic} — {self.author.full_name} ({self.status})"


class IdentityClaimRequest(models.Model):
    """A signed-in person says "this card is me" (joined) or "this is my child" (linked)."""

    class Relation(models.TextChoices):
        SELF = "SELF", "This is me"
        CHILD = "CHILD", "This is my child"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_code = models.CharField(max_length=20, unique=True)
    festival = models.ForeignKey(
        Festival,
        on_delete=models.CASCADE,
        related_name="identity_claims",
    )
    requester = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.CASCADE,
        related_name="submitted_identity_claims",
    )
    target_guest = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="received_identity_claims",
    )
    target_guest_name_snapshot = models.CharField(max_length=150, blank=True, default="")
    target_guest_name_hi_snapshot = models.CharField(max_length=150, blank=True, default="")
    target_guest_village_snapshot = models.CharField(max_length=120, blank=True, default="")
    # Strictly staff-only verification context (never exposed publicly).
    verification_note = models.TextField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    relation = models.CharField(max_length=8, choices=Relation.choices, default=Relation.SELF)
    # Phone number and email both matched, so no staff looked at it (ADR 0005).
    auto_approved = models.BooleanField(default=False)
    guardian_link = models.ForeignKey(
        "accounts.GuardianLink",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="claims",
    )
    reviewed_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_identity_claims",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["festival", "status", "-created_at"],
                name="idx_id_claim_fest_status",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["requester", "target_guest"],
                condition=Q(status="PENDING", target_guest__isnull=False),
                name="unique_pending_identity_claim_per_pair",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.reference_code} ({self.status})"


def new_invoice_token() -> str:
    """Only for old migrations: invoices existed until ADR 0012."""
    return secrets.token_urlsafe(24)


def private_receipt_upload_to(instance: Any, filename: str) -> str:
    """Only for old migrations: people sent payment photos until spec 034."""
    return f"private/receipts/{instance.festival_id}/{uuid.uuid4().hex}.jpg"


def private_nomination_proof_upload_to(instance: TalentNomination, filename: str) -> str:
    """Store sanitized nomination proofs under media/private/nominations/<festival_id>/."""
    return f"private/nominations/{instance.festival_id}/{uuid.uuid4().hex}.jpg"


class TalentNomination(models.Model):
    """Spec 028: community Talent Felicitation nomination (private until explicitly published)."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SHORTLISTED = "SHORTLISTED", "Shortlisted"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_code = models.CharField(max_length=20, unique=True)
    festival = models.ForeignKey(
        Festival,
        on_delete=models.CASCADE,
        related_name="talent_nominations",
    )
    nominee_name = models.CharField(max_length=150, blank=True, default="")
    nominee_name_hi = models.CharField(max_length=150, blank=True, default="")
    # Strictly staff-only fields (never exposed publicly).
    father_or_spouse_name = models.CharField(max_length=150, blank=True, default="")
    village_unit = models.CharField(max_length=120, blank=True, default="")
    village_unit_hi = models.CharField(max_length=120, blank=True, default="")
    nominee_phone = models.CharField(max_length=20, blank=True, default="")
    category_slug = models.CharField(max_length=60, blank=True, default="")
    category_label = models.CharField(max_length=120, blank=True, default="")
    category_label_hi = models.CharField(max_length=120, blank=True, default="")
    achievement_title = models.CharField(max_length=160)
    achievement_summary = models.TextField(max_length=1000, blank=True, default="")
    # Strictly private forever (EXIF stripped before save).
    proof_image = models.FileField(
        upload_to=private_nomination_proof_upload_to,
        blank=True,
        null=True,
    )
    proof_image_content_type = models.CharField(max_length=40, blank=True, default="")
    is_self_nomination = models.BooleanField(default=False)
    nominator_name = models.CharField(max_length=150, blank=True, default="")
    nominator_phone = models.CharField(max_length=20, blank=True, default="")
    submitted_by_member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_nominations",
    )
    linked_member = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="received_nominations",
    )
    linked_award = models.ForeignKey(
        EventAward,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="source_nominations",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    is_published_to_honors = models.BooleanField(default=False)
    ceremony_order = models.PositiveIntegerField(default=0)
    reviewed_by = models.ForeignKey(
        "accounts.MemberProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_nominations",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True, default="")
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["festival", "status", "-created_at"],
                name="idx_tal_nom_fest_stat_created",
            ),
            models.Index(
                fields=["festival", "status", "ceremony_order"],
                name="idx_tal_nom_fest_stat_order",
            ),
        ]

    @property
    def display_nominee_name(self) -> str:
        return self.nominee_name or self.nominee_name_hi

    def __str__(self) -> str:
        return f"{self.reference_code} — {self.display_nominee_name} ({self.status})"


class DifferentPeople(models.Model):
    """Spec 033 FR-015: staff said these two cards are two people, so nobody is asked again.

    ``seen`` is a fingerprint of the details compared; when a card changes, the pair may come back.
    It holds no readable personal details.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # The smaller id is always ``one``, so a pair is stored once.
    one = models.ForeignKey("accounts.MemberProfile", on_delete=models.CASCADE, related_name="+")
    two = models.ForeignKey("accounts.MemberProfile", on_delete=models.CASCADE, related_name="+")
    seen = models.CharField(max_length=64)
    decided_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["one", "two"], name="unique_different_people_pair")
        ]


class RegistrationImport(models.Model):
    """Spec 033 FR-024: what one uploaded sheet added, so a wrong upload can be taken back.

    Only ids and versions are kept here, no personal details. After an undo the lists hold what
    could not be taken back, so staff can try again once the reason is gone.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(
        Festival, on_delete=models.CASCADE, related_name="registration_imports"
    )
    file_name = models.CharField(max_length=120, blank=True, default="")
    made_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    made_at = models.DateTimeField(auto_now_add=True)
    # [{"id", "version"}] of new entries.
    entries = models.JSONField(default=list, blank=True)
    # [{"id", "version"}] of withdrawn entries the sheet made active again.
    revived = models.JSONField(default=list, blank=True)
    # [{"id", "version", "status", "pair"}] of single entries a new pair took the place of.
    replaced = models.JSONField(default=list, blank=True)
    # Places added to teams that were already there, and new people.
    players = models.JSONField(default=list, blank=True)
    people = models.JSONField(default=list, blank=True)
    # Spec 076: games, groups, team pages and squads a file made, what it changed and took out.
    # Old values only of what everybody may see, so of a person only a name and a village.
    more = models.JSONField(default=dict, blank=True)
    undone_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    undone_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-made_at"]


class VolunteerRequest(models.Model):
    """Spec 051: a member offers to help at an event. It gives no rights, also once approved.

    Every task is work on this website; chairs, water and guests are the event organizer's matter.
    """

    class Task(models.TextChoices):
        SCORER = "SCORER", "Scorer"
        MEDIA = "MEDIA", "Photos and news"
        PLACE = "PLACE", "Keep matches up to date"
        STAGE = "STAGE", "Keep the stage list up to date"
        HELP = "HELP", "Help people with the website"

    class Status(models.TextChoices):
        WAITING = "WAITING", "Waiting"
        APPROVED = "APPROVED", "Approved"
        DECLINED = "DECLINED", "Declined"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(Festival, on_delete=models.CASCADE, related_name="volunteers")
    member = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.CASCADE, related_name="volunteer_requests"
    )
    tasks = models.JSONField(default=list)
    # Tasks an organizer has said yes to; a task added later waits again.
    approved_tasks = models.JSONField(default=list, blank=True)
    # "1M" is the morning of day 1, "2A" the afternoon of day 2. Empty: any time.
    half_days = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.WAITING)
    # The state before the last decision, for Undo.
    before = models.JSONField(default=dict, blank=True)
    decided_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # When the newest task was added: the order of the waiting list.
    asked_at = models.DateTimeField()

    class Meta:
        ordering = ["asked_at"]
        constraints = [
            models.UniqueConstraint(fields=["festival", "member"], name="one_volunteer_per_event")
        ]


class ScoringRequest(models.Model):
    """Spec 055: "I can score this". It gives no right and keeps nobody else away."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(
        Festival, on_delete=models.CASCADE, related_name="scoring_requests"
    )
    # A match, or the group of a race.
    item_id = models.UUIDField(db_index=True)
    member = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.CASCADE, related_name="scoring_requests"
    )
    asked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["asked_at"]
        constraints = [
            models.UniqueConstraint(fields=["item_id", "member"], name="ask_once_for_a_match")
        ]


class NewsKind(models.TextChoices):
    WINNER = "WINNER", "Winner"
    CLOSE = "CLOSE", "Close match"
    STAGE = "STAGE", "On the stage"
    MOMENT = "MOMENT", "A nice moment"
    NOTICE = "NOTICE", "Notice"
    COMING = "COMING", "Coming up"
    REPORT = "REPORT", "The day in short"


class PunchLine(models.Model):
    """Spec 013 FR-013: a ready line for news, with places like {winner} for the names."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=8, choices=NewsKind.choices)
    text = models.CharField(max_length=160)
    text_hi = models.CharField(max_length=160)
    in_use = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["kind", "display_order", "created_at"]

    def __str__(self) -> str:
        return self.text


def news_photo_upload_to(instance: NewsPost, filename: str) -> str:
    return f"private/news/{instance.festival_id}/{uuid.uuid4().hex}.jpg"


def more_news_photo_upload_to(instance: NewsPhoto, filename: str) -> str:
    return news_photo_upload_to(instance.post, filename)


class NewsPost(models.Model):
    """Spec 013 story 7, and spec 080. The photo is private: only `NewsPhotoView` gives it out.

    What it is about makes its links and its facts, so that nobody types them: a match, a group, a
    performance, an entry, a game or a day."""

    class State(models.TextChoices):
        WAITING = "WAITING", "Waiting for the organizer"
        POSTED = "POSTED", "Posted"
        HIDDEN = "HIDDEN", "Taken down"
        REFUSED = "REFUSED", "Not posted"

    # The phone makes the id, so that sending twice cannot make two posts.
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(Festival, on_delete=models.CASCADE, related_name="news")
    kind = models.CharField(max_length=8, choices=NewsKind.choices)
    match = models.ForeignKey(
        Match, on_delete=models.SET_NULL, null=True, blank=True, related_name="news"
    )
    category = models.ForeignKey(
        EventCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name="news"
    )
    performance = models.ForeignKey(
        PerformanceEntry, on_delete=models.SET_NULL, null=True, blank=True, related_name="news"
    )
    entry = models.ForeignKey(
        EventRegistration, on_delete=models.SET_NULL, null=True, blank=True, related_name="news"
    )
    module = models.ForeignKey(
        ActivityModule, on_delete=models.SET_NULL, null=True, blank=True, related_name="news"
    )
    day = models.DateField(null=True, blank=True)
    # The line as it was chosen, and with the names filled in. Later changes of the line in the
    # list of lines do not reach this post. Empty when no line was there to choose.
    line_raw = models.CharField(max_length=160, blank=True)
    line_raw_hi = models.CharField(max_length=160, blank=True)
    line = models.CharField(max_length=500, blank=True)
    line_hi = models.CharField(max_length=500, blank=True)
    # A reader sees their language, else the other one.
    heading = models.CharField(max_length=120, blank=True, default="")
    heading_hi = models.CharField(max_length=120, blank=True, default="")
    body = models.TextField(max_length=1500, blank=True, default="")
    body_hi = models.TextField(max_length=1500, blank=True, default="")
    # Which of these four the site wrote. They follow the result while the post waits.
    site_words = models.JSONField(default=list, blank=True)
    # The result that the posted words tell. When it is another one now, the desk says so.
    told_result = models.CharField(max_length=300, blank=True, default="")
    photo = models.FileField(upload_to=news_photo_upload_to, blank=True, default="")
    photo_small = models.FileField(upload_to=news_photo_upload_to, blank=True, default="")
    # ADR 0027: new news is sent with True, unless the writer or an admin says no.
    photo_public = models.BooleanField(default=False)
    # 100 times the width over the height, so that a page keeps the right place free. Older photos
    # have none.
    photo_ratio = models.PositiveSmallIntegerField(null=True, blank=True)
    caption = models.CharField(max_length=160, blank=True, default="")
    caption_hi = models.CharField(max_length=160, blank=True, default="")
    state = models.CharField(max_length=8, choices=State.choices, default=State.WAITING)
    # On top of the news until then. It ends by itself.
    pinned_until = models.DateTimeField(null=True, blank=True)
    author = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    # When readers got other words or photos than those that were posted.
    corrected_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-posted_at", "-created_at"]
        indexes = [models.Index(fields=["festival", "state", "-posted_at"], name="news_by_state")]

    def __str__(self) -> str:
        return self.heading or self.heading_hi or self.line or self.line_hi


class NewsPhoto(models.Model):
    """Spec 080: one more photo of a post. The first one is in the post itself."""

    # The phone makes the id, so that sending twice cannot make two photos.
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    post = models.ForeignKey(NewsPost, on_delete=models.CASCADE, related_name="more_photos")
    photo = models.FileField(upload_to=more_news_photo_upload_to)
    photo_small = models.FileField(upload_to=more_news_photo_upload_to)
    ratio = models.PositiveSmallIntegerField(null=True, blank=True)  # As `NewsPost.photo_ratio`.
    caption = models.CharField(max_length=160, blank=True, default="")
    caption_hi = models.CharField(max_length=160, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        return f"Photo of {self.post}"


def entry_photo_upload_to(instance: EntryPhoto, filename: str) -> str:
    return f"private/entries/{uuid.uuid4().hex}.jpg"


class EntryPhoto(models.Model):
    """Spec 064: a photo of an entry of a stage programme. Everybody may see it, but only
    `EntryPhotoView` gives it out, so that a hidden one is gone at once."""

    class State(models.TextChoices):
        SHOWN = "SHOWN", "Shown"
        HIDDEN = "HIDDEN", "Hidden"

    class Front(models.TextChoices):
        """Spec 075: whether it was chosen for the front page. A hidden one is not there either."""

        NEW = "NEW", "Nobody has looked yet"
        ON = "ON", "On the front page"
        OFF = "OFF", "Not chosen"

    # The phone makes the id, so that sending twice cannot make two photos.
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    registration = models.ForeignKey(
        EventRegistration, on_delete=models.CASCADE, related_name="photos"
    )
    photo = models.FileField(upload_to=entry_photo_upload_to)
    photo_small = models.FileField(upload_to=entry_photo_upload_to)
    # Admins see who added it; visitors do not.
    added_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    state = models.CharField(max_length=6, choices=State.choices, default=State.SHOWN)
    # A report that no admin has answered. The first one hides the photo.
    reported_at = models.DateTimeField(null=True, blank=True)
    # An admin has shown it again: a later report only asks.
    checked = models.BooleanField(default=False)
    decided_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    front = models.CharField(max_length=3, choices=Front.choices, default=Front.NEW)
    # When it first came to the front page. Taken off and put back, it stands where it stood.
    front_at = models.DateTimeField(null=True, blank=True)
    front_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    ratio = models.PositiveSmallIntegerField(null=True, blank=True)  # As `NewsPost.photo_ratio`.
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        return f"Photo of {self.registration.display_name}"


class PhotoStop(models.Model):
    """Spec 064 FR-010: nobody adds photos to the event, a programme or an entry, or one person adds
    none. While an entry or a person is stopped, their photos are hidden too."""

    festival = models.ForeignKey(Festival, on_delete=models.CASCADE, related_name="photo_stops")
    # One of these three; none of them means the whole event.
    category = models.ForeignKey(EventCategory, on_delete=models.CASCADE, null=True, blank=True)
    registration = models.ForeignKey(
        EventRegistration, on_delete=models.CASCADE, null=True, blank=True
    )
    member = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    stopped_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["festival", "category", "registration", "member"],
                nulls_distinct=False,
                name="one_photo_stop_for_each",
            )
        ]

    def __str__(self) -> str:
        return f"No photos: {self.registration or self.category or self.member or self.festival}"


class ControlAction(models.Model):
    """Spec 046: one tap of quick control. It keeps what it changed, so that Undo takes exactly that
    back. A phone makes it, also without internet, and sends it through the sync queue."""

    class Kind(models.TextChoices):
        READY = "READY", "Starts soon"
        START = "START", "Start"
        RESULT = "RESULT", "Result"
        REOPEN = "REOPEN", "Open again"
        NOT_HERE = "NOT_HERE", "Not here"
        BACK = "BACK", "Bring back"
        DONE = "DONE", "Done"
        PODIUM = "PODIUM", "First three"
        PUBLISH = "PUBLISH", "Post the winners"
        CALL_BOTH = "CALL_BOTH", "Alert both again"
        SHIFT = "SHIFT", "Move times"
        BREAK = "BREAK", "Break"
        GO_ON = "GO_ON", "Go on after a break"
        # Spec 063: a site admin changed a result, also after later matches had begun.
        CHANGE = "CHANGE", "Changed a result"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    festival = models.ForeignKey(Festival, on_delete=models.CASCADE, related_name="control_actions")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    # What it was done to: at most one of these.
    match = models.ForeignKey(
        Match, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    performance = models.ForeignKey(
        PerformanceEntry, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    category = models.ForeignKey(
        EventCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    module = models.ForeignKey(
        ActivityModule, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    label = models.CharField(max_length=200, blank=True, default="")
    data = models.JSONField(default=dict, blank=True)
    # [{"model", "pk", "fields": {name: [before, after]}, "must"}]
    changes = models.JSONField(default=list, blank=True)
    made_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    made_at = models.DateTimeField()
    undone_by = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    undone_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-made_at", "-created_at"]
        indexes = [models.Index(fields=["festival", "-made_at"], name="idx_control_fest_made")]

    def __str__(self) -> str:
        return f"{self.kind}: {self.label}"


class MatchStep(models.Model):
    """Spec 057: who moved a match, and when. Steps are only added, never changed or removed, and
    their names are for the event admins and the owner only."""

    class Kind(models.TextChoices):
        SOON = "SOON", "Starts soon"
        START = "START", "Started"
        SCORER = "SCORER", "Got a scorer"
        SCORED = "SCORED", "Counted points"
        FINISH = "FINISH", "Finished"
        RESULT = "RESULT", "Added the result"
        CORRECT = "CORRECT", "Changed the result"
        ASIDE = "ASIDE", "Put aside"
        BACK = "BACK", "Brought back"
        REOPEN = "REOPEN", "Opened again"
        UNDO = "UNDO", "Took back"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="steps")
    kind = models.CharField(max_length=8, choices=Kind.choices)
    member = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # The minutes, the name of the scorer, the reason, or the kind that was taken back.
    note = models.CharField(max_length=200, blank=True, default="")
    made_at = models.DateTimeField()
    came_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["came_at"]
        indexes = [models.Index(fields=["match", "came_at"], name="idx_match_step")]

    def __str__(self) -> str:
        return f"{self.kind}: {self.match_id}"


class OtherResult(models.Model):
    """Spec 055: a result that came after another one for the same match, and is not the same.

    The first result stays public. This one is kept until an admin looked at both (FR-007).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="other_results")
    member = models.ForeignKey(
        "accounts.MemberProfile", on_delete=models.CASCADE, related_name="other_results"
    )
    # "A" or "B". Empty: level.
    winner_side = models.CharField(max_length=1, blank=True, default="")
    walkover = models.BooleanField(default=False)
    # The points as this phone counted them. Empty: only the winner is known.
    score_payload = models.JSONField(default=dict, blank=True)
    made_at = models.DateTimeField()
    came_at = models.DateTimeField()
    # When an admin decided between the results of this match.
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["came_at"]
        constraints = [
            models.UniqueConstraint(fields=["match", "member"], name="one_other_result_each")
        ]

    def __str__(self) -> str:
        return f"{self.match_id}: {self.winner_side or '='}"
