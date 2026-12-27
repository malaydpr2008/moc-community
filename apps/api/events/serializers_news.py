"""Spec 013 story 7, spec 080: news."""

from __future__ import annotations

from rest_framework import serializers

from events.models import Match, NewsKind, NewsPost, PunchLine
from events.serializers_photos import ProgrammeNameSerializer
from events.services.news import DECISIONS, PINS, SUBJECTS
from events.services.news_words import BODY_MAX, FIELDS, HEADING_MAX, PLACES

PHOTO = [("NONE", "No photo"), ("MEMBERS", "Members only"), ("EVERYONE", "Everyone")]
RESULTS = [("WRITE", "The site writes the words again"), ("KEEP", "The words are right")]
CAPTION_MAX = 160


class PunchLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = PunchLine
        fields = ["id", "kind", "text", "text_hi", "in_use"]
        read_only_fields = fields


class PunchLineNewSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=NewsKind.choices)
    text = serializers.CharField(max_length=160, allow_blank=True)
    text_hi = serializers.CharField(max_length=160, allow_blank=True)


class PunchLineChangeSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=160, allow_blank=True, required=False)
    text_hi = serializers.CharField(max_length=160, allow_blank=True, required=False)
    in_use = serializers.BooleanField(required=False)


# ---- Writing -----------------------------------------------------------------------------------


class NewsValueSerializer(serializers.Serializer):
    place = serializers.ChoiceField(choices=[(p, p) for p in PLACES])
    text = serializers.CharField()
    text_hi = serializers.CharField()


class NewsStorySerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=NewsKind.choices)
    line = serializers.UUIDField(allow_null=True, help_text="A ready line that fits, if any.")
    heading = serializers.CharField()
    heading_hi = serializers.CharField()
    body = serializers.CharField()
    body_hi = serializers.CharField()


class NewsSubjectSerializer(serializers.Serializer):
    key = serializers.CharField()
    type = serializers.ChoiceField(choices=SUBJECTS)
    id = serializers.CharField(help_text="The date when the news is about a day.")
    title = serializers.CharField()
    title_hi = serializers.CharField()
    round_label = serializers.CharField()
    round_label_hi = serializers.CharField()
    score = serializers.CharField(help_text="Digits only, the winner first.")
    at = serializers.DateTimeField(allow_null=True, help_text="When it ended, or begins.")
    told = serializers.BooleanField(help_text="There is news about it already.")
    photos = serializers.ListField(
        child=serializers.UUIDField(), help_text="Photos of the participant on the site."
    )
    values = NewsValueSerializer(many=True, help_text="What can be filled into a line.")
    stories = NewsStorySerializer(many=True, help_text="Written already; the first one fits best.")


class NewsWritingSerializer(serializers.Serializer):
    event_title = serializers.CharField()
    event_title_hi = serializers.CharField()
    can_post = serializers.BooleanField(help_text="False: the news waits for an organizer.")
    at_once = serializers.BooleanField(help_text="A trusted journalist: posted without waiting.")
    lines = PunchLineSerializer(many=True)
    subjects = NewsSubjectSerializer(many=True)
    start = serializers.CharField(
        allow_null=True, help_text="The key of what the link asked for, when it is there."
    )


class NewsPeopleSerializer(serializers.Serializer):
    subjects = NewsSubjectSerializer(many=True)


class NewsCaptionSerializer(serializers.Serializer):
    caption = serializers.CharField(max_length=CAPTION_MAX, required=False, allow_blank=True)
    caption_hi = serializers.CharField(max_length=CAPTION_MAX, required=False, allow_blank=True)


