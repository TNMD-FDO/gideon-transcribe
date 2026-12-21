"""The Cases page, one Case's page, and the ways in and out of a Case.

Every page here answers "not found" while Folder management is off, so that
turning the setting off makes the app look like Phase 1 again rather than
leaving a link that half works. Nothing is deleted by that: the rows and the
files stay, and turning it back on brings the pages back over them.
"""

from __future__ import annotations

import io
import zipfile

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import (
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseForbidden,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import (
    assignments,
    audit,
    case_bar,
    case_search,
    cases,
    clips_tab,
    compilations,
    dashboard,
    documents,
    engine,
    exports,
    home,
    live,
    multiviews,
    notes,
    pages,
    preservation,
    retention,
    settings_store,
    sharing,
    sitting,
    summaries_tonight,
    translation,
    uploads,
    usage,
    vision,
    vocabulary,
)
from core.cases import Case
from core.jobs import JobState, Segment
from core.recordings import Recording


def _on_or_404() -> None:
    if not cases.folder_management_on():
        raise Http404("Folder management is off")


def _their_case(request, case_id) -> Case:
    """The Case, if this person may open it, and the Admin access row if not theirs.

    The owner and a Collaborator open it as their own. An Admin who is
    neither opens it under the Admin access rule.
    """
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=True)
    role = case.role_of(request.user)
    if not role:
        raise Http404("not this person's case")
    if role == "admin":
        # ADR 0004: an Admin opening somebody else's work is recorded, and it
        # is not use, so the Retention clock does not move.
        audit.write(
            audit.Category.ADMIN,
            "admin access",
            actor=request.user,
            affected_user=case.owner,
            object_type="case",
            object_id=case.pk,
            object_label=case.name,
            request=request,
        )
    return case


def _case_they_run(request, case_id) -> Case:
    """The Case, if this person may rename, share, transfer, or delete it.

    The owner and Admins. A Collaborator is told it is not there, as they
    are told about anybody else's Case: the page never offers them the button.
    """
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=True)
    if not case.may_be_run_by(request.user):
        raise Http404("not this person's case")
    return case


@login_required
def cases_page(request: HttpRequest) -> HttpResponse:
    """Where a person lands when Cases are on: their own, and the ones shared with them.

    Admins see every Case, because they must be able to act on a leaver's.
    """
    _on_or_404()

    mine = cases.cases_for(request.user)
    others = Case.objects.none()
    if request.user.is_admin:
        others = Case.objects.filter(deleted_on__isnull=True).exclude(
            owner=request.user
        )

    filter_text = request.GET.get("name", "").strip()
    if filter_text:
        mine = mine.filter(name__icontains=filter_text)
        others = others.filter(name__icontains=filter_text)

    # The Admin's two filters from the panel chapter. "Owner deactivated" is a
    # database question; "Expiring" is a count of days with the Off spells
    # left out, so it is asked of each row after it is built.
    owner_deactivated = bool(request.GET.get("owner_deactivated"))
    expiring = bool(request.GET.get("expiring"))
    if owner_deactivated:
        others = others.filter(owner__deactivated_at__isnull=False)

    # Three views of one page: the person's own cases, everyone's (an Admin's
    # alone), and the Recycle bin, which is its own view. Everyone's is the
    # chapter's "every Case" for an Admin, shown apart from their own so a
    # leaver's case is found without wading through one's own.
    who = (
        "everyone"
        if request.GET.get("who") == "everyone" and request.user.is_admin
        else "mine"
    )
    shown = list((others if who == "everyone" else mine).select_related("owner"))
    # The rows' counts and the person's shares for every case at once
    # (v1.134.0), not a handful of queries per row.
    counts = dashboard.counts_for(shown, request.user)
    shares = shares_of(request.user, shown)
    rows = [
        _as_row(one, request.user, counts.get(one.pk), shares.get(one.pk))
        for one in shown
    ]
    if expiring:
        rows = [one for one in rows if one["warned"]]

    if request.user.is_admin:
        binned = Case.objects.filter(deleted_on__isnull=False).count()
    else:
        binned = cases.binned_for(request.user).count()

    return render(
        request,
        "cases.html",
        {
            "page": "cases",
            "cases": rows,
            "who": who,
            "name_filter": filter_text,
            "expiring": expiring,
            "owner_deactivated": owner_deactivated,
            "binned": binned,
            "archived_waiting": preservation.waiting_count(request.user),
        },
    )


def shares_of(viewer, cases) -> dict:
    """The viewer's Shares on these cases in one query, by case id (v1.134.0):
    what a row says about who shared it and whether it is New."""
    if viewer is None or not sharing.on():
        return {}
    ids = [one.pk for one in cases if one.owner_id != viewer.pk]
    if not ids:
        return {}
    return {
        one.case_id: one
        for one in sharing.Share.objects.filter(person=viewer, case_id__in=ids)
    }


def _as_row(case: Case, viewer=None, counts: dict | None = None, share=None) -> dict:
    """A case's row on Home and the Cases page. With `counts` (its row from
    dashboard.counts_for) and `share` (from shares_of) nothing is asked of
    the database; without them the row asks for itself (v1.134.0)."""
    left = retention.days_left(case)
    # A Case shared with the person carries its owner's name and is New until
    # they first open it; the Share remembers.
    if (
        share is None
        and counts is None
        and viewer is not None
        and case.owner_id != viewer.pk
        and sharing.on()
    ):
        share = case.shares.filter(person=viewer).first()
    if counts is None:
        counts = dashboard.counts_for([case], viewer)[case.pk]
    return {
        "case": case,
        "shared_by": case.owner.shown_name if share is not None else "",
        "is_new": share is not None and share.last_opened is None,
        "recordings": counts["recordings"],
        "size": uploads.as_size(counts["size_bytes"]),
        "opens_at": opens_at(case),
        # The Retention warning: the amber mark and its line, computed at
        # every page load so the Warning setting takes effect at once, and
        # matching what the digest will say.
        "days_left": left,
        "warned": retention.is_warned(left),
        "deletes_line": retention.deletes_line(left),
        "owner_deactivated": case.owner.deactivated_at is not None,
    }


def _bin_row(case: Case) -> dict:
    return {
        "case": case,
        "recordings": case.recordings.count(),
        "size": uploads.as_size(case.disk_bytes()),
        "days_left": max(0, retention.bin_days_left(case)),
        "owner_deactivated": case.owner.deactivated_at is not None,
        # The copy made when the clock binned it (Phase 14 chapter 2).
        "copy": preservation.ready(case),
    }


def _their_binned_case(request, case_id) -> Case:
    """A Case in the Recycle bin, if this person may act on it there.

    The owner and Admins. Collaborators see nothing of the bin. No Admin
    access row: nothing in a binned Case can be opened from here, only
    restored or wiped, and both write their own rows.
    """
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=False)
    if case.owner_id != request.user.pk and not request.user.is_admin:
        raise Http404("not this person's case")
    return case


def opens_at(case: Case) -> str:
    """Where clicking a Case takes somebody: its own page, always.

    It used to open the newest Recording in the viewer, with a rail of the
    Case beside it, and keep the Case page behind a quieter link; people
    landed in a player when they expected the case, and the page with the
    Case's recordings, search, clips, speakers, chat and sharing was one
    they might never find. One door: the page is the case, and a Recording
    opens from it.
    """
    return reverse("case", args=[case.pk])


