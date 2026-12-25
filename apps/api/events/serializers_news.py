"""Spec 013 story 7: news from ready lines."""

from __future__ import annotations

from rest_framework import serializers

from events.models import NewsKind, NewsPost, PunchLine
from events.services.news import PLACES

PHOTO = [("NONE", "No photo"), ("MEMBERS", "Members only"), ("EVERYONE", "Everyone")]
SUBJECT = [("match", "A match"), ("category", "A result"), ("performance", "A performance")]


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


class NewsValueSerializer(serializers.Serializer):
    place = serializers.ChoiceField(choices=[(p, p) for p in PLACES])
    text = serializers.CharField()
    text_hi = serializers.CharField()


class NewsSubjectSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=SUBJECT)
    id = serializers.UUIDField()
    title = serializers.CharField()
    title_hi = serializers.CharField()
    round_label = serializers.CharField()
    round_label_hi = serializers.CharField()
    walkover = serializers.BooleanField()
    values = NewsValueSerializer(many=True, help_text="What can be filled into a line.")


class NewsWritingSerializer(serializers.Serializer):
    event_title = serializers.CharField()
    event_title_hi = serializers.CharField()
    can_post = serializers.BooleanField(help_text="False: the news waits for an organizer.")
    at_once = serializers.BooleanField(help_text="A trusted journalist: posted without waiting.")
    lines = PunchLineSerializer(many=True)
    subjects = NewsSubjectSerializer(many=True)


class NewsSendSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="Made by the phone; sending it again changes nothing.")
    kind = serializers.ChoiceField(choices=NewsKind.choices)
    line = serializers.UUIDField()
    subject_type = serializers.ChoiceField(
        choices=SUBJECT, required=False, allow_blank=True, default=""
    )
    subject_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    heading = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    body = serializers.CharField(max_length=1500, required=False, allow_blank=True, default="")
    # `allow_null`: a form that says nothing would otherwise mean "no".
    photo_public = serializers.BooleanField(
        required=False, allow_null=True, default=None, help_text="Everybody sees it, unless false."
    )
    photo = serializers.FileField(required=False)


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
    line = serializers.CharField()
    line_hi = serializers.CharField()
    heading = serializers.CharField(allow_blank=True)
    body = serializers.CharField(allow_blank=True)
    photo = serializers.ChoiceField(choices=PHOTO, help_text="Who may see the photo, if any.")
    photo_ratio = serializers.IntegerField(
        allow_null=True, help_text="100 times the width over the height."
    )
    posted_at = serializers.DateTimeField(allow_null=True)


class NewsPageSerializer(serializers.Serializer):
    posts = NewsPostSerializer(many=True)
    more = serializers.BooleanField()


class NewsDeskPostSerializer(NewsPostSerializer):
    state = serializers.ChoiceField(choices=NewsPost.State.choices)
    version = serializers.IntegerField()
    ready = serializers.BooleanField(help_text="False: the result it speaks of is gone.")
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
    decision = serializers.ChoiceField(
        choices=[("POST", "Post"), ("REFUSE", "Refuse"), ("HIDE", "Hide"), ("SHOW", "Show")]
    )
    version = serializers.IntegerField()


class NewsChangeSerializer(serializers.Serializer):
    version = serializers.IntegerField()
    heading = serializers.CharField(max_length=120, required=False, allow_blank=True)
    body = serializers.CharField(max_length=1500, required=False, allow_blank=True)
    photo_public = serializers.BooleanField(required=False)
