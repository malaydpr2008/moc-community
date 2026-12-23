"""Spec 051: offers to help, for the person and for the organizers."""

from __future__ import annotations

from rest_framework import serializers

from events.models import VolunteerRequest
from events.serializers_people import NamedSerializer

Task = VolunteerRequest.Task
# Fixed here and not taken from the role's choices: a task can never be more than this.
TASK_ROLES = [
    ("SCORER", "Scorer"),
    ("JUDGE", "Judge"),
    ("JOURNALIST", "Journalist"),
    ("MATCH_STARTER", "Match starter"),
]
# Permanent controls (spec 055, story 3).
CONTROLS = [
    ("JOURNALIST", "Journalist"),
    ("TRUSTED_WRITER", "Trusted journalist"),
    ("MATCH_STARTER", "Match starter"),
    ("STAGE", "Stage list"),
    ("TRUSTED_SCORER", "Trusted scorer"),
]


def _tasks(**kwargs) -> serializers.ListField:  # noqa: ANN003
    return serializers.ListField(child=serializers.ChoiceField(choices=Task.choices), **kwargs)


def _half_days(**kwargs) -> serializers.ListField:  # noqa: ANN003
    return serializers.ListField(
        child=serializers.RegexField(r"^[1-9][MA]$"),
        max_length=18,
        help_text='"1M": morning of day 1, "2A": afternoon of day 2. Empty: any time.',
        **kwargs,
    )


class _EventSerializer(serializers.Serializer):
    title = serializers.CharField()
    title_hi = serializers.CharField()
    start_date = serializers.DateField(allow_null=True)
    days = serializers.IntegerField()


class MyVolunteeringSerializer(_EventSerializer):
    offered = _tasks(help_text="Tasks that can be chosen now. Empty: nobody is needed.")
    status = serializers.ChoiceField(
        choices=VolunteerRequest.Status.choices, allow_blank=True, help_text="Empty: no offer yet."
    )
    tasks = _tasks()
    approved_tasks = _tasks()
    half_days = _half_days()
    plays = NamedSerializer(many=True, help_text="Games the person plays in.")
    group_link = serializers.CharField(
        allow_blank=True, help_text="WhatsApp group, only for approved people who are not under 18."
    )
    ask_parents = serializers.BooleanField(help_text="Approved, but under 18: no group link.")


class OfferHelpSerializer(serializers.Serializer):
    tasks = _tasks(max_length=len(Task.values), help_text="Empty: take the offer back.")
    half_days = _half_days(required=False, default=list)


class GivenTaskSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    role = serializers.ChoiceField(choices=TASK_ROLES)
    place = serializers.CharField(allow_blank=True, help_text="A game. Empty: the whole event.")
    place_hi = serializers.CharField(allow_blank=True)
    half_day = serializers.CharField(help_text='"ALL", "1M" or "2A".')


class GiveTaskSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="The person's request to help.")
    role = serializers.ChoiceField(choices=TASK_ROLES)
    module_id = serializers.UUIDField(allow_null=True, required=False, default=None)
    half_day = serializers.RegexField(r"^(ALL|[1-9][MA])$")


class VolunteerControlSerializer(serializers.Serializer):
    control = serializers.ChoiceField(choices=CONTROLS)
    lasting = serializers.BooleanField(help_text="For later events too, given by a site admin.")


class SwitchControlsSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="The person's request to help.")
    on = serializers.ListField(
        child=serializers.ChoiceField(choices=CONTROLS), max_length=5, required=False, default=list
    )
    off = serializers.ListField(
        child=serializers.ChoiceField(choices=CONTROLS), max_length=5, required=False, default=list
    )


class GameChoiceSerializer(NamedSerializer):
    id = serializers.UUIDField()


class VolunteerPersonSerializer(serializers.Serializer):
    """What an organizer needs to decide. No phone number, email or age."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    name_hi = serializers.CharField()
    village_unit = serializers.CharField()
    village_unit_hi = serializers.CharField()
    tasks = _tasks()
    approved_tasks = _tasks()
    half_days = _half_days()
    status = serializers.ChoiceField(choices=VolunteerRequest.Status.choices)
    plays = NamedSerializer(many=True)
    under_18 = serializers.BooleanField()
    age_known = serializers.BooleanField()
    is_me = serializers.BooleanField()
    given = GivenTaskSerializer(many=True, help_text="Roles with an end, given as a task.")
    controls = VolunteerControlSerializer(many=True, help_text="Permanent controls that are on.")


class VolunteerListSerializer(_EventSerializer):
    people = VolunteerPersonSerializer(many=True)
    waiting = serializers.IntegerField()
    tasks_off = _tasks()
    group_link = serializers.CharField(allow_blank=True, help_text="Only for organizers.")
    manages = serializers.BooleanField(help_text="May change the settings of this page.")
    is_owner = serializers.BooleanField(help_text="May give the trusted controls.")
    lasting = serializers.BooleanField(help_text="What this person gives stays for later events.")
    games = GameChoiceSerializer(many=True)


class DecideVolunteersSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=500)
    decision = serializers.ChoiceField(
        choices=[("APPROVE", "Approve"), ("DECLINE", "Decline"), ("UNDO", "Undo")]
    )


class VolunteerTasksOffSerializer(serializers.Serializer):
    tasks_off = _tasks(max_length=len(Task.values))


class VolunteerGroupSerializer(serializers.Serializer):
    link = serializers.CharField(
        allow_blank=True, max_length=300, help_text="https://chat.whatsapp.com/… Empty: remove it."
    )