@login_required
def case_page(request: HttpRequest, case_id) -> HttpResponse:
    """One Case: its Recordings, and one box that searches them.

    The chapter gives this page four tabs. Three of them are other chapters'
    (Speakers, Clips in cases, and Case Chat) and are not built, so this page
    shows the one tab that is.
    """
    _on_or_404()
    case = _their_case(request, case_id)
    cases.note_activity(case, by=request.user)
    role = case.role_of(request.user)
    if role == "collaborator":
        sharing.note_opened(case, request.user)

    asked = request.GET.get("q", "").strip()
    # The four tabs the chapter gives this page; Chat only while the Case
    # Chat exists.
    from core import camera_paths, case_chat, incidents

    chat_here = case_chat.available()
    # The Gideon tab went with Phase 8 chapter 1: the panel is Gideon's place.
    # Details (v1.165.0): the case's facts, actions, Team and Names and
    # places, which sat in a right column on every tab, as a tab of their own.
    # The order (Phase 10 chapter 4, v1.169.0): Recordings, Search, Proposed
    # events, Notes, Documents, Incidents, Clips, Speakers, Details.
    from core import incident_assistant, proposals

    # What the case holds (Phase 12 chapter 12, v1.214.0), read once: a
    # video lets the Documents and Incidents tabs show and offers Add path
    # files; a path file read unlocks the Map and the rest.
    held = cases.holds(case)
    has_video = held["has_video"]
    # Proposed events reads words, so a case of sound recordings has it too
    # (v1.259.0, the maintainer's word; until then it needed a video).
    proposed_on = proposals.tab_offered()
    # The Map tab (Phase 12 chapter 1): the setting read once for the page.
    maps_on = camera_paths.on() and held["has_path"]
    tabs = (
        ("search",)
        + (("proposed",) if proposed_on else ())
        + ("notes",)
        + (("documents",) if documents.on() and has_video else ())
        + (("incidents",) if incidents.on() and has_video else ())
        + (("map",) if maps_on else ())
        + ("clips", "speakers", "details")
    )
    tab = request.GET.get("tab") if request.GET.get("tab") in tabs else "recordings"
    # A hidden tab asked for by address (an old link, a pill): the
    # Recordings tab with one notice, never a dead page.
    asked_tab = request.GET.get("tab", "")
    if asked_tab and asked_tab not in tabs and asked_tab != "recordings":
        if asked_tab == "map" and camera_paths.on():
            messages.info(
                request,
                "No camera in this case has a path file yet, so there is no map "
                "to show.",
            )
        elif asked_tab in ("documents", "incidents") and not has_video:
            messages.info(
                request,
                "This case holds sound recordings only, so it has no "
                + {"documents": "Documents", "incidents": "Incidents"}[asked_tab]
                + " tab; it appears once a video is in the case.",
            )
    # The Map is a page of its own (chapter 6.10, v1.210.0): the tab's
    # address goes there with its query, so On the map from a note, a hit
    # or an incident keeps landing at its moment.
    if tab == "map":
        query = request.GET.urlencode()
        return redirect(
            reverse("case-map-page", args=[case.pk]) + (f"?{query}" if query else "")
        )
    # The comparison against the case (v1.170.0) opened as a layer from
    # ?compare=<document>; since v1.213.0 it is the Comparison page.
    if tab == "documents" and request.GET.get("compare"):
        return redirect(
            reverse(
                "document-comparison-page",
                args=[case.pk, request.GET.get("compare")],
            )
            + "?against=case"
        )
    # Phase 2's ?q= on the case URL opens the Search tab (Phase 7 chapter 3).
    if asked and not request.GET.get("tab"):
        tab = "search"
    if asked and tab == "search":
        usage.seen(request.user, usage.SEARCH)

    # The pane about the case says where its clock stands, as its row on the
    # Cases page does.
    left = retention.days_left(case)
    # The rows once, from a handful of queries (Phase 9 chapter 1).
    names = assignments.names_for(case)
    rows = _rows_for(case, names)
    # Whether this person may remove each row (v1.181.0): the refused
    # upload's Remove on its row shows only to them.
    for one in rows:
        one.may_throw_away = cases.may_throw_away(one, request.user)
    # The pills over the Recordings tab (Phase 9 chapter 3): All, Mine,
    # Mine not reviewed, Reviewed, Unassigned, and one person by username.
    may_direct = case.may_direct(request.user)
    who = request.GET.get("who", "")
    state = request.GET.get("state", "")
    shown_rows = assignments.filtered(rows, who, state, request.user)
    assignment_pills = _assignment_pills(case, rows, who, state, request.user)
    # The tools fold away until the case uses assignment (v1.121.2): an
    # incident reviewed by one person never sees ticks, a bar and five pills.
    tools_open = any(one.assigned_to_id for one in rows) or bool(who or state)
    # The dashboard line's counts once (v1.134.0): the pills and the size
    # read the same figures.
    counts = dashboard.counts_for([case], request.user)[case.pk]
    # The videos not yet enriched, read once for the line and the offer.
    unenriched = vision.unenriched(case)
    # The Page shape's desk (v1.172.0): a lazy import, since notes_page
    # reads this module.
    from core import notes_page

    # The counts the tabs show, gathered once (v1.171.0): the bar's helper
    # takes them so the page asks nothing twice.
    speakers_tab = (
        _speakers_tab(case, request.user)
        if tab == "speakers"
        else {"people_count": case.people.count()}
    )
    clips_count = _clips_count(case)
    clips_here = _clips_in(case, request.user) if tab == "clips" else []
    # The Clips tab is three pages (Phase 13 chapter 14): its Clips, its
    # Compilations and its Multiviews, each at an address of its own.
    clips_page = request.GET.get("page", "")
    if clips_page not in ("compilations", "multiviews"):
        clips_page = "clips"
    notes_count = notes.count(case)
    proposed_count = (
        proposals.Proposal.objects.filter(case=case, state=proposals.WAITING).count()
        if proposed_on
        else 0
    )
    documents_count = documents.count(case) if documents.on() else 0
    # The Map tab (Phase 12 chapter 1): the cameras with a path file.
    # The count comes with the dashboard's grouped query, no query of its own.
    map_count = counts["paths"] if maps_on else 0
    incidents_context = _incidents_context(
        case, strip=tab == "incidents", on_map=maps_on and tab == "incidents"
    )
    case_tabs = case_bar.bar(
        case,
        on=tab,
        holds=held,
        counts={
            "recordings": len(rows),
            "proposed": proposed_count,
            "notes": notes_count,
            "documents": documents_count,
            "incidents": len(incidents_context.get("incident_rows", [])),
            "map": map_count,
            "clips": clips_count,
            "speakers": speakers_tab["people_count"],
        },
    )

    return render(
        request,
        "case.html",
        {
            "page": "cases",
            "case": case,
            "here_case": home.here_case_for(request.user, case),
            "tab": tab,
            # The Preservation copy's part of the Details tab (Phase 14 chapter 1).
            "preservation": (preservation.for_page(case) if tab == "details" else None),
            # The tabs from the one helper (v1.171.0, the case bar).
            "case_tabs": case_tabs,
            "warned": retention.is_warned(left),
            "deletes_line": retention.deletes_line(left),
            # The Speakers tab: the Case's People and the Recordings still unnamed.
            **speakers_tab,
            "people_said": request.session.pop("people_said", ""),
            "case_chat_available": chat_here,
            # Ask Gideon (Phase 7 chapter 5): on while the case chat is and the
            # engine answers; greyed with the reason otherwise.
            "gideon_on": bool(chat_here and engine.is_reachable()),
            "gideon_why": ""
            if engine.is_reachable()
            else engine.WHAT_TO_SAY[engine.UNREACHABLE],
            "add_recordings_url": reverse("add-recordings", args=[case.pk]),
            "clips_here": clips_here,
            "clips_counts": clips_tab.counts(clips_here),
            # The Case's Sets (Phase 13 chapter 13): the row above the find
            # box and the page's own copy of which Clip is in which.
            "clip_sets": (
                clips_tab.sets_data(case, request.user, clips_here)
                if tab == "clips"
                else None
            ),
            # The Compilations above the Clips, and whether this person may
            # make one (Phase 13 chapter 11): a member, with Clips on.
            "compilations_here": (
                compilations.rows(case, request.user) if tab == "clips" else []
            ),
            "clips_page": clips_page,
            "multiviews_here": (
                multiviews.rows(case, request.user)
                if tab == "clips" and multiviews.on()
                else []
            ),
            "multiviews_on": multiviews.on(),
            "may_multiview": (
                tab == "clips"
                and multiviews.on()
                and multiviews.may_change(case, request.user)
            ),
            "may_compile": (
                tab == "clips"
                and bool(settings_store.get("clips_available"))
                and compilations.may_change(case, request.user)
            ),
            # The tab says how many on every tab, as Recordings and Speakers do
            # (v1.63.2); the rows themselves are built only on the Clips tab.
            "clips_count": clips_count,
            # The Notes tab (Phase 8 chapter 2): every note in the case.
            "notes_count": notes_count,
            "proposed_on": proposed_on,
            "proposed_count": proposed_count,
            "notes": (
                notes.of_case(case, request.GET.get("kind", ""))
                if tab == "notes"
                else None
            ),
            # The Page shape's desk (v1.172.0), drawn by notes-page.js.
            **(notes_page.desk_context(request, case) if tab == "notes" else {}),
            # The Documents tab as the shelf (Phase 12 chapter 11, v1.213.0):
            # the reports with their comparisons, the pictures, the chips.
            "documents_on": documents.on(),
            "documents_count": documents_count,
            "shelf": documents.shelf(case) if tab == "documents" else None,
            "document_abouts": documents.abouts_of(case) if tab == "documents" else [],
            "add_document_url": documents.add_url(case),
            "documents_most_pages": documents.most_pages() if tab == "documents" else 0,
            "compare_on": _compare_on() if tab == "documents" else False,
            # Compare a report with this incident (from an incident's or a
            # recording's Details): the record the shelf opens its menu on.
            "shelf_against": request.GET.get("against", "")
            if tab == "documents"
            else "",
            "is_owner": role == "owner",
            "role": role,
            # The Case vocabulary block (Phase 9 chapter 2).
            "vocabulary": vocabulary.entries(case),
            # Names and places (v1.156.0): the people read-only, the terms,
            # the unit's kept voices told to recognition.
            "names_block": vocabulary.block_context(case),
            "may_remove_terms": role != "collaborator",
            **_sharing_context(case, role, request.user, names),
            "recordings": shown_rows,
            # The Type column only when a row has a type (v1.75.1).
            "any_type": any(getattr(one, "recording_type", "") for one in rows),
            "list_url": reverse("case-list", args=[case.pk]),
            # Assigned to and Reviewed (Phase 9 chapter 3): the pills over
            # the table, the tick column for those who may assign, the team
            # for the Assign to prompt and the fold's select.
            "may_direct": may_direct,
            # Refused uploads still listed (v1.181.0).
            "refused": sum(1 for one in rows if one.media_state == "rejected"),
            "tools_open": tools_open,
            "who": who,
            "state": state,
            "assignment_pills": assignment_pills,
            "team_members": (
                [
                    {"username": one.username, "name": names[one.pk]}
                    for one in assignments.team_members(case)
                ]
                if may_direct
                else []
            ),
            "vision_line": vision.line(case, unenriched),
            "vision_pending": bool(unenriched),
            "vision_offers": vision.offers(case, user=request.user),
            # Summaries tonight (Phase 9 chapter 5): the line and the offer.
            "summaries_line": summaries_tonight.line(case),
            "summaries_missing": (
                len(summaries_tonight.missing_in(case)) if summaries_tonight.on() else 0
            ),
            "asked": asked,
            "search": (
                case_search.search(case, asked, request.GET.get("kind", ""))
                if tab == "search" and asked
                else None
            ),
            # The dashboard line (Phase 7 chapter 3), and One reading (Phase 9
            # chapter 6, v1.163.0): the strip and the pill over the ceiling.
            **_pills_and_reading(case, role, request.user, counts),
            "types": cases.recording_types(),
            "size": uploads.as_size(counts["size_bytes"]),
            # Incidents (Phase 6 chapter 1): the strip under the case name,
            # the offers, and the videos New incident lists.
            **incidents_context,
            # The Map tab (Phase 12 chapter 1): drawn by map.js from map.json.
            "map_count": map_count,
            # Add path files in the head (chapter 6, third release), on every
            # tab, once a video is in the case (chapter 12).
            "paths_door": bool(camera_paths.on() and role and has_video),
            # What the case holds, for the Details tab's words.
            "holds": held,
            # Whether the assistant proposes, or the watch phrases alone: the
            # Proposed events tab's box says what the tab does (v1.259.0).
            # Asked on that tab alone, so no other tab pays for the settings.
            "proposals_by_assistant": (
                tab == "proposed" and incident_assistant.proposals_on()
            ),
            "maps_setting_on": camera_paths.on(),
            **(
                _map_context(case, request.user)
                if tab == "map" or (tab in ("details", "incidents") and maps_on)
                else {}
            ),
        },
    )


