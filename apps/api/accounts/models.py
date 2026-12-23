"""Accounts, MemberProfile and RoleAssignment models (sign-in: the main site, spec 007)."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from accounts.role_time import HoldingRoles

E164_REGEX = re.compile(r"^\+[1-9]\d{6,14}$")


def validate_e164_phone(value: str) -> None:
    if value and not E164_REGEX.match(value):
        raise ValidationError("Phone number must be in E.164 format (e.g., +919876543210).")


def community_today() -> date:
    """Today in the community's configured time zone (the server runs in UTC)."""
    return timezone.localdate(timezone=ZoneInfo(settings.COMMUNITY_TIME_ZONE))


def community_day_end(day: date) -> datetime:
    """The last second of a day where the community lives (a last date is the whole day)."""
    return datetime.combine(day, time(23, 59, 59), tzinfo=ZoneInfo(settings.COMMUNITY_TIME_ZONE))


def derive_age_group(dob: date | str | None) -> str:
    if dob is None or dob == "":
        return ""
    if isinstance(dob, str):
        dob = date.fromisoformat(dob)
    today = community_today()
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if age < 12:
        return MemberProfile.AgeGroup.UNDER_12
    if age < 16:
        return MemberProfile.AgeGroup.UNDER_16
    if age < 19:
        return MemberProfile.AgeGroup.UNDER_19
    if age >= 45:
        return MemberProfile.AgeGroup.SENIOR_45_PLUS
    return MemberProfile.AgeGroup.OPEN


class UserManager(BaseUserManager["User"]):
    def create_user(self, email: str, password: str | None = None, **extra_fields: object) -> User:
        if not email:
            raise ValueError("Email address is required.")
        normalized = self.normalize_email(email).strip().lower()
        user = self.model(email=normalized, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(
        self, email: str, password: str | None = None, **extra_fields: object
    ) -> User:
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(email=email, password=password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    def save(self, *args: object, **kwargs: object) -> None:
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.email


class MemberProfile(models.Model):
    class AgeGroup(models.TextChoices):
        UNDER_12 = "UNDER_12", "Under 12"
        UNDER_16 = "UNDER_16", "Under 16"
        UNDER_19 = "UNDER_19", "Under 19"
        OPEN = "OPEN", "Open"
        SENIOR_45_PLUS = "SENIOR_45_PLUS", "Senior 45+"

    class Gender(models.TextChoices):
        MALE = "MALE", "Male"
        FEMALE = "FEMALE", "Female"
        OTHER = "OTHER", "Other"
        PREFER_NOT_TO_SAY = "PREFER_NOT_TO_SAY", "Prefer not to say"

    class Language(models.TextChoices):
        EN = "en", "English"
        HI = "hi", "Hindi"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=True)
    user = models.OneToOneField(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="member_profile",
    )
    full_name = models.CharField(max_length=150)
    full_name_hi = models.CharField(max_length=150, blank=True, default="")
    phone = models.CharField(
        max_length=20,
        blank=True,
        default="",
        validators=[validate_e164_phone],
    )
    email = models.EmailField(blank=True, default="")
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    # Spec 023: fallback approximate age (1..120) when exact DOB is unknown; staff/self only.
    approx_age = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(120)],
    )
    age_group = models.CharField(max_length=32, blank=True, default="", choices=AgeGroup.choices)
    gender = models.CharField(max_length=24, blank=True, default="", choices=Gender.choices)
    # Spec 023: community-identity context (village_unit public per Constitution II v2.2.0;
    # father_or_spouse_name and district stay non-public).
    father_or_spouse_name = models.CharField(max_length=150, blank=True, default="")
    village_unit = models.CharField(max_length=120, blank=True, default="")
    village_unit_hi = models.CharField(max_length=120, blank=True, default="")
    district = models.CharField(max_length=120, blank=True, default="")
    address = models.TextField(blank=True, default="")
    work_occupation = models.CharField(max_length=120, blank=True, default="")
    skills_interests = models.JSONField(default=list, blank=True)
    preferred_language = models.CharField(
        max_length=5, choices=Language.choices, default=Language.EN
    )
    directory_opt_in = models.BooleanField(default=False)
    is_guest_profile = models.BooleanField(default=False)
    claim_code = models.CharField(max_length=16, null=True, blank=True, unique=True)
    # Spec 010: who typed the card in, and soft delete (an Admin can restore it for 30 days).
    added_by = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    deleted_at = models.DateTimeField(null=True, blank=True)
    # Spec 037: the permanent public number, given on the first save (see ``PersonNumber``).
    person_no = models.PositiveIntegerField(null=True, blank=True, unique=True, editable=False)
    version = models.PositiveIntegerField(default=1)
    field_updated_at = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(approx_age__isnull=True)
                | (Q(approx_age__gte=1) & Q(approx_age__lte=120)),
                name="member_approx_age_1_to_120",
            ),
        ]

    def save(self, *args: object, **kwargs: object) -> None:
        if self.date_of_birth and not self.age_group:
            self.age_group = derive_age_group(self.date_of_birth)
        if self.user_id and self.user and not self.email:
            self.email = self.user.email
        if self.is_guest_profile:
            self.directory_opt_in = False
        super().save(*args, **kwargs)
        if self.person_no is None:
            self.person_no = PersonNumber.objects.create(member=self).pk
            MemberProfile.objects.filter(pk=self.pk).update(person_no=self.person_no)

    def __str__(self) -> str:
        suffix = " (Guest)" if self.is_guest_profile else ""
        return f"{self.full_name}{suffix}"


