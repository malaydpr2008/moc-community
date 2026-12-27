"""Spec 075: the coverage on the front page, and choosing its photos."""

from __future__ import annotations

from rest_framework import serializers

from events.models import EntryPhoto
from events.serializers import EventNoticeSerializer
from events.serializers_news import NewsPostSerializer
from events.serializers_photos import LinkPhotoSerializer, ProgrammeNameSerializer
from events.services.coverage import KINDS, OUTCOMES

MAX_CHOSEN = 200


class CoveragePhotoSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    village = serializers.CharField()
    village_hi = serializers.CharField()
    number = serializers.CharField(help_text="The page with all photos of this participant.")
    ratio = serializers.IntegerField(
        allow_null=True, help_text="100 times the width over the height."
    )


class CoverageResultSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="The match.")
    at = serializers.DateTimeField()
    game = serializers.CharField()
    game_hi = serializers.CharField()
    outcome = serializers.ChoiceField(choices=OUTCOMES)
    winner = serializers.CharField(help_text="Side A when nobody won.")
    winner_hi = serializers.CharField()
    loser = serializers.CharField()
    loser_hi = serializers.CharField()
    score = serializers.CharField(help_text="Digits only, the winner first.")
    words = serializers.CharField(help_text="What staff wrote instead of a score.")


class CoveragePlaceSerializer(serializers.Serializer):
    rank = serializers.IntegerField()
    registration_id = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    village = serializers.CharField()
    village_hi = serializers.CharField()
    note = serializers.CharField()


class CoverageWinnersSerializer(serializers.Serializer):
    category_id = serializers.UUIDField()
    places = CoveragePlaceSerializer(many=True)
    final = CoverageResultSerializer(allow_null=True)


class CoverageCardSerializer(ProgrammeNameSerializer):
    key = serializers.CharField(help_text="Stays the same while the card grows.")
    kind = serializers.ChoiceField(choices=KINDS, help_text="Says which part below is filled.")
    at = serializers.DateTimeField(help_text="The newest thing in it.")
    photos = CoveragePhotoSerializer(many=True)
    news = NewsPostSerializer(allow_null=True)
    results = CoverageResultSerializer(many=True)
    winners = CoverageWinnersSerializer(allow_null=True)
    notice = EventNoticeSerializer(allow_null=True)


class CoverageSerializer(serializers.Serializer):
    version = serializers.CharField()
    unchanged = serializers.BooleanField(help_text="True: nothing below is sent.")
    generated_at = serializers.DateTimeField(required=False)
    day = serializers.DateField(required=False, allow_null=True)
    earlier = serializers.DateField(
        required=False, allow_null=True, help_text="The day before with something to show."
    )
    more = serializers.BooleanField(required=False, help_text="There are more cards than asked.")
    pinned = NewsPostSerializer(
        required=False, allow_null=True, help_text="On top now. It can be in a card too."
    )
    cards = CoverageCardSerializer(many=True, required=False)


class CoverageLinkSerializer(serializers.Serializer):
    card = CoverageCardSerializer(help_text="The photo of the link is the first one in it.")
    photo = LinkPhotoSerializer(
        allow_null=True,
        help_text="For the picture of the link, which a whole chat sees: the photo itself, or the "
        "one of the winner that an admin or a journalist took or chose.",
    )
    rank = serializers.IntegerField(
        allow_null=True, help_text="Of the entry on the photo: 1 to 3 when it is known."
    )
    generated_at = serializers.DateTimeField()


class LinkNextSerializer(serializers.Serializer):
    at = serializers.DateTimeField()
    place = serializers.CharField()
    place_hi = serializers.CharField()


class PersonCardEntrySerializer(ProgrammeNameSerializer):
    team = serializers.CharField(help_text="Empty for somebody who takes part alone.")
    team_hi = serializers.CharField()
    rank = serializers.IntegerField(allow_null=True, help_text="1 to 3 when it is known.")


class PersonCardSerializer(serializers.Serializer):
    number = serializers.CharField(help_text="The number of the person today.")
    name = serializers.CharField()
    name_hi = serializers.CharField()
    village = serializers.CharField()
    village_hi = serializers.CharField()
    entries = PersonCardEntrySerializer(many=True)
    on_now = serializers.BooleanField()
    next = LinkNextSerializer(allow_null=True)
    photo = LinkPhotoSerializer(
        allow_null=True, help_text="One that an admin or a journalist took or chose."
    )


class ProgrammeCardWinnerSerializer(serializers.Serializer):
    rank = serializers.IntegerField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    group = serializers.CharField(help_text="Empty when the programme has one list only.")
    group_hi = serializers.CharField()


class ProgrammeCardSerializer(serializers.Serializer):
    game = serializers.CharField()
    game_hi = serializers.CharField()
    about = serializers.CharField(help_text="The short description.")
    about_hi = serializers.CharField()
    entries = serializers.IntegerField(help_text="How many take part.")
    on_now = serializers.BooleanField()
    on_stage = serializers.CharField(help_text="Who is on the stage now, if anybody.")
    on_stage_hi = serializers.CharField()
    next = LinkNextSerializer(allow_null=True)
    winners = ProgrammeCardWinnerSerializer(
        many=True, help_text="Of the only group that has any, or the first of each group."
    )
    photos = LinkPhotoSerializer(
        many=True, help_text="Those that admins and journalists took or chose, newest first."
    )


class FrontPhotoSerializer(ProgrammeNameSerializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    created_at = serializers.DateTimeField()


class FrontPhotosSerializer(serializers.Serializer):
    event_title = serializers.CharField()
    event_title_hi = serializers.CharField()
    new = FrontPhotoSerializer(many=True, help_text="Nobody has looked at these, newest first.")
    new_count = serializers.IntegerField()
    on = FrontPhotoSerializer(many=True)
    other = FrontPhotoSerializer(many=True, help_text="Looked at, and not chosen.")


class FrontPhotoChangeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    front = serializers.ChoiceField(choices=EntryPhoto.Front.choices)
    was = serializers.ChoiceField(
        choices=EntryPhoto.Front.choices, help_text="As the page showed it."
    )


class FrontPhotosChooseSerializer(serializers.Serializer):
    photos = FrontPhotoChangeSerializer(many=True, allow_empty=False, max_length=MAX_CHOSEN)


class FrontPhotosCountSerializer(serializers.Serializer):
    new = serializers.IntegerField()
