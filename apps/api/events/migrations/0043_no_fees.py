"""The site does not mention fees (ADR 0013): amounts, how they were counted, and who pays none."""

from django.db import migrations


def forget_fee_stamps(apps, schema_editor):  # noqa: ANN001, ANN201
    modules = apps.get_model("events", "ActivityModule").objects
    for module in modules.only("pk", "field_updated_at").iterator():
        stamps = module.field_updated_at
        if isinstance(stamps, dict) and "entry_fee_amount" in stamps:
            stamps.pop("entry_fee_amount")
            modules.filter(pk=module.pk).update(field_updated_at=stamps)


class Migration(migrations.Migration):
    dependencies = [("events", "0042_no_invoices")]

    operations = [
        migrations.RunPython(forget_fee_stamps, migrations.RunPython.noop),
        migrations.DeleteModel(name="FeeWaiver"),
        migrations.RemoveField(model_name="activitymodule", name="entry_fee_amount"),
        migrations.RemoveField(model_name="activitymodule", name="fee_billing_basis_override"),
        migrations.RemoveField(model_name="festival", name="fee_billing_basis"),
        migrations.RemoveField(model_name="festival", name="fee_instructions"),
        migrations.RemoveField(model_name="festival", name="fee_instructions_hi"),
    ]
