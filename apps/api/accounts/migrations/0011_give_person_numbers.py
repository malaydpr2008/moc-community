"""Spec 037: everyone who is already here gets a number, the oldest card first."""

from django.db import migrations


def give_numbers(apps, schema_editor):
    MemberProfile = apps.get_model("accounts", "MemberProfile")
    PersonNumber = apps.get_model("accounts", "PersonNumber")
    waiting = MemberProfile.objects.filter(person_no__isnull=True).order_by("created_at", "id")
    for member_id in list(waiting.values_list("id", flat=True)):
        number = PersonNumber.objects.create(member_id=member_id).pk
        MemberProfile.objects.filter(pk=member_id).update(person_no=number)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0010_person_number")]
    operations = [migrations.RunPython(give_numbers, migrations.RunPython.noop)]
