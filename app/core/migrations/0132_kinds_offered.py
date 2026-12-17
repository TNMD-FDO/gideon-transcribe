# The kind of recording, chosen before Record (v1.295.0; Phase 3 chapters 1
# and 2). Two columns: what a Summary template is offered for on the New
# recording page (a meeting, a dictation), and a person's usual kind of
# dictation in their Default Dictation preferences.
#
# The shipped Dictation memo is the kind "As dictated" from here on. An
# office that already has it keeps its wording and its version; its name and
# the line under it move to the new ones only while they are still the ones
# the app shipped, and it is ticked for a dictation. The other ten kinds are
# made the first time the templates are wanted, as every shipped one is.

from django.db import migrations, models

WAS_NAME = "Dictation memo"
WAS_LINE = "The dictated words written out as the document, nothing summarised."
NOW_NAME = "As dictated"
NOW_LINE = "Your words typed up clean. Nothing cut, nothing added."


def as_dictated(apps, schema_editor):
    SummaryTemplate = apps.get_model("core", "SummaryTemplate")
    for row in SummaryTemplate.objects.filter(built_in=True, key="dictation"):
        if row.name == WAS_NAME:
            row.name = NOW_NAME
        if row.description in ("", WAS_LINE):
            row.description = NOW_LINE
        row.offered_for = ["dictation"]
        row.save(update_fields=["name", "description", "offered_for"])


def dictation_memo(apps, schema_editor):
    SummaryTemplate = apps.get_model("core", "SummaryTemplate")
    for row in SummaryTemplate.objects.filter(built_in=True, key="dictation"):
        if row.name == NOW_NAME:
            row.name = WAS_NAME
        if row.description == NOW_LINE:
            row.description = WAS_LINE
        row.save(update_fields=["name", "description"])


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0131_speakers_said"),
    ]

    operations = [
        migrations.AddField(
            model_name="summarytemplate",
            name="offered_for",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="dictationpreferences",
            name="kind",
            field=models.CharField(blank=True, default="", max_length=40),
        ),
        migrations.RunPython(as_dictated, dictation_memo),
    ]
