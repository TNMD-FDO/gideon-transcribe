"""People: inside a Case, a Speaker's name means a person.

Every Speaker in the Case's Transcripts given the same name is the same
Person; the name is the link, and there is no separate assignment step. A
Person holds a name, an optional Role from the Admin-kept list, and notes;
lives only inside its Case; and stays until someone deletes or merges it.

The build's decision on the chapter's open point: there is no Person link on
the Segment. The link is the name itself, kept equal in the same transaction
by the operations here, which is what the chapter says the link must be kept
equal to anyway. Nothing about a Person is ever logged but its id and its
Case's name.
"""

from __future__ import annotations

import uuid

from django.db import models, transaction
from django.db.models.functions import Lower

from core import audit, settings_store

# Notes are a few lines for people, never for the AI assistant.
NOTES_LENGTH = 1000


class Person(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(
        "core.Case", on_delete=models.CASCADE, related_name="people"
    )
    name = models.CharField(max_length=60)
    role = models.CharField(max_length=40, blank=True, default="")
    notes = models.TextField(max_length=NOTES_LENGTH, blank=True, default="")
    # The spellings the engine has been heard to give this name (Phase 9
    # chapter 2, Also heard as): a list of strings, never sent to recognition.
    also_heard_as = models.JSONField(default=list, blank=True)
    # The names people use for this Person on the recordings ("Mama",
    # "Coach", a first name; ADR 0021, Also called; v1.140.0): a list of
    # strings. Each goes to recognition as vocabulary, to Suggest names'
    # name rules, to Search and to Gideon. Neither list labels a Speaker:
    # the label on every page is the Person's name.
    also_called = models.JSONField(default=list, blank=True)
    # The Voice print (Phase 5 chapter 2 in force, ADR 0021 decision 6,
    # v1.144.0): {"vector": [...], "parts": {recording id: {"vector",
    # "label", "lines", "seconds", "how", "by", "at"}}, "scope": "case"},
    # learnt only from names and matches people accept; None until then.
    # Content: never logged, exported or sent anywhere; deleted with the
    # Person, by Unlearn, or when the Admin's switch goes off. The scope
    # and kept_for_unit are the hook for the unit's voice book (V4b),
    # always "case" and False until that release.
    voice_print = models.JSONField(null=True, blank=True)
    voice_scope = models.CharField(max_length=10, default="case")
    kept_for_unit = models.BooleanField(default=False)
    voice_unlearnt_at = models.DateTimeField(null=True, blank=True)
    voice_unlearnt_by = models.CharField(max_length=150, blank=True, default="")
    added_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    created = models.DateTimeField(auto_now_add=True)
    changed = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"), "case", name="one_person_per_name_in_a_case"
            )
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def label(self) -> str:
        """The snapshot label an audit row carries: the id, never the name."""
        return f"Person {self.pk} in {self.case.name}"

    def shown(self) -> str:
        """Name (Role) when a Role is set, for the Known names line and the badges."""
        return f"{self.name} ({self.role})" if self.role else self.name

    def segments(self):
        """Every Segment in the Case's Transcripts that carries this Person's name."""
        from core.jobs import Segment

        return Segment.objects.filter(
            transcript__recording__case=self.case, speaker__iexact=self.name.strip()
        )

    def recordings(self, spoken: dict | None = None, rows: dict | None = None):
        """The Recordings the Person appears in, with the first Segment of
        each, by title. Two queries on its own (v1.134.0: it had asked one
        per recording); none with `spoken` from speakers_in and `rows`, the
        case's Recordings by id, from a page that loaded them."""
        from core.recordings import Recording

        if spoken is None:
            spoken = speakers_in(self.case, self.name)
        firsts = spoken.get(self.name.strip().casefold(), {})
        if rows is None:
            rows = {
                one.pk: one for one in Recording.objects.filter(pk__in=list(firsts))
            }
        found = [
            (rows[recording_id], firsts[recording_id]["first"])
            for recording_id in firsts
            if recording_id in rows
        ]
        found.sort(key=lambda one: (one[0].title, str(one[0].pk)))
        return found