@login_required
def map_page(request: HttpRequest, case_id) -> HttpResponse:
    """The Map as a page of its own (Phase 12 chapter 6.10, v1.210.0): the
    case bar, a slim row, and the frame map.js draws from map.json; the
    map keeps the window's room and the lanes band sits under it."""
    from core import camera_paths, case_bar

    _on_or_404()
    if not camera_paths.on():
        raise Http404
    case = _their_case(request, case_id)
    # Only once the case holds a path file (chapter 12): until then the
    # Recordings tab, with one notice, so an old On the map link never dies.
    held = cases.holds(case)
    if not held["has_path"]:
        messages.info(
            request,
            "No camera in this case has a path file yet, so there is no map to show.",
        )
        return redirect(reverse("case", args=[case.pk]))
    cases.note_activity(case, by=request.user)
    usage.seen(request.user, usage.MAP)
    role = case.role_of(request.user)
    if role == "collaborator":
        sharing.note_opened(case, request.user)
    map_count = camera_paths.count(case)
    return render(
        request,
        "case-map.html",
        {
            "case": case,
            "role": role,
            "case_bar": case_bar.bar(case, on="map", holds=held),
            "map_count": map_count,
            "paths_door": bool(role),
            **_map_context(case, request.user),
        },
    )


def _map_context(case: Case, user) -> dict:
    """What the Map tab's template needs before the script reads map.json:
    the street map's state and the counts for the lead."""
    from core import camera_paths, incidents, maps

    videos = sum(
        1
        for one in incidents.videos_of(case.recordings.all())
        if incidents.is_video(one)
    )
    return {
        "map_json_url": reverse("case-map", args=[case.pk]),
        "map_videos": videos,
        "map_basemap": maps.basemap_json(),
        "map_may_add": bool(case.role_of(user)),
        "map_add_url": reverse("case-paths-add", args=[case.pk]),
        "map_time_zone": settings.TIME_ZONE,
        "map_videos_without": max(0, videos - camera_paths.count(case)),
        "map_waiting": camera_paths.waiting_count(case),
        # The glyph and sprite folders by their plain names: the map library
        # builds "{fontstack}/{range}.pbf" itself, which no manifest hash
        # can name, and the static server serves the plain names beside the
        # hashed ones.
        "map_static": settings.STATIC_URL,
    }


@login_required
def notes_export(request: HttpRequest, case_id) -> HttpResponse:
    """Download notes (Phase 8 chapter 2): every note in the case as a Word
    document, for the office's own reading. One audit row, never a word."""
    from core import audit, exports

    _on_or_404()
    case = _their_case(request, case_id)
    cases.note_activity(case, by=request.user)
    body = notes.word(case, request.user.shown_name)
    audit.write(
        audit.Category.EXPORTS,
        "notes exported",
        actor=request.user,
        request=request,
        affected_user=case.owner if case.owner_id != request.user.pk else None,
        object_type="case",
        object_id=case.pk,
        object_label=case.name,
        kind="notes",
    )
    return exports.hand_over(body, notes.export_name(case), exports.WORD_TYPE)


