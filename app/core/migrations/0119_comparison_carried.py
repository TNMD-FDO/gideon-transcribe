# A person's decisions on a Comparison's claims are carried across Compare
# again (Phase 13 chapter 9, v1.254.0). One column on the comparison holds
# what was taken off the one before while the new one is read, and afterwards
# what found no claim to rest on. Nothing is rewritten: it starts empty, and
# the decisions themselves live in the claims the comparison already keeps.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0118_maintenance_window"),
    ]

    operations = [
        migrations.AddField(
            model_name="comparison",
            name="carried",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