# Finding and making --------------------------------------------------------------


class CaseTerm(models.Model):
    """A name or a place in the Case vocabulary (Phase 9 chapter 2) that is
    not a Person: a place, an organisation, a person who never speaks. Its
    name goes to recognition with every recording added to the Case; its
    spellings stand for it in Search and are told to Gideon."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(
        "core.Case", on_delete=models.CASCADE, related_name="terms"
    )
    term = models.CharField(max_length=120)
    also_heard_as = models.JSONField(default=list, blank=True)
    added_by = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["term"]
        constraints = [
            models.UniqueConstraint(
                Lower("term"), "case", name="one_term_per_name_in_a_case"
            )
        ]

    def __str__(self) -> str:
        return self.term


def roles() -> list[str]:
    """The Speaker roles list, one per line, as the Admin keeps it."""
    text = settings_store.get("speaker_roles") or ""
    return [line.strip() for line in str(text).splitlines() if line.strip()]


def find(case, name: str) -> Person | None:
    return Person.objects.filter(case=case, name__iexact=(name or "").strip()).first()


def _row(event: str, person: Person, actor, request=None, **details) -> None:
    audit.write(
        audit.Category.CASES,
        event,
        actor=actor,
        request=request,
        affected_user=(
            person.case.owner
            if actor is not None and person.case.owner_id != actor.pk
            else None
        ),
        object_type="person",
        object_id=person.pk,
        object_label=person.label,
        **details,
    )


def join_or_create(
    case, name: str, *, by, how: str, request=None, role: str = "", notes: str = ""
) -> tuple[Person, bool]:
    """A name that matches a Person joins it; one that matches none makes one.

    `how` is the chapter's word for the way the Person came to be: typed on the
    tab, named in the viewer, suggestion accepted, moved in.
    """
    wanted = (name or "").strip()[:60]
    if not wanted:
        raise ValueError("a person needs a name")
    found = find(case, wanted)
    if found is not None:
        return found, False
    person = Person.objects.create(
        case=case, name=wanted, role=role[:40], notes=notes[:NOTES_LENGTH], added_by=by
    )
    # A term typed before the name was given to a speaker (v1.123.0): its
    # spellings move to the Person and the term goes, so the name is one entry.
    term = CaseTerm.objects.filter(case=case, term__iexact=wanted).first()
    if term is not None:
        person.also_heard_as = list(term.also_heard_as or [])
        person.save(update_fields=["also_heard_as"])
        term.delete()
    _row("Person added", person, by, request, how=how)
    return person, True


def on_named(
    recording, name: str, *, by, how: str, request=None, role: str = ""
) -> Person | None:
    """A Speaker was named inside a Case: the Person is joined or created.

    A Role given here goes on a Person made now and never on one that exists.
    """
    if recording.case_id is None or not (name or "").strip():
        return None
    from core import call_system
    from core.assistant import _is_a_label

    if _is_a_label(name) or call_system.is_system(name):
        return None
    person, _ = join_or_create(
        recording.case, name, by=by, how=how, request=request, role=role
    )
    return person


def moved_in(recording, *, by, request=None) -> int:
    """A Recording moved into a Case brings its named Speakers as People."""
    transcript = getattr(recording, "transcript", None)
    if transcript is None or recording.case_id is None:
        return 0
    from core.assistant import _is_a_label

    names = (
        transcript.segments.exclude(speaker="")
        .order_by("speaker")
        .values_list("speaker", flat=True)
        .distinct()
    )
    from core import call_system

    made = 0
    for name in names:
        if _is_a_label(name) or call_system.is_system(name):
            continue
        _, created = join_or_create(
            recording.case, name, by=by, how="moved in", request=request
        )
        made += int(created)
    return made


# The tab's operations ----------------------------------------------------------------


def rename(person: Person, new_name: str, *, by, request=None) -> int:
    """The Person and every linked Speaker across the Case, in one transaction."""
    wanted = (new_name or "").strip()[:60]
    if not wanted:
        raise ValueError("a person needs a name")
    other = find(person.case, wanted)
    if other is not None and other.pk != person.pk:
        raise ValueError("already in this case; merge instead")
    was = person.name
    with transaction.atomic():
        changed = person.segments().update(speaker=wanted)
        person.name = wanted
        person.save(update_fields=["name", "changed"])
        # The unit's voice book follows the name (v1.146.0).
        from core import voice_book

        voice_book.follow_rename(person, was)
    _row("Person renamed", person, by, request, segments_relinked=changed)
    return changed


def edit(
    person: Person,
    *,
    role: str | None = None,
    notes: str | None = None,
    by,
    request=None,
) -> list[str]:
    fields = []
    if role is not None and role != person.role:
        person.role = role[:40]
        fields.append("role")
    if notes is not None and notes != person.notes:
        person.notes = notes[:NOTES_LENGTH]
        fields.append("notes")
    if fields:
        person.save(update_fields=[*fields, "changed"])
        _row("Person edited", person, by, request, fields=fields)
        if "role" in fields:
            # A role no longer kept for the unit stops the keeping (v1.146.0).
            from core import voice_book

            voice_book.follow_role(person, by=by, request=request)
    return fields


def merge(merged: Person, survivor: Person, *, by, request=None) -> tuple[int, int]:
    """Every Speaker of the merged Person is renamed; the merged Person goes."""
    if merged.pk == survivor.pk or merged.case_id != survivor.case_id:
        raise ValueError("merge two different people of one case")
    from core import voice_book

    with transaction.atomic():
        voice_book.stop_keeping(merged, by=by, request=request, why="merged")
        recordings = (
            merged.segments()
            .values_list("transcript__recording_id", flat=True)
            .distinct()
            .count()
        )
        changed = merged.segments().update(speaker=survivor.name)
        if merged.notes.strip():
            survivor.notes = (
                f"{survivor.notes}\n\n{merged.name}: {merged.notes}".strip()
            )[:NOTES_LENGTH]
            survivor.save(update_fields=["notes", "changed"])
        _row(
            "Person merged",
            survivor,
            by,
            request,
            survivor=str(survivor.pk),
            merged=str(merged.pk),
            segments_relinked=changed,
            recordings=recordings,
        )
        merged.delete()
    return changed, recordings


def delete(person: Person, *, by, request=None) -> int:
    """The Person's Speakers go back to their labels; the row goes."""
    from core import queue, voice_book
    from core.jobs import Transcript

    unnamed = 0
    with transaction.atomic():
        voice_book.stop_keeping(person, by=by, request=request, why="deleted")
        transcripts = Transcript.objects.filter(
            pk__in=person.segments().values_list("transcript_id", flat=True).distinct()
        )
        for transcript in transcripts:
            unnamed += queue.unname(transcript, person.name)
        _row("Person deleted", person, by, request, segments_unnamed=unnamed)
        person.delete()
    return unnamed