class PersonNumber(models.Model):
    """Spec 037: every number ever given (ADR 0008). The database counts, so none comes twice.

    A person has more than one after two cards were joined. A number whose card is gone stays here
    without a person, and is not given to anybody else.
    """

    number = models.BigAutoField(primary_key=True)
    member = models.ForeignKey(
        MemberProfile, null=True, on_delete=models.SET_NULL, related_name="numbers"
    )

    def __str__(self) -> str:
        return f"P-{self.number:04d}"


class GuardianLink(models.Model):
    """Spec 034: a parent sees the entries of a child who has no account.

    The child stays a separate person: a link can be removed, joining two cards cannot.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    guardian = models.ForeignKey(
        MemberProfile, on_delete=models.CASCADE, related_name="linked_children"
    )
    child = models.ForeignKey(
        MemberProfile, on_delete=models.CASCADE, related_name="linked_guardians"
    )
    approved_by = models.ForeignKey(
        MemberProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # Phone number and email both matched, so no staff looked at it (ADR 0005).
    auto_approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["guardian", "child"], name="unique_guardian_child"),
            models.CheckConstraint(condition=~Q(guardian=F("child")), name="guardian_not_self"),
        ]

    def __str__(self) -> str:
        return f"{self.guardian_id} -> {self.child_id}"


class RoleAssignment(models.Model):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        ORGANIZER = "ORGANIZER", "Organizer"
        SCORER = "SCORER", "Scorer"
        JUDGE = "JUDGE", "Judge"
        # Spec 019: posts live notices on any event (later also news, spec 013).
        EDITOR = "EDITOR", "Editor"
        # Spec 010: adds, edits and imports member cards; sees their private details.
        MEMBER_MANAGER = "MEMBER_MANAGER", "Member manager"
        # Spec 017: runs one team (scope_team_id): its squad, entries and playing lineups.
        TEAM_MANAGER = "TEAM_MANAGER", "Team manager"
        # ADR 0016: runs one event for its days. Every right is opened one by one, never by default.
        EVENT_ADMIN = "EVENT_ADMIN", "Event admin"
        # Starts and finishes matches of one event or game, and enters who won.
        MATCH_STARTER = "MATCH_STARTER", "Match starter"
        # Spec 055: scores one match, until its result is confirmed. One open row for each match.
        MATCH_SCORER = "MATCH_SCORER", "Scorer of one match"
        # Spec 055, story 3: permanent controls of volunteers. Each opens one thing only.
        # Without an event: given by a site admin, for later events too.
        JOURNALIST = "JOURNALIST", "Journalist"
        STAGE = "STAGE", "Stage list"
        TRUSTED_WRITER = "TRUSTED_WRITER", "Trusted journalist"
        TRUSTED_SCORER = "TRUSTED_SCORER", "Trusted scorer"
        MEMBER = "MEMBER", "Member"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = models.ForeignKey(
        MemberProfile,
        on_delete=models.CASCADE,
        related_name="role_assignments",
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    scope_festival_id = models.UUIDField(null=True, blank=True)
    scope_module_id = models.UUIDField(null=True, blank=True)
    scope_team_id = models.UUIDField(null=True, blank=True)
    # A match, or the group of a race: only for MATCH_SCORER.
    scope_item_id = models.UUIDField(null=True, blank=True, db_index=True)
    # MATCH_SCORER: it ended with a result, so Undo of the result brings it back.
    done = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Area(models.TextChoices):
        PEOPLE = "PEOPLE", "People and volunteers"
        GAMES = "GAMES", "Games and schedule"
        STAGE = "STAGE", "Stage and news"

    # Empty: no beginning or no end. A role that is over opens nothing (accounts/role_time.py).
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    paused_at = models.DateTimeField(null=True, blank=True)
    # A task of a volunteer: "ALL", or a half day such as "1M" or "2A".
    half_day = models.CharField(max_length=3, blank=True, default="")
    # Event admins: which alerts come to them first. It gives no other rights.
    area = models.CharField(max_length=8, choices=Area.choices, blank=True, default="")
    given_by = models.ForeignKey(
        MemberProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    objects = HoldingRoles()
    # Also roles that have not begun, are over or are stopped: only for the pages that list them.
    everything = models.Manager()

    class Meta:
        ordering = ["role", "created_at"]
        constraints = [
            # Two admins may tap at the same moment; the database decides who was first.
            models.UniqueConstraint(
                fields=["scope_item_id"],
                condition=models.Q(role="MATCH_SCORER", ends_at__isnull=True),
                name="one_scorer_for_each_match",
            )
        ]

    def __str__(self) -> str:
        return f"{self.member.full_name} — {self.role}"


class VolunteerWork(models.Model):
    """What a volunteer did, for the site admins only (spec 055, ADR 0019).

    It must outlive every deletion on the site. So it copies the names, and its only link is the
    person, whose card cannot be deleted while a line exists. Never add another foreign key.
    """

    class Work(models.TextChoices):
        STARTED = "STARTED", "Started a match"
        RESULT = "RESULT", "Entered a result"
        LIVE = "LIVE", "Scored a match live"
        PERFORMANCE = "PERFORMANCE", "Kept the stage list"
        NEWS = "NEWS", "News that was posted"
        TAKEN_OVER = "TAKEN_OVER", "An admin took over"
        GAVE_BACK = "GAVE_BACK", "Gave a match back"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = models.ForeignKey(
        MemberProfile, on_delete=models.PROTECT, related_name="volunteer_work"
    )
    work = models.CharField(max_length=12, choices=Work.choices)
    key = models.CharField(max_length=60, db_index=True)
    event_id = models.UUIDField(null=True, blank=True)
    event_name = models.CharField(max_length=200, blank=True)
    event_name_hi = models.CharField(max_length=200, blank=True)
    game_name = models.CharField(max_length=200, blank=True)
    game_name_hi = models.CharField(max_length=200, blank=True)
    what = models.CharField(max_length=200, blank=True)
    points = models.PositiveSmallIntegerField(default=0)
    undone = models.BooleanField(default=False)
    done_at = models.DateTimeField()

    class Meta:
        ordering = ["-done_at"]
        constraints = [
            models.UniqueConstraint(fields=["member", "work", "key"], name="work_counted_once")
        ]

    def __str__(self) -> str:
        return f"{self.member.full_name} — {self.work}"
