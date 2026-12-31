# Every line is sent for English where a language was chosen (v1.320.4;
# Phase 1 chapter 7, "Translation from the words as spoken").
#
# Cohere Transcribe names no language, so under Spanish the service labels
# each line Spanish or English by its small words. Until this Release a line
# labelled English was not sent for English, and a line that changed
# language part way kept its Spanish. From this Release every line of such a
# Transcript is sent, under the language chosen in the box, as every line
# already was for every other language chosen there.
#
# This step is for the Recordings translated before it: one run is queued
# for every Transcript written by Cohere Transcribe, with Translate to
# English and a language other than English chosen, that holds a line
# labelled English with no English written. No line is changed here; the
# minute sweep starts the run as it starts any run left queued without a
# task.
#
# No column is added or changed; only rows of the runs' table are written.

from django.db import migrations

LIVE = ("queued", "running")
COHERE_TRANSCRIBE = "cohere-transcribe"


def _recogniser(provenance):
    """Which model wrote the words, from the first Run that says, as
    exports.recogniser_of reads it."""
    for run in (provenance or {}).values():
        if isinstance(run, dict):
            which = (run.get("settings_used") or {}).get("recogniser")
            if which:
                return str(which)
    return "whisper"


def queue_the_runs(apps, schema_editor):
    Segment = apps.get_model("core", "Segment")
    Transcript = apps.get_model("core", "Transcript")
    Translation = apps.get_model("core", "Translation")
    chosen = (
        Transcript.objects.filter(recording__translate=True)
        .exclude(recording__spoken_language="")
        .exclude(recording__spoken_language__istartswith="en")
    )
    for transcript in chosen.iterator():
        if _recogniser(transcript.provenance) != COHERE_TRANSCRIBE:
            continue
        waiting = sum(
            1
            for text in Segment.objects.filter(
                transcript_id=transcript.pk,
                same_as_other_side=False,
                language__istartswith="en",
                english="",
            ).values_list("text", flat=True)
            if (text or "").strip()
        )
        if not waiting:
            continue
        if Translation.objects.filter(
            transcript_id=transcript.pk, state__in=LIVE
        ).exists():
            continue
        Translation.objects.create(
            transcript_id=transcript.pk,
            state="queued",
            how="every_line",
            lines=waiting,
        )


def nothing(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0140_lines_handed_back"),
    ]

    operations = [
        migrations.RunPython(queue_the_runs, nothing),
    ]
