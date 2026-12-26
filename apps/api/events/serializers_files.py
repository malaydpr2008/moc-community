"""Spec 076: what the page "Import and export" sends and gets."""

from __future__ import annotations

import json

from rest_framework import serializers

from events.services.files.words import Entry

STATUSES = [("new", "New"), ("changed", "Changed"), ("same", "The same")]
QUESTIONS = [
    ("game", "Which game"),
    ("group", "Which group"),
    ("team", "Which team"),
    ("person", "Who is it"),
    ("limit", "More games than one person may play"),
    ("withdrawn", "Players who do not play any more, says the file"),
    ("missing", "Players the file does not name"),
    ("details", "Details that differ from the site"),
]
LANGUAGES = ("en", "hi")
MOST_ANSWERS = 3000


class FileUploadSerializer(serializers.Serializer):
    """A file or pasted text, and what was answered so far."""

    file = serializers.FileField(required=False, allow_empty_file=True)
    text = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)
    game = serializers.UUIDField(required=False, allow_null=True)
    answers = serializers.CharField(
        required=False, allow_blank=True, help_text="JSON: the id of a question to the answer."
    )
    lang = serializers.ChoiceField(choices=LANGUAGES, required=False, default="en")

    def validate_answers(self, value: str) -> dict[str, str]:
        try:
            said = json.loads(value or "{}")
        except json.JSONDecodeError:
            said = None
        if not isinstance(said, dict) or len(said) > MOST_ANSWERS:
            raise serializers.ValidationError("not_understood")
        return {str(k)[:100]: str(v)[:200] for k, v in said.items() if v}


class FileSaveSerializer(FileUploadSerializer):
    seal = serializers.CharField(
        max_length=64, help_text="From the check: only what was shown is saved."
    )


class FileNoteSerializer(serializers.Serializer):
    """Something to look at. ``code`` is translated by the page; the rest are its words."""

    code = serializers.CharField()
    what = serializers.CharField(required=False)
    value = serializers.CharField(required=False)
    date = serializers.CharField(required=False)
    count = serializers.IntegerField(required=False)
    limit = serializers.IntegerField(required=False)
    names = serializers.ListField(child=serializers.CharField(), required=False)


class FileChangeSerializer(serializers.Serializer):
    what = serializers.CharField()
    was = serializers.CharField()
    will = serializers.CharField()


class FilePersonSerializer(serializers.Serializer):
    name = serializers.CharField()
    name_hi = serializers.CharField()
    partner = serializers.CharField()
    partner_hi = serializers.CharField()
    partner_known = serializers.BooleanField()
    village = serializers.CharField()
    roles = serializers.ListField(child=serializers.CharField())
    status = serializers.ChoiceField(choices=STATUSES)
    known = serializers.BooleanField(help_text="The person is on the site already.")
    fills = serializers.ListField(
        child=serializers.CharField(), help_text="Details of the person that the file adds."
    )
    looking = serializers.BooleanField(help_text="Looks for a partner.")
    changes = FileChangeSerializer(many=True, help_text="Status, title or note of the entry.")
    sheet = serializers.CharField()
    line = serializers.IntegerField()
    notes = FileNoteSerializer(many=True)


class FileThingSerializer(serializers.Serializer):
    id = serializers.UUIDField(allow_null=True)
    name = serializers.CharField()
    name_hi = serializers.CharField()
    status = serializers.ChoiceField(choices=STATUSES)
    changes = FileChangeSerializer(many=True)
    notes = FileNoteSerializer(many=True)


class FileTeamSerializer(FileThingSerializer):
    players = FilePersonSerializer(many=True)
    out = serializers.ListField(child=serializers.CharField(), help_text="Who leaves the team.")


class FileGroupSerializer(FileThingSerializer):
    written_as = serializers.ListField(child=serializers.CharField())
    kind = serializers.ChoiceField(choices=Entry.choices)
    teams = FileTeamSerializer(many=True)
    entries = FilePersonSerializer(many=True)


class FileGameSerializer(FileThingSerializer):
    written_as = serializers.ListField(child=serializers.CharField())
    groups = FileGroupSerializer(many=True)


class FileChoiceSerializer(serializers.Serializer):
    value = serializers.CharField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    note = serializers.CharField()


class FileLineSerializer(serializers.Serializer):
    sheet = serializers.CharField()
    line = serializers.IntegerField()
    text = serializers.CharField()


class FileLeftSerializer(FileLineSerializer):
    why = serializers.CharField()


class FileDifferentSerializer(serializers.Serializer):
    name = serializers.CharField()
    fields = serializers.ListField(child=serializers.CharField())


class FileAboutSerializer(serializers.Serializer):
    """The words of a question; which ones are there depends on its kind."""

    name = serializers.CharField(required=False)
    game = serializers.CharField(required=False)
    group = serializers.CharField(required=False)
    team = serializers.CharField(required=False)
    places = serializers.ListField(child=serializers.CharField(), required=False)
    names = serializers.ListField(child=serializers.CharField(), required=False)
    count = serializers.IntegerField(required=False)
    bucket = serializers.CharField(required=False)
    combined = serializers.IntegerField(required=False)
    differs = serializers.CharField(
        required=False, help_text="What the file says about this name and the site does not."
    )
    limit = serializers.IntegerField(required=False)
    people = FileDifferentSerializer(many=True, required=False)


class FileQuestionSerializer(serializers.Serializer):
    id = serializers.CharField()
    kind = serializers.ChoiceField(choices=QUESTIONS)
    about = FileAboutSerializer()
    choices = FileChoiceSerializer(many=True)
    suggest = serializers.CharField()
    answer = serializers.CharField()
    lines = FileLineSerializer(many=True)
    count = serializers.IntegerField()
    needed = serializers.BooleanField(help_text="Nothing is saved before it is answered.")


class FileSheetSerializer(serializers.Serializer):
    name = serializers.CharField()
    count = serializers.IntegerField()


class FileColumnSerializer(serializers.Serializer):
    text = serializers.CharField()
    field = serializers.CharField()


class FileReadSerializer(serializers.Serializer):
    name = serializers.CharField()
    layout = serializers.CharField()
    sheets = FileSheetSerializer(many=True)
    columns = FileColumnSerializer(many=True)
    unused = serializers.ListField(child=serializers.CharField())
    private = serializers.ListField(child=serializers.CharField())
    nameless = serializers.ListField(child=serializers.CharField())


class FileCheckSerializer(serializers.Serializer):
    """What a file would do. The seal goes along when it is saved."""

    file = FileReadSerializer()
    questions = FileQuestionSerializer(many=True)
    games = FileGameSerializer(many=True)
    left = FileLeftSerializer(many=True)
    counts = serializers.DictField(child=serializers.IntegerField())
    seal = serializers.CharField()


class FileSavedSerializer(FileCheckSerializer):
    saved = serializers.BooleanField()
    import_id = serializers.UUIDField(allow_null=True, help_text="Empty when nothing changed.")


class FileNotSavedSerializer(serializers.Serializer):
    code = serializers.CharField(
        help_text="questions_open: answer them first. changed_meanwhile: look at the new check."
    )
    detail = serializers.CharField()
    check = FileCheckSerializer()
