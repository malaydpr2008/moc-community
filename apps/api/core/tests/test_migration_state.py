"""migration_state --check-runnable refuses a database that is ahead of the code (spec 008)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.db.migrations.recorder import MigrationRecorder


@pytest.mark.django_db
def test_runnable_when_the_database_matches_the_code():
    out = StringIO()
    call_command("migration_state", "--check-runnable", stdout=out)
    assert "runnable" in out.getvalue()


@pytest.mark.django_db
def test_refused_when_the_database_has_an_unknown_migration():
    MigrationRecorder.Migration.objects.create(app="core", name="9999_from_a_newer_release")
    out, err = StringIO(), StringIO()
    with pytest.raises(SystemExit) as exit_info:
        call_command("migration_state", "--check-runnable", stdout=out, stderr=err)
    assert exit_info.value.code == 1
    assert "core.9999_from_a_newer_release" in out.getvalue()
