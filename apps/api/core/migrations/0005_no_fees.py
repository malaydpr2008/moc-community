"""The site does not mention fees (ADR 0013): the purpose text and the change history follow."""

from django.db import migrations, models

FEE_SENTENCES = (
    (
        "purpose_en",
        "does not collect any fees and does not decide anything about an event",
        "does not decide anything about an event",
    ),
    (
        "purpose_hi",
        "यह मंच कोई शुल्क नहीं लेता और आयोजन से जुड़ा कोई निर्णय नहीं करता",
        "यह मंच आयोजन से जुड़ा कोई निर्णय नहीं करता",
    ),
)
MONEY_WORDS = ("fee", "paid", "payment", "payable", "amount", "receipt", "invoice")


def is_about_money(key: str) -> bool:
    return any(word in key.split("_") or f"{word}s" in key.split("_") for word in MONEY_WORDS)


def forward(apps, schema_editor):  # noqa: ANN001, ANN201
    for site in apps.get_model("core", "SiteSettings").objects.all():
        for field, old, new in FEE_SENTENCES:
            setattr(site, field, getattr(site, field).replace(old, new))
        site.save(update_fields=[field for field, _, _ in FEE_SENTENCES])

    history = apps.get_model("core", "HistoryEntry").objects
    # These say who pays nothing and why, and nothing else.
    history.filter(action__startswith="fee_waiver.").delete()
    for entry in history.exclude(changes={}).iterator():
        if not isinstance(entry.changes, dict):
            continue
        kept = {k: v for k, v in entry.changes.items() if not is_about_money(k)}
        if len(kept) == len(entry.changes):
            continue
        if not kept and entry.action.endswith(".settings_changed"):
            entry.delete()  # Only the fee was changed.
        else:
            entry.changes = kept
            entry.save(update_fields=["changes"])


class Migration(migrations.Migration):
    dependencies = [("core", "0004_platform_line")]

    operations = [
        migrations.AlterField(
            model_name="sitesettings",
            name="purpose_en",
            field=models.TextField(blank=True, default='This is a digital simulation and management platform for our community events. We keep the entries, draws, schedules, scores and results in one place, so that every event runs smoothly. The platform does not decide anything about an event. That is up to the event organizer.'),  # noqa: E501
        ),
        migrations.AlterField(
            model_name="sitesettings",
            name="purpose_hi",
            field=models.TextField(blank=True, default='यह हमारे सामुदायिक आयोजनों का डिजिटल सिमुलेशन एवं प्रबंधन मंच है। हम प्रविष्टियाँ, ड्रॉ, समय-सारणी, स्कोर और परिणाम एक ही जगह रखते हैं, ताकि हर आयोजन सुचारु रूप से चले। यह मंच आयोजन से जुड़ा कोई निर्णय नहीं करता। वे निर्णय आयोजक करते हैं।'),  # noqa: E501
        ),
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
