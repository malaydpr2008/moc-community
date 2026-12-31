"""The programme that a migration adds to the library of a running site."""

from importlib import import_module

import pytest
from django.apps import apps

from events.models import ActivityType

add = import_module("events.migrations.0066_garba_in_library").add
pytestmark = pytest.mark.django_db


def test_it_is_added_once_as_a_stage_programme():
    ActivityType.objects.filter(slug="garba").delete()
    add(apps, None)
    add(apps, None)
    row = ActivityType.objects.get(slug="garba")
    assert (row.template_type, row.active) == ("JUDGE_RUBRIC", True)


def test_one_that_somebody_added_by_hand_stays_alone():
    ActivityType.objects.filter(slug="garba").delete()
    ActivityType.objects.create(slug="our-own", name="garba", template_type="PARTICIPATION")
    add(apps, None)
    assert ActivityType.objects.filter(name__iexact="garba").count() == 1
