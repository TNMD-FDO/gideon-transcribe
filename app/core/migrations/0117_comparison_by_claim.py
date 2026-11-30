# The whole-case comparison by claim (Phase 13 chapter 4, v1.249.0): the
# claims read off the report once, which recordings were read, and what the
# last reading did. Four columns on the comparison; nothing is rewritten, and
# a comparison made before this is drawn as it was until its Compare again.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0116_transcription_notice_as_shipped"),
    ]

    operations = [
        migrations.AddField(
            model_name="comparison",
            name="by_claim",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="comparison",
            name="claims",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="comparison",
            name="scope",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name="comparison",
            name="together",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