# What the pages and the AI assistant read ------------------------------------------


def speakers_in(case, name: str | None = None) -> dict:
    """Every Speaker of the Case's Transcripts and where they speak, in one
    grouped query (v1.134.0): {name casefolded: {recording id: {"first":
    the first second, "own": how many of its lines are its own Side's,
    "name": the name as the Transcript spells it}}}.
    What the rename box, the Speakers tab and the Speakers page count from.
    With `name`, that one Speaker's rows alone."""
    from django.db.models import Count, Min, Q

    from core.jobs import Segment

    rows = Segment.objects.filter(transcript__recording__case=case).exclude(speaker="")
    if name is not None:
        rows = rows.filter(speaker__iexact=name.strip())
    found: dict = {}
    for row in (
        rows.values("speaker", "transcript__recording_id")
        .order_by()
        .annotate(
            first=Min("start"), own=Count("id", filter=Q(same_as_other_side=False))
        )
    ):
        key = row["speaker"].strip().casefold()
        where = found.setdefault(key, {})
        held = where.get(row["transcript__recording_id"])
        # One name spelt two ways is one Speaker: the earliest first second.
        if held is None:
            where[row["transcript__recording_id"]] = {
                "first": float(row["first"] or 0.0),
                "own": row["own"],
                "name": row["speaker"].strip(),
            }
        else:
            held["first"] = min(held["first"], float(row["first"] or 0.0))
            held["own"] += row["own"]
    return found