def _incidents_context(
    case: Case, *, strip: bool = False, on_map: bool = False
) -> dict:
    """The Incidents tab's rows and offers; the strip's forming count only
    when the tab in hand is Incidents, since the context is built for every
    tab and the count reads the case's notes; the rows' On the map links
    (Phase 12) only then too, and only while Maps is on."""
    from core import incidents

    if not incidents.on():
        return {"incidents_on": False}
    # The New incident dialog's rows (one per video with its stamp's words)
    # left with the dialog in v1.201.0: the strip is New incident.
    from core import camera_paths, clock_match, incident_strip

    # On the map (Phase 12 chapter 1) on the rows whose cameras have a path.
    rows = incidents.strip_rows(case)
    # The lead's counts (Phase 12 chapter 7): incidents, suggested, in none,
    # not on the clock.
    counts = None
    if strip:
        counts = incident_strip.counts(
            case, incident_strip.days(case), clock_match.rows_of(case)
        )
    for row in rows:
        # strip_rows read whether a camera has a path with its own query.
        row["map_url"] = camera_paths.incident_map_url(
            row["incident"], {row["incident"].pk} if on_map and row["on_map"] else set()
        )

    return {
        "incidents_on": True,
        "incident_rows": rows,
        "incident_offers": incidents.offers(case),
        "incident_counts": counts,
        # The strip (Phase 10 chapter 5, v1.180.0): the lead's forming count.
        "incident_forming": (
            incident_strip.forming_count(case)
            if strip and incidents.proposed_on()
            else 0
        ),
        # Days with a same-day suggestion standing (v1.184.0).
        "incident_sameday": (
            incident_strip.same_day_count(case)
            if strip and incidents.proposed_on()
            else 0
        ),
        # The sitting's column and the offer's bar (Phase 8 chapter 10).
        "sitting_on": sitting.available(),
    }


def _sharing_context(
    case: Case, role: str, viewer=None, names: dict | None = None
) -> dict:
    """What the Case page says about its Team (Phase 9 chapter 3), by who is
    looking: everyone with the case sees the list; the owner, an Admin and an
    also-owner may add people; the owner and an Admin may mark an also-owner.
    Nothing while Sharing is off: the Shares are kept and not shown."""
    if not sharing.on():
        return {"sharing_on": False, "team": []}
    may_direct = viewer is not None and case.may_direct(viewer)
    return {
        "sharing_on": True,
        "may_share": may_direct,
        "may_mark_owner": role in ("owner", "admin"),
        "may_transfer": role == "owner",
        "team": assignments.team(case, viewer, names),
        "share_words": sharing.WORDS,
        "transfer_words": sharing.TRANSFER_WORDS,
    }


def _clips_count(case: Case) -> int:
    from core.clips import Clip

    if not settings_store.get("clips_available"):
        return 0
    return Clip.objects.filter(recording__case=case).count()


def _clips_in(case: Case, asker) -> list:
    """Every Clip of every Recording in the Case, in the order things
    happened where the Recordings' clocks say so (v1.305.0; oldest Recording
    first until then).

    Colleagues' Clips included: this is the Case's list. My clips in the
    navigation lists the person's own, under the Case's name, and links here.
    """
    return clips_tab.rows(case, asker)


def _speakers_tab(case: Case, user=None) -> dict:
    from core import people_pages

    shown = people_pages.tab_context(case, user)
    shown["people_count"] = len(shown["people"])
    # A voice named across the case (Phase 9 chapter 2).
    shown["side_rule"] = vocabulary.side_rule(case)
    # The two counts in one query (v1.134.0). The calls the rule cannot
    # reach: a single track with both voices in it has no Sides, and which
    # voice is which is not fixed by position.
    calls = case.recordings.aggregate(
        two=Count("id", filter=Q(is_two_channel_call=True)),
        single=Count(
            "id",
            filter=Q(is_two_channel_call=False, recording_type__iexact="Jail call"),
        ),
    )
    shown["two_channel_count"] = calls["two"]
    shown["single_channel_calls"] = calls["single"]
    # The recordings with unnamed speakers, the longest talkers first, each
    # with its minutes of talk (v1.89.0, from the walk): a person naming
    # twelve cameras starts where the naming pays most.
    from django.db.models import F, Sum

    # The talk per recording in one query (v1.134.0), not every line of each.
    talk = {
        row["transcript__recording_id"]: float(row["seconds"] or 0.0)
        for row in Segment.objects.filter(
            transcript__recording_id__in=[one.pk for one, _ in shown["unnamed"]]
        )
        .values("transcript__recording_id")
        .order_by()
        .annotate(seconds=Sum(F("end") - F("start")))
    }
    ordered = [
        (recording, count, int(round(talk.get(recording.pk, 0.0) / 60)))
        for recording, count in shown["unnamed"]
    ]
    ordered.sort(key=lambda one: (-one[2], -one[1]))
    shown["unnamed"] = ordered
    # The needs strip (v1.151.0) reads the minutes and the first recording
    # from the ordered list.
    shown["needs"]["unnamed_minutes"] = sum(one[2] for one in ordered)
    shown["needs"]["first_unnamed"] = ordered[0][0] if ordered else None
    # Recordings to name (v1.257.0): a row each, with who is named so far.
    shown["to_name"] = [
        {
            "recording": recording,
            "left": count,
            "minutes": minutes,
            "named": shown["named_on"].get(recording.pk, []),
        }
        for recording, count, minutes in ordered
    ]
    nobody = sum(1 for one in shown["to_name"] if not one["named"])
    shown["to_name_counts"] = {
        "all": len(ordered),
        "none": nobody,
        "some": len(ordered) - nobody,
    }
    return shown


def _pills_and_reading(case, role, user, counts) -> dict:
    """The dashboard line's pills, and the One reading strip's figures when
    the Case Chat is on (Phase 9 chapter 6, v1.163.0); over the ceiling the
    line gains a pill that opens the strip."""
    from core import one_reading

    pills = dashboard.pills(case, role, user, counts)
    reading = one_reading.json_for(case)
    pill = one_reading.head_pill(reading)
    if pill is not None:
        pills.append(pill)
    return {"pills": pills, "one_reading": reading}


def _assignment_pills(case, rows, who, state, viewer) -> list[dict]:
    """The filter pills and their counts, shown once the case has a single
    assignment or the person may make one."""
    if not rows:
        return []
    any_assigned = any(one.assigned_to_id for one in rows)
    if not any_assigned and not case.may_direct(viewer):
        return []
    here = reverse("case", args=[case.pk])
    mine = [one for one in rows if one.assigned_to_id == viewer.pk]
    mine_left = len([one for one in mine if one.reviewed_on is None])
    reviewed = len([one for one in rows if one.reviewed_on is not None])
    nobody = len([one for one in rows if one.assigned_to_id is None])
    pills = [
        {"words": f"All {len(rows)}", "href": here, "on": not who and not state},
        {
            "words": f"Mine {len(mine)}",
            "href": f"{here}?who=me",
            "on": who == "me" and not state,
        },
        {
            "words": f"Mine, not reviewed {mine_left}",
            "href": f"{here}?who=me&state=unreviewed",
            "on": who == "me" and state == "unreviewed",
        },
        {
            "words": f"Reviewed {reviewed}",
            "href": f"{here}?state=reviewed",
            "on": state == "reviewed" and not who,
        },
        {
            "words": f"Unassigned {nobody}",
            "href": f"{here}?who=nobody",
            "on": who == "nobody",
        },
    ]
    if who and who not in ("me", "nobody"):
        theirs = [
            one
            for one in rows
            if one.assigned_to_id is not None and one.assigned_to.username == who
        ]
        name = theirs[0].assigned_to.shown_name if theirs else who
        pills.append(
            {
                "words": f"{name} {len(theirs)}",
                "href": f"{here}?who={who}",
                "on": not state,
            }
        )
        pills.append(
            {
                "words": (
                    f"{name}, not reviewed "
                    f"{len([one for one in theirs if one.reviewed_on is None])}"
                ),
                "href": f"{here}?who={who}&state=unreviewed",
                "on": state == "unreviewed",
            }
        )
    return pills