class NewsSendSerializer(NewsCaptionSerializer):
    id = serializers.UUIDField(help_text="Made by the phone; sending it again changes nothing.")
    kind = serializers.ChoiceField(choices=NewsKind.choices)
    line = serializers.UUIDField(required=False, allow_null=True, default=None)
    subject_type = serializers.ChoiceField(
        choices=SUBJECTS, required=False, allow_blank=True, default=""
    )
    subject_id = serializers.CharField(
        max_length=36, required=False, allow_blank=True, default="", help_text="Its id, or a date."
    )
    heading = serializers.CharField(
        max_length=HEADING_MAX, required=False, allow_blank=True, default=""
    )
    heading_hi = serializers.CharField(
        max_length=HEADING_MAX, required=False, allow_blank=True, default=""
    )
    body = serializers.CharField(max_length=BODY_MAX, required=False, allow_blank=True, default="")
    body_hi = serializers.CharField(
        max_length=BODY_MAX, required=False, allow_blank=True, default=""
    )
    site_words = serializers.ListField(
        child=serializers.ChoiceField(choices=FIELDS),
        required=False,
        default=list,
        help_text="Which of these four the site writes itself, from the result of now.",
    )
    # `allow_null`: a form that says nothing would otherwise mean "no".
    photo_public = serializers.BooleanField(
        required=False, allow_null=True, default=None, help_text="Everybody sees it, unless false."
    )
    photo = serializers.FileField(required=False)
    entry_photo = serializers.UUIDField(
        required=False, allow_null=True, default=None, help_text="A photo of a participant instead."
    )


# ---- Reading -----------------------------------------------------------------------------------


class NewsPostSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    event_slug = serializers.CharField()
    event_title = serializers.CharField()
    event_title_hi = serializers.CharField()
    kind = serializers.ChoiceField(choices=NewsKind.choices)
    game = serializers.CharField(allow_blank=True)
    game_hi = serializers.CharField(allow_blank=True)
    game_slug = serializers.CharField(allow_blank=True)
    match_id = serializers.UUIDField(allow_null=True)
    line = serializers.CharField(allow_blank=True)
    line_hi = serializers.CharField(allow_blank=True)
    heading = serializers.CharField(allow_blank=True, help_text="One of the two can be empty.")
    heading_hi = serializers.CharField(allow_blank=True)
    body = serializers.CharField(allow_blank=True)
    body_hi = serializers.CharField(allow_blank=True)
    photo = serializers.ChoiceField(choices=PHOTO, help_text="Who may see the photo, if any.")
    photo_ratio = serializers.IntegerField(
        allow_null=True, help_text="100 times the width over the height."
    )
    photo_key = serializers.CharField(
        allow_blank=True, help_text="Another one when the photo is another one: for its address."
    )
    photo_count = serializers.IntegerField()
    caption = serializers.CharField(allow_blank=True)
    caption_hi = serializers.CharField(allow_blank=True)
    begins_at = serializers.DateTimeField(
        allow_null=True, help_text="Of what a story announces, until it has begun."
    )
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)
    posted_at = serializers.DateTimeField(allow_null=True)
    corrected_at = serializers.DateTimeField(allow_null=True)
    pinned = serializers.BooleanField(help_text="On top of the news now.")


class NewsPhotoSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    ratio = serializers.IntegerField(allow_null=True)
    key = serializers.CharField()
    caption = serializers.CharField(allow_blank=True)
    caption_hi = serializers.CharField(allow_blank=True)


class NewsPersonSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)
    village = serializers.CharField(allow_blank=True)
    village_hi = serializers.CharField(allow_blank=True)
    number = serializers.CharField(
        allow_blank=True, help_text="Of the page of this person. Empty for a team."
    )


class NewsSideSerializer(NewsPersonSerializer):
    won = serializers.BooleanField()


class NewsPlaceSerializer(NewsPersonSerializer):
    rank = serializers.IntegerField()


class NewsMatchFactsSerializer(ProgrammeNameSerializer):
    id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=Match.Status.choices)
    round_label = serializers.CharField(allow_blank=True)
    round_label_hi = serializers.CharField(allow_blank=True)
    sides = NewsSideSerializer(many=True, help_text="Two, the winner first.")
    score = serializers.CharField(allow_blank=True)
    words = serializers.CharField(
        allow_blank=True, help_text="What staff wrote instead of a score."
    )
    at = serializers.DateTimeField(allow_null=True, help_text="When it begins, or was over.")
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)


class NewsWinnersFactsSerializer(ProgrammeNameSerializer):
    category_id = serializers.UUIDField()
    places = NewsPlaceSerializer(many=True)


class NewsEntryFactsSerializer(ProgrammeNameSerializer, NewsPersonSerializer):
    rank = serializers.IntegerField(allow_null=True, help_text="1 to 3 when it is known.")