def unnamed_counts(spoken: dict) -> dict:
    """{recording id: how many Speakers still wear the app's own label},
    from speakers_in, for the recordings that have one."""
    from core.assistant import _is_a_label

    counts: dict = {}
    for key, where in spoken.items():
        if not _is_a_label(key.title()):
            continue
        for recording_id, row in where.items():
            if row["own"]:
                counts[recording_id] = counts.get(recording_id, 0) + 1
    return counts


def unnamed_by_recording(case, spoken: dict | None = None) -> list[tuple]:
    """(recording, how many unnamed) for every Recording whose Transcript has
    one, by title: two queries for the case (v1.134.0), none past the
    recordings' rows with `spoken` from speakers_in."""
    from core.recordings import Recording

    if spoken is None:
        spoken = speakers_in(case)
    counts = unnamed_counts(spoken)
    if not counts:
        return []
    return [
        (recording, counts[recording.pk])
        for recording in Recording.objects.filter(pk__in=list(counts))
        .select_related("transcript")
        .order_by("title")
    ]


def _in_a_case(recording) -> bool:
    """In a Case, and Folder management On: the People show only then."""
    from core import cases

    return recording.case_id is not None and cases.folder_management_on()


def by_also_called(case) -> dict[str, list[Person]]:
    """Each Also called form in the Case, casefolded, with the People that
    carry it (ADR 0021, v1.140.0). A form on two People is the shared form
    the name rules withhold a suggestion on."""
    out: dict[str, list[Person]] = {}
    if case is None:
        return out
    for person in Person.objects.filter(case=case):
        for form in person.also_called or []:
            key = " ".join(str(form).split()).casefold()
            if key:
                out.setdefault(key, []).append(person)
    return out


def known_names(recording) -> list[str]:
    """The Known names line's list: the Case's People first, then the Vocabularies."""
    names: list[str] = []
    seen: set[str] = set()

    def take(one: str, key: str | None = None) -> None:
        key = (key if key is not None else one).strip().casefold()
        if key and key not in seen:
            seen.add(key)
            names.append(one.strip())

    if _in_a_case(recording):
        for person in Person.objects.filter(case=recording.case):
            # Shown as "Name (Role)", but the name alone is what a Vocabulary
            # entry would repeat, so the name is the key.
            take(person.shown(), key=person.name)
        # The Case vocabulary's places and other names (Phase 9 chapter 2).
        for term in CaseTerm.objects.filter(case=recording.case):
            take(term.term)
    for word in recording.vocabulary or []:
        take(str(word))
    for line in str(settings_store.get("office_vocabulary") or "").splitlines():
        take(line)
    return names


def role_of(recording, name: str) -> str:
    """The Role of the Person a Speaker's name matches, inside a Case; else nothing."""
    if not _in_a_case(recording) or not name:
        return ""
    person = find(recording.case, name)
    return person.role if person else ""


def known_in(recording, name: str) -> int:
    """How many of the Case's Recordings the Person a suggested name matches
    speaks in (v1.114.0, the name's card: "In this case already, in 2
    recordings"); 0 outside a Case, and for a name the Case has not met."""
    if not _in_a_case(recording) or not name:
        return 0
    person = find(recording.case, name)
    if person is None:
        return 0
    return person.segments().values("transcript__recording_id").distinct().count()