def _rows_for(case: Case, names: dict | None = None) -> list:
    """Each Recording with the words its row shows about its Speakers, its
    state and its notes.

    A handful of queries for the whole case, not a few per row (Phase 9
    chapter 1, for a case of 800 calls): the recordings with their transcript
    and uploader, the newest job each, the speakers, the cameras, the notes
    and the clip counts, each in one query and joined here.
    """
    from collections import defaultdict

    from core import assistant, incidents
    from core.clips import Clip
    from core.jobs import Job

    # The settings once, not once per row: each read is a query.
    incidents_on = incidents.on()
    vision_on = assistant.record_on()
    recordings = list(
        case.recordings.select_related(
            "transcript", "user", "assigned_to", "reviewed_by"
        ).order_by("-created")
    )
    ids = [one.pk for one in recordings]
    newest: dict = {}
    for job in (
        Job.objects.filter(recording_id__in=ids)
        .select_related("batch")
        .order_by("recording_id", "-created")
    ):
        newest.setdefault(job.recording_id, job)
    labels = defaultdict(set)
    for recording_id, speaker in (
        Segment.objects.filter(transcript__recording_id__in=ids)
        .exclude(speaker="")
        .values_list("transcript__recording_id", "speaker")
        .distinct()
    ):
        labels[recording_id].add(speaker)
    cameras: dict = {}
    if incidents_on:
        for camera in incidents.IncidentCamera.objects.filter(
            recording_id__in=ids
        ).select_related("incident"):
            cameras.setdefault(camera.recording_id, camera)
    note_counts = notes.counts_in(case)
    # The team's names once per page (v1.121.4): the view hands them in.
    if names is None:
        names = assignments.names_for(case)
    # Summaries waiting for tonight (Phase 9 chapter 5), one query.
    tonight = {
        one.recording_id: one
        for one in summaries_tonight.waiting().filter(recording_id__in=ids)
    }
    clip_counts = dict(
        Clip.objects.filter(recording_id__in=ids)
        .values_list("recording_id")
        .annotate(n=Count("id"))
        .values_list("recording_id", "n")
    )
    # The case's open and declined vision requests once (v1.134.0), not two
    # questions per video.
    requests = vision.requests_of(case) if vision_on else None

    rows = []
    for one in recordings:
        job = newest.get(one.pk)
        one.being_replaced = bool(
            job is not None and job.is_live and job.batch.is_reprocessing
        ) or pages.audio_being_made_again(one)
        one.in_the_queue = bool(job is not None and job.is_live)
        # A hand-over held, and a Job that failed (v1.163.2): the same flags
        # the other pages' rows carry, so the row says Waiting or Failed
        # here too and offers Retry.
        one.job_waiting = (
            job.failure_class if one.in_the_queue and job.held_since is not None else ""
        )
        one.job_failed = bool(job is not None and job.state == JobState.FAILED)
        # A Live recording on its way says where it stands, in words.
        one.queue_line = (
            live.line_for(one)["says"]
            if one.is_live and not hasattr(one, "transcript")
            else ""
        )
        one.speakers_in_words = _speakers_in_words(labels.get(one.pk, set()))
        one.notes_words = notes.count_words(note_counts.get(one.pk))
        one.clips_count = clip_counts.get(one.pk, 0)
        # Assigned to and Reviewed (Phase 9 chapter 3), in words.
        one.assigned_words = (
            names.get(one.assigned_to_id, one.assigned_to.shown_name)
            if one.assigned_to_id
            else ""
        )
        one.reviewed_words = (
            f"Reviewed {timezone.localtime(one.reviewed_on):%d %b}"
            if one.reviewed_on
            else ""
        )
        one.length = exports.clock(one.duration_seconds or 0)
        one.state_word, one.state_tone = pages.state_words(one)
        one.refused_goes = pages.refused_goes(one)
        one.summary_tonight_word = summaries_tonight.words(tonight.get(one.pk))
        # The Vision column (Phase 4 chapter 5), for a video.
        transcript = getattr(one, "transcript", None)
        if transcript is not None:
            # The transcript came with the recording; spare its way back.
            transcript.recording = one
        # The English on its way (Phase 1 chapter 7, v1.256.0): the bar and
        # the count beside the pill, for a row whose word is the English's.
        one.english = (
            translation.progress(transcript)
            if transcript is not None
            and one.state_tone == "warn"
            and one.state_word.startswith("English")
            else {}
        )
        # Whether it has a picture, from the probe (v1.134.0), not the disk.
        is_eligible = bool(
            vision_on and transcript is not None and incidents.is_video(one)
        )
        one.prepare_word, one.prepare_tone = vision.words(
            transcript, is_eligible, requests
        )
        one.vision_state = getattr(transcript, "prepare_state", "")
        one.vision_offered = is_eligible
        # The Clock in the picture and Incident columns (Phase 6 chapter 1).
        one.is_video_for_incidents = incidents_on and incidents.is_video(one)
        camera = cameras.get(one.pk)
        one.incident_name = camera.incident.name if camera else ""
        one.incident_url = camera.incident.url() if camera else ""
        # What the filter box matches (Phase 9 chapter 1): the title, the type
        # and who added it.
        one.filter_words = " ".join(
            part
            for part in (one.title, one.recording_type, one.user.shown_name)
            if part
        ).lower()
        rows.append(one)
    return rows


@login_required
def english_state(request: HttpRequest, case_id) -> JsonResponse:
    """What the Recordings tab asks for every few seconds while a row's
    English is being written (Phase 1 chapter 7, v1.256.0): the Recordings
    with a Translation queued or working, each with its words, its
    percentage and its count of lines. The page is what opens the Case (and
    writes the Admin access row when it is not the Admin's own); this only
    reads counts for somebody already on it, so it writes no row."""
    _on_or_404()
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=True)
    if not case.role_of(request.user):
        raise Http404("not this person's case")
    return JsonResponse(translation.case_state(case))


@login_required
def recordings_csv(request: HttpRequest, case_id) -> HttpResponse:
    """Download the list (Phase 9 chapter 1): the case's recordings as a CSV
    for the office's own spreadsheet, oldest added first, UTF-8 with a byte
    order mark so a desktop spreadsheet keeps the accents. One audit row with
    the count, never a title."""
    from django.utils import timezone

    from core import chronology

    _on_or_404()
    case = _their_case(request, case_id)
    rows = list(reversed(_rows_for(case)))
    holder = io.StringIO()
    writer = chronology.Rows(holder)
    writer.writerow(
        [
            "Title",
            "Type",
            "Added on",
            "Added by",
            "Length",
            "State",
            "Speakers",
            "Notes",
            "Note writers",
            "Assigned to",
            "Reviewed by",
            "Reviewed on",
            "Description",
        ]
    )
    counts = notes.counts_in(case)
    for one in rows:
        found = counts.get(one.pk) or {"count": 0, "writers": []}
        writer.writerow(
            [
                one.title,
                one.recording_type,
                f"{timezone.localtime(one.created):%Y-%m-%d %H:%M}",
                one.user.shown_name,
                one.length if one.duration_seconds else "",
                one.state_word,
                one.speakers_in_words,
                found["count"],
                ", ".join(found["writers"]),
                one.assigned_to.shown_name if one.assigned_to_id else "",
                one.reviewed_by.shown_name if one.reviewed_by_id else "",
                f"{timezone.localtime(one.reviewed_on):%Y-%m-%d}"
                if one.reviewed_on
                else "",
                one.description,
            ]
        )
    audit.write(
        audit.Category.EXPORTS,
        "case list downloaded",
        actor=request.user,
        request=request,
        object_type="case",
        object_id=case.pk,
        object_label=case.name,
        count=len(rows),
    )
    cases.note_activity(case, by=request.user)
    return exports.hand_over(
        holder.getvalue().encode("utf-8-sig"),
        f"{case.name} recordings {timezone.localtime():%Y-%m-%d %H%M}.csv",
        "text/csv; charset=utf-8",
    )


