# What stopped the store being opened (v1.278.0). Two short columns on the
# one row the Status page's Backup line is read from: the cause of the last
# failed backup and of the last failed Restore drill, each one of a fixed
# list (the account expired, the key refused, the host key changed and the
# rest), or empty. Until now a store that answered and said no was recorded
# only as "target_unreachable", and nobody could tell why from the page.
# Nothing is filled in for the past: an old failure keeps its empty cause
# until the next run records one.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0126_recorded_here_folders"),
    ]

    operations = [
        migrations.AddField(
            model_name="backupstatus",
            name="last_snapshot_cause",
            field=models.CharField(blank=True, default="", max_length=40),
        ),
        migrations.AddField(
            model_name="backupstatus",
            name="last_drill_cause",
            field=models.CharField(blank=True, default="", max_length=40),
        ),
    ]
