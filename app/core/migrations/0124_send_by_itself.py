# "Then send it to" (Phase 3, v1.264.0). Two columns on the Recording hold
# the colleague named before Record and, when it could not be sent, why; one
# on the DictationShare says the share was made by the app as the recording
# finished and not by a press. Nothing is rewritten: every recording there is
# starts with nobody to send to, and every share there is was a press.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0123_recording_memo_wanted"),
    ]

    operations = [
        migrations.AddField(
            model_name="recording",
            name="send_to",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="recording",
            name="send_problem",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="dictationshare",
            name="automatic",
            field=models.BooleanField(default=False),
        ),
    ]