@login_required
@require_POST
def vision_case(request: HttpRequest, case_id) -> HttpResponse:
    """Enrich tonight (anyone with the case), Ask for it now (a request an
    Admin decides), or Enrich now (an Admin's): for the case's videos, or
    for one recording named in the form (Phase 4 chapter 5)."""
    _on_or_404()
    case = _their_case(request, case_id)
    cases.note_activity(case, by=request.user)
    action = request.POST.get("action", "")
    recording = None
    if request.POST.get("recording"):
        recording = case.recordings.filter(pk=request.POST["recording"]).first()
        if recording is None:
            raise Http404("no such recording in this case")
    offers = vision.offers(case, user=request.user)
    if action == "tonight" and offers["tonight"]:
        vision.enrich_tonight(case, by=request.user, recording=recording)
    elif action == "ask" and offers["ask"]:
        vision.ask(
            case, by=request.user, recording=recording, why=request.POST.get("why", "")
        )
    elif action == "now" and offers["now"]:
        vision.enrich_now(case, by=request.user, recording=recording)
    else:
        return HttpResponseForbidden("not offered")
    return redirect(reverse("case", args=[case.pk]))


@login_required
@require_POST
def summaries_tonight_case(request: HttpRequest, case_id) -> HttpResponse:
    """Write the missing summaries tonight (Phase 9 chapter 5): anyone with
    the case marks every recording without a summary of its transcript."""
    _on_or_404()
    case = _their_case(request, case_id)
    if not summaries_tonight.on():
        return HttpResponseForbidden("not offered")
    cases.note_activity(case, by=request.user)
    summaries_tonight.schedule_missing(case, by=request.user, request=request)
    return redirect(reverse("case", args=[case.pk]))


def _speakers_in_words(labels: set) -> str:
    """Reads "2 named, 1 unnamed" from a transcript's speaker labels, and says
    nothing at all when there are none."""
    if not labels:
        return ""
    # The app's own labels are Speaker 1 and Side 1 Speaker 1; the rest are names.
    from core.assistant import _is_a_label

    named = {one for one in labels if not _is_a_label(one)}
    unnamed = len(labels) - len(named)
    parts = []
    if named:
        parts.append(f"{len(named)} named")
    if unnamed:
        parts.append(f"{unnamed} unnamed")
    return ", ".join(parts)


# Making, renaming, and deleting -----------------------------------------------


@login_required
@require_POST
def new_case(request: HttpRequest) -> JsonResponse:
    _on_or_404()
    name = request.POST.get("name", "").strip()
    if not name:
        return JsonResponse({"ok": False, "why": "A case needs a name."}, status=400)

    warn = cases.name_already_used(request.user, name)
    case = cases.create(request.user, name, request=request)
    return JsonResponse(
        {
            "ok": True,
            "id": str(case.pk),
            "name": case.name,
            "where": f"/case/{case.pk}",
            # A warning, never a refusal: two cases may carry the same name.
            "warning": (
                f'You already have a case called "{case.name}".' if warn else ""
            ),
        }
    )


@login_required
@require_POST
def rename_case(request: HttpRequest, case_id) -> JsonResponse:
    _on_or_404()
    case = _case_they_run(request, case_id)
    name = request.POST.get("name", "").strip()
    if not name:
        return JsonResponse({"ok": False, "why": "A case needs a name."}, status=400)

    warn = cases.name_already_used(request.user, name, besides=case)
    cases.rename(case, name, actor=request.user, request=request)
    return JsonResponse(
        {
            "ok": True,
            "name": case.name,
            "warning": (
                f'You already have a case called "{case.name}".' if warn else ""
            ),
        }
    )


@login_required
@require_POST
def delete_case(request: HttpRequest, case_id) -> JsonResponse:
    """Final. There is no recycle bin for a person's own delete.

    The Case's Preservation copy is kept in Archived first (Phase 14 chapter
    2). When the Case has one that is not behind, the Case goes now; when it
    has not, the copy is made in the background and the Case goes when it is
    ready, and the answer says so. `without_copy` is the person's second
    word, after a copy that could not be made.
    """
    _on_or_404()
    case = _case_they_run(request, case_id)
    without = request.POST.get("without_copy") == "1"
    keeps = preservation.at_deletion_on() and not without
    if keeps and preservation.usable(case) is None:
        preservation.start(case, request.user, request, then_delete=True)
        return JsonResponse({"ok": True, "making": True})
    name = case.name
    recordings, gigabytes = cases.delete(
        case, actor=request.user, request=request, keep_copy=not without
    )
    return JsonResponse(
        {
            "ok": True,
            "recordings": recordings,
            "gigabytes": gigabytes,
            "where": "/cases",
            "name": name,
            # Said on the Cases page: where the copy is, and for how long.
            "kept_days": preservation.keep_days() if keeps else 0,
        }
    )


@login_required
def what_would_go(request: HttpRequest, case_id) -> JsonResponse:
    """The counts a Delete or Delete permanently confirmation names.

    For a live Case and for one in the Recycle bin alike, so both
    confirmations say what they are taking.
    """
    _on_or_404()
    if Case.objects.filter(pk=case_id, deleted_on__isnull=False).exists():
        case = _their_binned_case(request, case_id)
    else:
        case = _their_case(request, case_id)
    return JsonResponse(_counts_of(case))


def _counts_of(case: Case) -> dict:
    """What a Delete names: counts and the kept sizes (v1.134.0), never a
    question per recording."""
    from core.clips import Clip

    recordings = case.recordings.all()
    return {
        "name": case.name,
        "recordings": recordings.count(),
        "transcripts": recordings.filter(transcript__isnull=False).count(),
        "clips": Clip.objects.filter(recording__in=recordings).count(),
        "chats": case.chats.count(),
        "size": uploads.as_size(case.disk_bytes()),
    }


# The Retention policy: Keep, and the Recycle bin ---------------------------------


@login_required
@require_POST
def keep_case(request: HttpRequest, case_id) -> JsonResponse:
    """Keep: start the clock over without opening anything.

    Whoever sees the amber mark may press it, an Admin included; an Admin's
    Keep is audited with the owner as the affected user.
    """
    _on_or_404()
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=True)
    if not case.may_be_opened_by(request.user):
        raise Http404("not this person's case")
    cases.keep(case, actor=request.user, request=request)
    return JsonResponse({"ok": True, "days_left": retention.days_left(case)})


@login_required
def recycle_bin(request: HttpRequest) -> HttpResponse:
    """Where a Case the clock deleted waits, restorable, until it is wiped.

    The owner sees their own; an Admin sees everybody's, with an owner filter
    and the "Owner deactivated" mark. Hidden while Folder management is off,
    like every other Cases page.
    """
    _on_or_404()
    owner_filter = request.GET.get("owner", "").strip()
    if request.user.is_admin:
        binned = Case.objects.filter(deleted_on__isnull=False).select_related("owner")
        if owner_filter:
            binned = binned.filter(owner__username=owner_filter)
    else:
        binned = cases.binned_for(request.user).select_related("owner")

    rows = [_bin_row(one) for one in binned.order_by("deleted_on", "name")]
    return render(
        request,
        "recycle-bin.html",
        {
            "page": "cases",
            "rows": rows,
            "owner_filter": owner_filter,
            "owners": (
                sorted({one["case"].owner.username for one in rows})
                if request.user.is_admin and not owner_filter
                else []
            ),
            "bin_days": retention.recycle_bin_days(),
            # The strip above the page: the bin is the third view of Cases.
            "who": "bin",
            "binned": len(rows),
            "archived_waiting": preservation.waiting_count(request.user),
            "copies_kept": preservation.at_deletion_on(),
            "mine": sum(1 for one in rows if one["case"].owner_id == request.user.pk),
        },
    )


