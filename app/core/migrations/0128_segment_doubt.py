# Doubtful words (v1.279.0). One column on a line of a Transcript: the mark
# the transcription service puts on a line of a Recording whose audio it
# could not follow (a run of words written again and again and kept once, or
# a line of a stretch where most words found no place in the sound). Empty
# on every line there is today and on every line of a Recording the catch
# does not act on; nothing is filled in for the past, and a Transcript
# already made changes only when somebody presses Process again.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0127_backup_causes"),
    ]

    operations = [
        migrations.AddField(
            model_name="segment",
            name="doubt",
            field=models.JSONField(blank=True, null=True),
        ),
    ]
