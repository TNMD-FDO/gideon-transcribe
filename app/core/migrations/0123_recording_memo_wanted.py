# "Automatically write and include the memo" (Phase 3, v1.263.0). One column
# on the Recording says the person ticked it on the New recording page before
# pressing Record, so the memo or summary is asked for as the Transcript
# lands. Nothing is rewritten: it starts False for every recording there is.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0122_summary_after_vision"),
    ]

    operations = [
        migrations.AddField(
            model_name="recording",
            name="memo_wanted",
            field=models.BooleanField(default=False),
        ),
    ]