class NewsProgrammeFactsSerializer(serializers.Serializer):
    on_now = serializers.BooleanField()
    at = serializers.DateTimeField(allow_null=True)
    place = serializers.CharField(allow_blank=True)
    place_hi = serializers.CharField(allow_blank=True)


class NewsDayGroupSerializer(ProgrammeNameSerializer):
    category_id = serializers.UUIDField()
    first = NewsPersonSerializer(many=True)


class NewsDayFactsSerializer(serializers.Serializer):
    winners = NewsDayGroupSerializer(many=True)


class NewsFactsSerializer(serializers.Serializer):
    """As they are now. Only what fits the story is there."""

    match = NewsMatchFactsSerializer(allow_null=True)
    winners = NewsWinnersFactsSerializer(allow_null=True)
    entry = NewsEntryFactsSerializer(allow_null=True)
    programme = NewsProgrammeFactsSerializer(allow_null=True)
    day = NewsDayFactsSerializer(allow_null=True)


class NewsReadSerializer(NewsPostSerializer):
    event_id = serializers.UUIDField()
    photos = NewsPhotoSerializer(many=True, help_text="Those after the first one.")
    facts = NewsFactsSerializer()


class NewsGameSerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField(allow_blank=True)


class NewsPageSerializer(serializers.Serializer):
    posts = NewsPostSerializer(many=True)
    more = serializers.BooleanField()
    pinned = NewsPostSerializer(
        allow_null=True, help_text="On top of the first page. It is in the list too."
    )
    games = NewsGameSerializer(many=True, help_text="Those that have news.")
    kinds = serializers.ListField(
        child=serializers.ChoiceField(choices=NewsKind.choices),
        help_text="Those that the event has.",
    )


# ---- The media team ----------------------------------------------------------------------------


class NewsDeskPostSerializer(NewsPostSerializer):
    photos = NewsPhotoSerializer(many=True, help_text="Those after the first one.")
    state = serializers.ChoiceField(choices=NewsPost.State.choices)
    version = serializers.IntegerField()
    ready = serializers.BooleanField(help_text="False: the result it speaks of is gone.")
    outdated = serializers.BooleanField(
        help_text="It is posted, and there is another result since then."
    )
    may_change = serializers.BooleanField(help_text="This person can correct words and photos.")
    may_decide = serializers.ListField(
        child=serializers.ChoiceField(choices=DECISIONS),
        help_text="What this person can decide about it now.",
    )
    author = serializers.CharField(allow_blank=True)
    author_hi = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()


class NewsDeskSerializer(serializers.Serializer):
    event_title = serializers.CharField()
    event_title_hi = serializers.CharField()
    can_post = serializers.BooleanField()
    can_change_lines = serializers.BooleanField()
    waiting = serializers.IntegerField()
    posts = NewsDeskPostSerializer(many=True)


class NewsDecideSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=DECISIONS)
    version = serializers.IntegerField()


class NewsChangeSerializer(NewsCaptionSerializer):
    version = serializers.IntegerField()
    heading = serializers.CharField(max_length=HEADING_MAX, required=False, allow_blank=True)
    heading_hi = serializers.CharField(max_length=HEADING_MAX, required=False, allow_blank=True)
    body = serializers.CharField(max_length=BODY_MAX, required=False, allow_blank=True)
    body_hi = serializers.CharField(max_length=BODY_MAX, required=False, allow_blank=True)
    photo_public = serializers.BooleanField(required=False)
    result = serializers.ChoiceField(
        choices=RESULTS, required=False, help_text="What to do after another result came in."
    )


class NewsPinSerializer(serializers.Serializer):
    until = serializers.ChoiceField(
        choices=PINS, help_text="Until the night, the next night or the end of the event."
    )
    version = serializers.IntegerField()


class NewsPhotoSendSerializer(NewsCaptionSerializer):
    photo = serializers.FileField(required=False)
    entry_photo = serializers.UUIDField(
        required=False, allow_null=True, default=None, help_text="A photo of a participant instead."
    )


class NewsFirstPhotoSerializer(NewsPhotoSendSerializer):
    version = serializers.IntegerField()


class NewsMorePhotoSerializer(NewsPhotoSendSerializer):
    id = serializers.UUIDField(help_text="Made by the phone; sending it again changes nothing.")