@login_required
@require_POST
def restore_case(request: HttpRequest, case_id) -> JsonResponse:
    _on_or_404()
    case = _their_binned_case(request, case_id)
    cases.restore(case, actor=request.user, request=request)
    return JsonResponse({"ok": True, "where": reverse("case", args=[case.pk])})


@login_required
@require_POST
def wipe_case(request: HttpRequest, case_id) -> JsonResponse:
    """Delete permanently: gone for good, files and rows."""
    _on_or_404()
    case = _their_binned_case(request, case_id)
    cause = (
        cases.WIPED_BY_OWNER
        if case.owner_id == request.user.pk
        else cases.WIPED_BY_ADMIN
    )
    count, gigabytes = cases.wipe(
        case, cause=cause, actor=request.user, request=request
    )
    return JsonResponse({"ok": True, "recordings": count, "gigabytes": gigabytes})


@login_required
def bin_what_would_go(request: HttpRequest) -> JsonResponse:
    """What Empty recycle bin would take: this person's own binned Cases."""
    _on_or_404()
    mine = list(cases.binned_for(request.user))
    return JsonResponse(
        {
            "cases": len(mine),
            "recordings": sum(one.recordings.count() for one in mine),
            "size": uploads.as_gb(sum(one.disk_bytes() for one in mine)),
        }
    )


@login_required
@require_POST
def empty_bin(request: HttpRequest) -> JsonResponse:
    """Empty recycle bin: every binned Case of this person's, wiped at once.

    A person's own, Admin or not: an Admin empties their own bin here and
    wipes somebody else's Cases one at a time, so nothing of a leaver's goes
    in one unconsidered click.
    """
    _on_or_404()
    gone = 0
    for case in list(cases.binned_for(request.user)):
        cases.wipe(
            case, cause=cases.WIPED_BY_OWNER, actor=request.user, request=request
        )
        gone += 1
    return JsonResponse({"ok": True, "cases": gone})


# Moving a Recording in --------------------------------------------------------


@login_required
def where_it_could_go(request: HttpRequest) -> JsonResponse:
    """The picker's list: the Cases this person may put a Recording into."""
    _on_or_404()
    return JsonResponse(
        {
            "cases": [
                {
                    "id": str(one.pk),
                    "name": one.name,
                    "shared_by": (
                        one.owner.shown_name if one.owner_id != request.user.pk else ""
                    ),
                }
                for one in cases.cases_for(request.user)
            ],
            "types": cases.recording_types(),
        }
    )


@login_required
@require_POST
def move_to_case(request: HttpRequest, recording_id) -> JsonResponse:
    """Move a Done Recording into a Case, or from one Case to another.

    Only a Done Recording is offered: a Queued, Running or Failed one is
    retried or deleted first, because a move renames the folder its Job is
    writing into.
    """
    _on_or_404()
    recording = get_object_or_404(Recording, pk=recording_id)

    if not cases.may_throw_away(recording, request.user):
        raise Http404("not this person's recording")

    if not hasattr(recording, "transcript"):
        return JsonResponse(
            {
                "ok": False,
                "why": (
                    "Only a recording with a transcript can be moved. Retry or "
                    "delete this one first."
                ),
            },
            status=400,
        )

    case = get_object_or_404(
        Case, pk=request.POST.get("case", ""), deleted_on__isnull=True
    )
    if not case.member(request.user) and not request.user.is_admin:
        raise Http404("not this person's case")

    if recording.case_id and recording.case_id != case.pk:
        # A clip cut from an incident stays with the incident's case
        # (Phase 7 chapter 1).
        from core.incident_clips import keeps_in_case

        held = keeps_in_case(recording)
        if held:
            return JsonResponse({"ok": False, "why": held}, status=400)

    was_in = recording.case_id
    cases.move_recording(
        recording,
        case,
        actor=request.user,
        description=request.POST.get("description", "").strip(),
        request=request,
    )
    if was_in and was_in != case.pk and recording.assigned_to_id:
        # The assignment was the old case's (Phase 9 chapter 3).
        assignments.unassign(recording, by=request.user, request=request, cause="moved")

    wanted_type = request.POST.get("recording_type", "").strip()
    if wanted_type:
        recording.recording_type = wanted_type[:60]
        recording.save(update_fields=["recording_type"])

    return JsonResponse({"ok": True, "case": case.name, "where": f"/case/{case.pk}"})


@login_required
@require_POST
def set_details(request: HttpRequest, recording_id) -> JsonResponse:
    """The Recording type and the Description, edited in the Details panel."""
    _on_or_404()
    recording = get_object_or_404(Recording, pk=recording_id)
    if recording.case is None:
        raise Http404("not in a case")
    if not recording.case.may_be_opened_by(request.user):
        raise Http404("not this person's case")

    was = recording.recording_type
    recording.recording_type = request.POST.get("recording_type", "").strip()[:60]
    recording.description = request.POST.get("description", "").strip()[:2000]
    recording.save(update_fields=["recording_type", "description"])
    cases.note_activity(recording.case, by=request.user)
    # A recording typed a jail call after it landed gets the Call system's
    # pass now (v1.147.2), once.
    marked = 0
    transcript = getattr(recording, "transcript", None)
    if transcript is not None and recording.recording_type != was:
        from core import call_system

        marked = call_system.mark_if_missed(transcript)
    return JsonResponse({"ok": True, "call_system": marked})


@login_required
def download_case(request: HttpRequest, case_id) -> HttpResponse:
    """Every Transcript in one Case in one zip: plain text, or with
    `?as=word` each Recording's Word document (v1.242.0).

    Transcripts only, and not the media: a Workspace is bounded by a Login
    session and a Case is not, so "everything" for a Case could be hundreds of
    gigabytes. What a person wants the recordings themselves for, they take as
    Clips.
    """
    _on_or_404()
    case = _their_case(request, case_id)

    shape = exports.zip_shape(request)
    bundle, included = exports.transcripts_zip(
        case.recordings.select_related("transcript", "user").order_by("created"),
        shape,
        request.user.username,
    )
    for one in included:
        exports.record_export(request, one, exports.zip_kind(shape))

    cases.note_activity(case, by=request.user)
    # Streamed from the spool the zip was built in (v1.134.0).
    return exports.hand_over_file(
        bundle,
        exports.zip_name(exports.zip_label(shape, f"{case.name} transcripts")),
        "application/zip",
    )


@login_required
def download_case_clips(request: HttpRequest, case_id) -> HttpResponse:
    """Every Ready Clip in one Case, flat, as the Clips page's zip is.

    Posted with `clips` (ids with commas between, v1.305.0), only the Clips
    ticked on the Clips tab come down; an id that is not a Clip of this Case
    is left out without a word, as a Clip that is not Ready always was."""
    _on_or_404()
    case = _their_case(request, case_id)
    if not settings_store.get("clips_available"):
        raise Http404("clips are off")

    from core import clip_work
    from core.clip_pages import _record
    from core.clips import Clip, RenderState

    wanted = Clip.objects.filter(recording__case=case)
    chosen = None
    if request.method == "POST":
        chosen = _clip_ids(request.POST.get("clips", ""))
        wanted = wanted.filter(pk__in=chosen)
    clips = [
        one
        for one in wanted.select_related("recording", "recording__user")
        if one.state == RenderState.READY and one.path.exists()
    ]
    if chosen is not None and not clips:
        raise Http404("none of those clips can be downloaded")

    spool = exports.spool()
    taken: set[str] = set()
    with zipfile.ZipFile(spool, "w", zipfile.ZIP_STORED) as bundle:
        for clip in clips:
            clip_work.add_to_zip(bundle, clip, taken)
            _record(request, clip, "Clip downloaded")

    cases.note_activity(case, by=request.user)
    return exports.hand_over_file(
        spool,
        exports.zip_name(f"{case.name} clips"),
        "application/zip",
    )


def _clip_ids(typed: str) -> list:
    """The ids a page posted, the ones that are ids at all."""
    import uuid

    found = []
    for one in typed.split(","):
        try:
            found.append(uuid.UUID(one.strip()))
        except ValueError:
            continue
    return found


