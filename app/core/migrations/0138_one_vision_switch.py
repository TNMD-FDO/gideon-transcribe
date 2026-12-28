# One master switch for Vision (v1.315.0). Until now two switches both had
# to be On for any video to be enriched: Vision, and Picture record for
# summaries, a name from before "Enrich with vision" existed. The second is
# folded into the first, and its row leaves the Vision page.
#
# One step of data, so that nothing starts enriching by surprise: an office
# that had Picture record for summaries Off is moved to Vision runs "asked",
# which is the nearest thing. Nothing is enriched until an Admin allows it,
# and the descriptions already made stay and still reach summaries and
# chats. An office that left the switch On, as it ships, needs no row and
# gets none. The old switch's stored row is left alone and never read, as
# the rows of every setting retired before it are.

from django.db import migrations


def move_to_asked(apps, schema_editor):
    Setting = apps.get_model("core", "Setting")
    stored = Setting.objects.filter(key="picture_record_available").first()
    if stored is None or stored.value != 0:
        return
    Setting.objects.update_or_create(
        key="vision_runs", defaults={"value": None, "text": "asked"}
    )


def nothing(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0137_endpoints"),
    ]

    operations = [
        migrations.RunPython(move_to_asked, nothing),
    ]
