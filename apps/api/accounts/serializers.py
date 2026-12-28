"""Strict per-audience DRF serializers for Auth, Profile, Directory, Guests, and Roles."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from PIL import Image, UnidentifiedImageError
from rest_framework import serializers

from accounts.models import MemberProfile, RoleAssignment, derive_age_group, validate_e164_phone
from accounts.services.person_numbers import person_number

MAX_AVATAR_BYTES = 2 * 1024 * 1024  # 2 MB
ALLOWED_AVATAR_FORMATS = {"JPEG", "PNG", "WEBP"}


class RoleAssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = RoleAssignment
        fields = [
            "id",
            "role",
            "scope_festival_id",
            "scope_module_id",
            "scope_team_id",
            "scope_item_id",
            "area",
            "starts_at",
            "ends_at",
            "created_at",
        ]
        read_only_fields = ["id", "scope_item_id", "area", "starts_at", "ends_at", "created_at"]


class SelfMemberProfileSerializer(serializers.ModelSerializer):
    avatar_url = serializers.SerializerMethodField()
    person_number = serializers.SerializerMethodField()
    name_given = serializers.SerializerMethodField(
        help_text="The person wrote the name; it is not only made from the email address."
    )
    roles = RoleAssignmentSerializer(source="role_assignments", many=True, read_only=True)
    phone = serializers.CharField(
        required=False, allow_blank=True, max_length=20, validators=[validate_e164_phone]
    )
    approx_age = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=120
    )
    skills_interests = serializers.ListField(
        child=serializers.CharField(max_length=40),
        required=False,
        max_length=20,
    )

    class Meta:
        model = MemberProfile
        fields = [
            "id",
            "full_name",
            "phone",
            "email",
            "avatar_url",
            "person_number",
            "name_given",
            "date_of_birth",
            "approx_age",
            "age_group",
            "gender",
            "father_or_spouse_name",
            "village_unit",
            "district",
            "address",
            "work_occupation",
            "skills_interests",
            "preferred_language",
            "directory_opt_in",
            "is_guest_profile",
            "version",
            "roles",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "email",
            "avatar_url",
            "person_number",
            "name_given",
            "is_guest_profile",
            "version",
            "roles",
            "created_at",
            "updated_at",
        ]

    def get_person_number(self, obj: MemberProfile) -> str:
        return person_number(obj)

    def get_name_given(self, obj: MemberProfile) -> bool:
        return "full_name" in (obj.field_updated_at or {})

    def get_avatar_url(self, obj: MemberProfile) -> str | None:
        if not obj.avatar:
            return None
        return obj.avatar.url

    def update(self, instance: MemberProfile, validated_data: dict[str, Any]) -> MemberProfile:
        now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        timestamps = dict(instance.field_updated_at or {})

        dob_provided = "date_of_birth" in validated_data
        age_group_provided = "age_group" in validated_data and bool(validated_data["age_group"])

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
            timestamps[attr] = now_iso

        if dob_provided and not age_group_provided and instance.date_of_birth:
            instance.age_group = derive_age_group(instance.date_of_birth)
            timestamps["age_group"] = now_iso

        instance.version += 1
        instance.field_updated_at = timestamps
        instance.save()
        return instance


class DirectoryMemberSerializer(serializers.ModelSerializer):
    """STRICT privacy Directory serializer: omits email, address, DOB, and claim_code."""

    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = MemberProfile
        fields = [
            "id",
            "full_name",
            "avatar_url",
            "age_group",
            "father_or_spouse_name",
            "village_unit",
            "district",
            "skills_interests",
            "work_occupation",
            "phone",
        ]
        read_only_fields = fields

    def get_avatar_url(self, obj: MemberProfile) -> str | None:
        if not obj.avatar:
            return None
        return obj.avatar.url


class AdminMemberProfileSerializer(serializers.ModelSerializer):
    """Full member & guest view for member staff (Admin, Organizer, Member manager)."""

    avatar_url = serializers.SerializerMethodField()
    person_number = serializers.SerializerMethodField()
    roles = RoleAssignmentSerializer(source="role_assignments", many=True, read_only=True)
    signed_in = serializers.SerializerMethodField()

    def get_signed_in(self, obj: MemberProfile) -> bool:
        """Spec 010: False for cards typed in by staff ("Not yet signed in")."""
        return obj.user_id is not None

    class Meta:
        model = MemberProfile
        fields = [
            "id",
            "full_name",
            "full_name_hi",
            "phone",
            "email",
            "avatar_url",
            "person_number",
            "date_of_birth",
            "approx_age",
            "age_group",
            "gender",
            "father_or_spouse_name",
            "village_unit",
            "district",
            "address",
            "work_occupation",
            "skills_interests",
            "preferred_language",
            "directory_opt_in",
            "is_guest_profile",
            "claim_code",
            "version",
            "roles",
            "created_at",
            "updated_at",
            "deleted_at",
            "signed_in",
        ]
        read_only_fields = fields

    def get_person_number(self, obj: MemberProfile) -> str:
        return person_number(obj)

    def get_avatar_url(self, obj: MemberProfile) -> str | None:
        if not obj.avatar:
            return None
        return obj.avatar.url


class ScorerGuestSerializer(serializers.ModelSerializer):
    """Walk-in Guest serializer for Scorers — never exposes address or date_of_birth."""

    class Meta:
        model = MemberProfile
        fields = [
            "id",
            "full_name",
            "age_group",
            "gender",
            "is_guest_profile",
            "claim_code",
            "created_at",
        ]
        read_only_fields = fields


class GuestCreateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        max_length=20,
        validators=[validate_e164_phone],
    )
    age_group = serializers.ChoiceField(
        choices=MemberProfile.AgeGroup.choices, required=False, allow_blank=True, default=""
    )
    gender = serializers.ChoiceField(
        choices=MemberProfile.Gender.choices, required=False, allow_blank=True, default=""
    )


class AvatarUploadSerializer(serializers.Serializer):
    avatar = serializers.FileField()

    def validate_avatar(self, value: Any) -> Any:
        if value.size > MAX_AVATAR_BYTES:
            raise serializers.ValidationError("Avatar image must be 2 MB or smaller.")
        try:
            img = Image.open(value)
            img.verify()
            if img.format not in ALLOWED_AVATAR_FORMATS:
                raise serializers.ValidationError("Avatar must be a JPEG, PNG, or WebP image.")
        except (UnidentifiedImageError, OSError) as exc:
            raise serializers.ValidationError("Invalid image file.") from exc
        finally:
            value.seek(0)
        return value


class AuthSessionSerializer(serializers.Serializer):
    authenticated = serializers.BooleanField()
    has_workspace_access = serializers.BooleanField()
    is_global_admin = serializers.BooleanField()
    profile = SelfMemberProfileSerializer(allow_null=True)


class LogoutResponseSerializer(serializers.Serializer):
    redirect = serializers.CharField(
        help_text="The main site's sign-out page; the browser goes there next."
    )


class ClaimCodeSerializer(serializers.Serializer):
    claim_code = serializers.CharField(max_length=16)


class GuestMergeSerializer(serializers.Serializer):
    target_member_id = serializers.UUIDField()


class RoleAssignRequestSerializer(serializers.Serializer):
    member_id = serializers.UUIDField()
    role = serializers.ChoiceField(choices=RoleAssignment.Role.choices)
    scope_festival_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    scope_module_id = serializers.UUIDField(required=False, allow_null=True, default=None)


class MemberMatchSerializer(serializers.ModelSerializer):
    """Spec 010 duplicate warning: enough to recognise the card (staff only)."""

    signed_in = serializers.SerializerMethodField()

    class Meta:
        model = MemberProfile
        fields = [
            "id",
            "full_name",
            "father_or_spouse_name",
            "village_unit",
            "district",
            "phone",
            "date_of_birth",
            "address",
            "signed_in",
        ]
        read_only_fields = fields

    def get_signed_in(self, obj: MemberProfile) -> bool:
        return obj.user_id is not None


class HistoryEntrySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    actor_name = serializers.CharField()
    action = serializers.CharField()
    target_type = serializers.CharField()
    target_id = serializers.CharField()
    target_label = serializers.CharField()
    changes = serializers.DictField()
    created_at = serializers.DateTimeField()


class ImportProblemSerializer(serializers.Serializer):
    code = serializers.CharField()
    value = serializers.CharField(required=False)
    row = serializers.IntegerField(required=False)
    sheet = serializers.CharField(required=False)


class ImportWarningSerializer(serializers.Serializer):
    code = serializers.CharField()
    value = serializers.CharField(required=False)
    row = serializers.IntegerField(required=False)
    sheet = serializers.CharField(required=False)
    existing_name = serializers.CharField(required=False)
    existing_village = serializers.CharField(required=False)
    existing_father = serializers.CharField(required=False)


class ImportEntrySerializer(serializers.Serializer):
    """Spec 021/023: one game entry from the sheet and what happens to it."""

    text = serializers.CharField()
    status = serializers.ChoiceField(
        choices=[
            "new",
            "already",
            "not_found",
            "team_group",
            "looking_for_partner",
            "not_allowed",
            "no_event",
        ]
    )
    game = serializers.CharField(required=False)
    group = serializers.CharField(required=False)


class ImportRowSerializer(serializers.Serializer):
    row = serializers.IntegerField(help_text="The number of the line in the file.")
    sheet = serializers.CharField(help_text="Its sheet, when people stand on more than one.")
    name = serializers.CharField()
    phone = serializers.CharField()
    father_or_spouse_name = serializers.CharField(required=False, default="")
    village_unit = serializers.CharField(required=False, default="")
    district = serializers.CharField(required=False, default="")
    status = serializers.ChoiceField(choices=["new", "update", "same", "skip", "problem"])
    problems = ImportProblemSerializer(many=True)
    warnings = ImportWarningSerializer(many=True, required=False, default=list)
    changes = serializers.ListField(child=serializers.CharField())
    existing_id = serializers.CharField(allow_null=True)
    existing_name = serializers.CharField()
    entries = ImportEntrySerializer(many=True)


class ImportColumnsSerializer(serializers.Serializer):
    matched = serializers.ListField(child=serializers.CharField())
    unknown = serializers.ListField(child=serializers.CharField())
    ignored_sensitive = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    not_read = serializers.ListField(
        child=serializers.CharField(), help_text="Sheets without a column for names."
    )


class ImportCountsSerializer(serializers.Serializer):
    new = serializers.IntegerField()
    update = serializers.IntegerField()
    same = serializers.IntegerField()
    skip = serializers.IntegerField()
    problem = serializers.IntegerField()
    entries_new = serializers.IntegerField()


class MemberImportResultSerializer(serializers.Serializer):
    saved = serializers.BooleanField()
    uploads_of = serializers.CharField(
        help_text="Slug of the event among whose uploads the list can be taken back; empty if none"
    )
    columns = ImportColumnsSerializer()
    counts = ImportCountsSerializer()
    rows = ImportRowSerializer(many=True)