# Sharing: who may be shared with, Share, Remove, Transfer ---------------------------


def _case_they_direct(request, case_id) -> Case:
    """The Case, if this person may add people to it and assign (Phase 9
    chapter 3): the owner, an Admin, and an also-owner."""
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=True)
    if not case.may_direct(request.user):
        raise Http404("not this person's case")
    return case


@login_required
@require_POST
def assign_recordings(request: HttpRequest, case_id) -> JsonResponse:
    """Assigned to (Phase 9 chapter 3): the recordings named go to the team
    member named, or to nobody."""
    _on_or_404()
    case = _case_they_direct(request, case_id)
    ids = [one for one in request.POST.get("recordings", "").split(",") if one]
    rows = list(case.recordings.filter(pk__in=ids))
    typed = request.POST.get("who", "").strip()
    person = None
    if typed:
        person = assignments.find_member(case, typed)
        if person is None:
            return JsonResponse(
                {"ok": False, "why": "That person is not on this case's team."},
                status=400,
            )
    cause = assignments.TICKED if len(rows) > 1 else assignments.ONE
    changed = 0
    for one in rows:
        if assignments.assign(
            one, person, by=request.user, request=request, cause=cause
        ):
            changed += 1
    cases.note_activity(case, by=request.user)
    return JsonResponse(
        {"ok": True, "changed": changed, "who": person.shown_name if person else ""}
    )


@login_required
@require_POST
def divide_recordings(request: HttpRequest, case_id) -> JsonResponse:
    """Divide among (Phase 9 chapter 3): the unassigned recordings dealt
    evenly, oldest first, among the people ticked."""
    _on_or_404()
    case = _case_they_direct(request, case_id)
    people = []
    for username in request.POST.get("who", "").split(","):
        person = assignments.find_member(case, username)
        if person is not None and person not in people:
            people.append(person)
    if not people:
        return JsonResponse(
            {"ok": False, "why": "Tick at least one person."}, status=400
        )
    counts = assignments.divide(case, people, by=request.user, request=request)
    cases.note_activity(case, by=request.user)
    return JsonResponse({"ok": True, "counts": counts})


@login_required
@require_POST
def mark_owner(request: HttpRequest, case_id) -> JsonResponse:
    """Also an owner (Phase 9 chapter 3): the one mark on a Share, the
    owner's and an Admin's to set."""
    _on_or_404()
    case = _case_they_run(request, case_id)
    if not sharing.on():
        raise Http404("Sharing is off")
    share = get_object_or_404(
        sharing.Share, pk=request.POST.get("share", ""), case=case
    )
    wanted = request.POST.get("also_owner", "") in ("1", "yes", "true", "on")
    assignments.set_also_owner(share, wanted, by=request.user, request=request)
    cases.note_activity(case, by=request.user)
    return JsonResponse({"ok": True, "also_owner": share.also_owner})


@login_required
@require_POST
def mark_reviewed(request: HttpRequest, recording_id) -> JsonResponse:
    """Reviewed (Phase 9 chapter 3): the assignee's mark, made after the
    page's question, or taken back; and the person's next recording to do."""
    _on_or_404()
    recording = get_object_or_404(
        Recording.objects.select_related("case", "assigned_to"), pk=recording_id
    )
    if recording.case is None or not recording.case.may_be_opened_by(request.user):
        raise Http404("not this person's recording")
    if not assignments.may_mark(recording, request.user):
        raise Http404("not this person's to mark")
    if request.POST.get("action", "mark") == "unmark":
        assignments.unmark_reviewed(recording, by=request.user, request=request)
    else:
        assignments.mark_reviewed(
            recording,
            by=request.user,
            request=request,
            nothing_to_note=request.POST.get("nothing", "") in ("1", "yes", "true"),
        )
    cases.note_activity(recording.case, by=request.user)
    recording.refresh_from_db()
    following = assignments.next_for(request.user, recording)
    return JsonResponse(
        {
            "ok": True,
            "reviewed": recording.reviewed_on is not None,
            "words": assignments.reviewed_words(recording, request.user),
            "next": (
                {
                    "title": following.title,
                    "url": reverse("viewer", args=[following.pk]),
                }
                if following is not None
                else None
            ),
        }
    )


@login_required
def share_who(request: HttpRequest, case_id) -> JsonResponse:
    """The colleagues this Case may be shared with, for the dialog's list."""
    _on_or_404()
    case = _case_they_direct(request, case_id)
    if not sharing.on():
        raise Http404("Sharing is off")
    for_transfer = request.GET.get("for") == "transfer"
    people = list(sharing.candidates(case, with_team=for_transfer))
    if for_transfer:
        # The team first (v1.123.0).
        team = {share.person_id for share in sharing.collaborators(case)}
        people.sort(key=lambda one: (one.pk not in team, one.shown_name.casefold()))
    return JsonResponse(
        {
            "people": [
                {"username": one.username, "name": one.shown_name} for one in people
            ]
        }
    )


@login_required
@require_POST
def share_case(request: HttpRequest, case_id) -> JsonResponse:
    """Share the Case with the person named. The dialog said what that means."""
    _on_or_404()
    case = _case_they_direct(request, case_id)
    if not sharing.on():
        raise Http404("Sharing is off")
    try:
        person = sharing.find(case, request.POST.get("who", ""))
    except sharing.NotFound as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    share = sharing.grant(case, person, actor=request.user, request=request)
    return JsonResponse({"ok": True, "share": _share_json(share)})


@login_required
@require_POST
def unshare_case(request: HttpRequest, case_id) -> JsonResponse:
    """Remove one Share. What the Collaborator added stays in the Case.

    The owner or an Admin removes anybody's; a Collaborator may remove their
    own, which is how the old owner leaves a Case they handed over.
    """
    _on_or_404()
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=True)
    if not sharing.on():
        raise Http404("Sharing is off")
    share = get_object_or_404(
        sharing.Share, pk=request.POST.get("share", ""), case=case
    )
    if not case.may_direct(request.user) and share.person_id != request.user.pk:
        raise Http404("not this person's share")
    sharing.revoke(share, actor=request.user, request=request)
    return JsonResponse(
        {"ok": True, "left": share.person_id == request.user.pk, "where": "/cases"}
    )


@login_required
@require_POST
def transfer_case(request: HttpRequest, case_id) -> JsonResponse:
    """The owner hands the Case to a colleague and stays on it as a Collaborator."""
    _on_or_404()
    case = get_object_or_404(Case, pk=case_id, deleted_on__isnull=True)
    if case.owner_id != request.user.pk:
        raise Http404("not this person's case")
    if not sharing.on():
        raise Http404("Sharing is off")
    try:
        # The team is offered too (v1.123.0): a case is handed to the people
        # on it far more often than to a stranger.
        person = sharing.find(case, request.POST.get("who", ""), with_team=True)
    except sharing.NotFound as why:
        return JsonResponse({"ok": False, "why": str(why)}, status=400)
    sharing.transfer(case, person, actor=request.user, request=request)
    return JsonResponse({"ok": True, "owner": person.shown_name})


def _share_json(share) -> dict:
    return {
        "id": share.pk,
        "name": share.person.shown_name,
        "username": share.person.username,
        "status": share.status,
        "added_on": timezone.localtime(share.added_on).strftime("%d %b %Y"),
        "last_opened": (
            timezone.localtime(share.last_opened).strftime("%d %b %Y %H:%M")
            if share.last_opened
            else ""
        ),
        "also_owner": share.also_owner,
    }


@login_required
def add_recordings(request: HttpRequest, case_id) -> HttpResponse:
    """The Case page's "Add recordings": the Upload page with the Case chosen."""
    _on_or_404()
    case = _their_case(request, case_id)
    return redirect(f"/upload?case={case.pk}")


def _compare_on() -> bool:
    from core import comparison

    return comparison.on()
