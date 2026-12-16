# Checked lines (v1.284.0; Phase 5 chapter 3, "Naming line by line"). One
# column on a line: whether a person has said, for that line itself, whose it
# is. False on every line there is today; nothing is filled in for the past,
# so a Transcript from before this release starts with no line checked.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0129_voices_again"),
    ]

    operations = [
        migrations.AddField(
            model_name="segment",
            name="checked",
            field=models.BooleanField(default=False),
        ),
    ]
