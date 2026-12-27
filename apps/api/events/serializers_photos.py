"""Spec 064: photos of participants."""

from __future__ import annotations

from rest_framework import serializers

from events.services.entry_photos import DECISIONS, STOP_KINDS


class LinkPhotoSerializer(serializers.Serializer):
    """Spec 078: a photo in the picture of a link."""

    kind = serializers.ChoiceField(choices=[("NEWS", "Of a news post"), ("ENTRY", "Of an entry")])
    id = serializers.UUIDField(help_text="The news post, or the photo.")
    key = serializers.CharField(
        allow_blank=True, help_text="Another one when the photo of a news post is another one."
    )


class ProgrammeNameSerializer(serializers.Serializer):
    game = serializers.CharField()
    game_hi = serializers.CharField()
    group = serializers.CharField()
    group_hi = serializers.CharField()


class EntryPhotoSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    can_remove = serializers.BooleanField()
    added_by = serializers.CharField(help_text="Only for admins, else empty.")
    added_by_id = serializers.UUIDField(allow_null=True)


class EntryPhotosSerializer(ProgrammeNameSerializer):
    entry_id = serializers.UUIDField()
    why_not = serializers.CharField(
        help_text="Empty when photos can be added: not_yet, event_over, no_photos_here, "
        "you_are_stopped, your_limit, entry_full."
    )
    photos = EntryPhotoSerializer(many=True)
    stopped = serializers.BooleanField(help_text="Only for admins: no photos of this entry.")


class PersonPhotosSerializer(serializers.Serializer):
    number = serializers.CharField(help_text="The number of the person today.")
    is_admin = serializers.BooleanField()
    entries = EntryPhotosSerializer(many=True)


class PhotoAddSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="Made on the phone, so that a photo is never there twice.")
    entry = serializers.UUIDField()
    photo = serializers.FileField()


class PhotoAddedSerializer(serializers.Serializer):
    id = serializers.UUIDField()


class PhotoDecideSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=DECISIONS)
    entry = serializers.UUIDField(required=False, help_text="For MOVE: where the photo belongs.")


class PhotoStopSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=STOP_KINDS)
    target = serializers.UUIDField(required=False, help_text="Not for EVENT.")
    on = serializers.BooleanField(help_text="True: nobody adds photos. False: allowed again.")


class PhotoDeskProgrammeSerializer(ProgrammeNameSerializer):
    id = serializers.UUIDField()
    stopped = serializers.BooleanField()
    photos = serializers.IntegerField()


class PhotoDeskRowSerializer(ProgrammeNameSerializer):
    id = serializers.UUIDField()
    entry_id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    added_by = serializers.CharField()
    added_by_id = serializers.UUIDField(allow_null=True)
    is_shown = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class PhotoDeskNameSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()


class PhotoDeskSerializer(serializers.Serializer):
    event_title = serializers.CharField()
    event_title_hi = serializers.CharField()
    stopped = serializers.BooleanField()
    programmes = PhotoDeskProgrammeSerializer(many=True)
    reported = PhotoDeskRowSerializer(many=True)
    hidden = PhotoDeskRowSerializer(many=True)
    people = PhotoDeskNameSerializer(many=True)
    entries = PhotoDeskNameSerializer(many=True)


class GalleryPhotoSerializer(ProgrammeNameSerializer):
    id = serializers.UUIDField()
    game_id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    village = serializers.CharField()
    village_hi = serializers.CharField()
    number = serializers.CharField(help_text="Of the page with all their photos, else empty.")


class PhotoChoiceSerializer(ProgrammeNameSerializer):
    entry_id = serializers.UUIDField()
    game_id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    number = serializers.CharField()
    photos = serializers.IntegerField()
