# From v1.260.3 a proposed event that was accepted waits again when the note
# it became is removed whole. This puts right the rows left behind before
# then: a proposal marked accepted whose line no longer carries any note. It
# kept its accepted pill and a link to a note that was gone, and kept the
# assistant from proposing at that moment again. Only that case is touched:
# an accepted proposal pointing at no line at all is left as it is, since a
# transcript processed again carries its notes to the new lines and the
# pointer is lost while the note is not. No schema change; the reverse does
# nothing.

from django.db import migrations


def wait_again(apps, schema_editor):
    Proposal = apps.get_model("core", "Proposal")
    Proposal.objects.filter(
        state="accepted", note_segment__isnull=False, note_segment__note=""
    ).update(
        state="waiting",
        decided_by=None,
        decided=None,
        note_segment=None,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0120_translation_left_why"),
    ]

    operations = [
        migrations.RunPython(wait_again, migrations.RunPython.noop),
    ]
