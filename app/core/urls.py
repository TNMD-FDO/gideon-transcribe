"""The pages and endpoints the app answers."""

import os

from django.urls import path

from core import (
    assistant_pages,
    bulk_pages,
    camera_path_pages,
    case_chat_pages,
    case_chronology_pages,
    case_pages,
    clip_pages,
    compilation_pages,
    dictation_pages,
    document_pages,
    endpoint_pages,
    endpoints,
    exports,
    home,
    incident_clips,
    incident_pages,
    live_pages,
    maintenance_pages,
    media_access,
    multiview_pages,
    notes_page,
    pages,
    panel,
    panel_pages,
    people_pages,
    preservation_pages,
    proposed_pages,
    reports,
    room,
    speakers_page,
    system_voices_pages,
    template_pages,
    uploads,
    viewer,
    views,
    vocabulary_pages,
    voice_book_pages,
)

urlpatterns = [
    path("healthz", views.healthz, name="healthz"),
    # Home (Phase 8 chapter 13) is where sign-in and the brand land; My
    # recordings is the working page beside it. /start is kept for old links.
    path("", home.home, name="home"),
    path("home/team-seen", home.team_seen, name="home-team-seen"),
    path("recordings", pages.recordings, name="recordings"),
    path("upload", pages.upload, name="upload"),
    # Bulk transcription (v1.173.0): files in, transcripts out, nothing kept.
    path("bulk", bulk_pages.page, name="bulk"),
    path("start", pages.start, name="start"),
    # The user guide, rendered from docs/user-guide.md (ADR 0012).
    path("help/", pages.user_guide, name="help"),
    path("upload/submit", pages.submit, name="submit"),
    # Room before upload (v1.291.0): a Raise of one's own, and the list of
    # what is using a person's space.
    path("space/raise", room.raise_own, name="room-raise"),
    path("space/using", room.using_page, name="room-using"),
    path("batch/<uuid:batch_id>", pages.batch, name="batch"),
    path("batch/<uuid:batch_id>/state", pages.batch_state, name="batch-state"),
    path("batch/<uuid:batch_id>/cancel", pages.cancel_batch, name="cancel-batch"),
    # Finishing with recordings without signing out, which is the loop an
    # office running batches actually works in.
    path("recordings/what-would-go", pages.what_would_be_cleared, name="what-would-go"),
    path("recordings/clear", pages.clear_recordings, name="clear-recordings"),
    path(
        "batch/<uuid:batch_id>/download",
        exports.batch_download,
        name="batch-download",
    ),
    # The upload sidecar's two questions. Reachable only from inside the
    # project's own network.
    path("upload-hook/", uploads.hook, name="upload-hook"),
    path("recording/<uuid:recording_id>", viewer.viewer, name="viewer"),
    path(
        "recording/<uuid:recording_id>/segments",
        viewer.segments,
        name="segments",
    ),
    path(
        "recording/<uuid:recording_id>/find",
        viewer.find,
        name="recording-find",
    ),
    # The Preview's reading around a moment (v1.98.0).
    path(
        "recording/<uuid:recording_id>/around",
        viewer.around,
        name="recording-around",
    ),
    # One frame of a video at a moment, cut on request and never kept (v1.185.0).
    path(
        "recording/<uuid:recording_id>/still",
        viewer.still,
        name="recording-still",
    ),
    # A note at a moment, on the line being spoken or where nothing is said (v1.99.0).
    path(
        "recording/<uuid:recording_id>/note-at",
        viewer.note_at,
        name="recording-note-at",
    ),
    path(
        "recording/<uuid:recording_id>/segment/<int:segment_id>",
        viewer.correct,
        name="correct",
    ),
    # A note on a line (Phase 8 chapter 2).
    path(
        "recording/<uuid:recording_id>/segment/<int:segment_id>/note",
        viewer.note,
        name="line-note",
    ),
    path(
        "recording/<uuid:recording_id>/details",
        viewer.details,
        name="details",
    ),
    # Translate again (ADR 0026, v1.162.0): the English written again from
    # the words as spoken, from the Details tab.
    path(
        "recording/<uuid:recording_id>/translate-again",
        viewer.translate_again,
        name="translate_again",
    ),
    # Where the English stands, for the page's pill while a run works
    # (v1.256.0): counts and fixed words, never a line.
    path(
        "recording/<uuid:recording_id>/english",
        viewer.english_state,
        name="english_state",
    ),
    # Whether the Playback copy is ready, for a viewer that opened before it was.
    path(
        "recording/<uuid:recording_id>/media",
        viewer.media_state,
        name="media-state",
    ),
    path(
        "recording/<uuid:recording_id>/speakers/undo",
        viewer.speakers_undo,
        name="speakers-undo",
    ),
    path(
        "recording/<uuid:recording_id>/speakers/swap",
        viewer.speakers_swap,
        name="speakers-swap",
    ),
    path(
        "recording/<uuid:recording_id>/rename", viewer.rename, name="rename-recording"
    ),
    # GET is the Speakers page (v1.50.0); POST renames or merges, as before.
    path(
        "recording/<uuid:recording_id>/speakers/classic",
        speakers_page.classic,
        name="speakers-classic",
    ),
    # The Speakers as the page lists them, read again after each change
    # (v1.286.0), so the page goes on to the next Speaker without loading.
    path(
        "recording/<uuid:recording_id>/speakers/cards",
        speakers_page.cards_feed,
        name="speakers-cards",
    ),
    path(
        "recording/<uuid:recording_id>/speakers",
        speakers_page.route,
        name="speakers",
    ),
    # One line given to a Speaker: the Speakers window's number keys.
    path(
        "recording/<uuid:recording_id>/segment/<int:segment_id>/speaker",
        viewer.line_speaker,
        name="line-speaker",
    ),
    # Correct multiple lines, and Listen again (v1.283.0).
    path(
        "recording/<uuid:recording_id>/lines/speaker",
        viewer.lines_speaker,
        name="lines-speaker",
    ),
    path(
        "recording/<uuid:recording_id>/voices/again",
        viewer.voices_again,
        name="voices-again",
    ),
    # Naming line by line (v1.284.0): the one button after the yes and no.
    path(
        "recording/<uuid:recording_id>/speaker/by-line",
        viewer.speaker_by_line,
        name="speaker-by-line",
    ),
    # "I can't tell who this is" on the Speakers page (v1.286.0).
    path(
        "recording/<uuid:recording_id>/speaker/cant-tell",
        viewer.speaker_cant_tell,
        name="speaker-cant-tell",
    ),
    # What the speaker picker offers (v1.142.0).
    path(
        "recording/<uuid:recording_id>/picker",
        viewer.picker,
        name="picker",
    ),
    # A tab of the work area, or the Speakers window, in a window of its own.
    path(
        "recording/<uuid:recording_id>/window/<slug:panel>",
        viewer.window,
        name="viewer-window",
    ),
    # The three exports: Word, plain text, and Captions.
    path(
        "recording/<uuid:recording_id>/export/<str:shape>",
        exports.export,
        name="export",
    ),
    path(
        "recording/<uuid:recording_id>/delete",
        pages.delete_recording,
        name="delete-recording",
    ),
    # Every refused upload in a case at once (v1.181.0).
    path(
        "case/<uuid:case_id>/refused/remove",
        pages.remove_refused,
        name="remove-refused",
    ),
    # Trying again, and processing again: each a Batch of one Recording.
    path("recording/<uuid:recording_id>/retry", pages.retry, name="retry"),
    path(
        "recording/<uuid:recording_id>/process-again",
        pages.process_again,
        name="process-again",
    ),
    # The AI assistant: one state answer the viewer polls, and one POST per
    # thing a person does. Every call runs on llm-worker; nothing here waits.
    path(
        "recording/<uuid:recording_id>/assistant",
        assistant_pages.state,
        name="assistant-state",
    ),
    path(
        "recording/<uuid:recording_id>/summaries",
        assistant_pages.new_summary,
        name="new-summary",
    ),
    path(
        "summary/<uuid:summary_id>/regenerate",
        assistant_pages.regenerate_summary,
        name="regenerate-summary",
    ),
    path(
        "summary/<uuid:summary_id>/delete",
        assistant_pages.delete_summary,
        name="delete-summary",
    ),
    path(
        "summary/<uuid:summary_id>/export",
        assistant_pages.export_summary,
        name="export-summary",
    ),
    path(
        "recording/<uuid:recording_id>/chats",
        assistant_pages.new_chat,
        name="new-chat",
    ),
    path("chat/<uuid:chat_id>/ask", assistant_pages.ask, name="ask"),
    path("chat/<uuid:chat_id>/delete", assistant_pages.delete_chat, name="delete-chat"),
    path("chat/<uuid:chat_id>/export", assistant_pages.export_chat, name="export-chat"),
    path(
        "recording/<uuid:recording_id>/suggest",
        assistant_pages.suggest,
        name="suggest-names",
    ),
    path(
        "suggestion/<uuid:suggestion_id>/<str:verdict>",
        assistant_pages.decide,
        name="decide-suggestion",
    ),
    # The Speaker check (Phase 5 chapter 3): a run, one correction decided,
    # every pending correction accepted.
    path(
        "recording/<uuid:recording_id>/speaker-check",
        assistant_pages.speaker_check_run,
        name="speaker-check",
    ),
    path(
        "correction/<uuid:correction_id>/<str:verdict>",
        assistant_pages.decide_correction,
        name="decide-correction",
    ),
    path(
        "recording/<uuid:recording_id>/corrections/accept-all",
        assistant_pages.accept_corrections,
        name="accept-corrections",
    ),
    path(
        "handover/<int:handover_id>/<str:verdict>",
        assistant_pages.decide_handover,
        name="decide-handover",
    ),
    # The unit's voice book (Phase 5 chapter 2, v1.146.0).
    path("voices", voice_book_pages.voices, name="voices"),
    path(
        "voices/<uuid:voice_id>/recognition",
        voice_book_pages.recognition,
        name="voices-recognition",
    ),
    path(
        "voices/<uuid:voice_id>/forget",
        voice_book_pages.forget,
        name="voices-forget",
    ),
    # The phone system's voice (v1.159.0): the Phone systems tab, its
    # Admin acts, and the guided page's way back for a line given by voice.
    path("voices/phone-systems", system_voices_pages.systems, name="voices-systems"),
    path(
        "voices/phone-systems/<uuid:voice_id>/<str:action>",
        system_voices_pages.act,
        name="voices-system-act",
    ),
    path(
        "recording/<uuid:recording_id>/speakers/system-line/<str:verdict>",
        system_voices_pages.line,
        name="speakers-system-line",
    ),
    path(
        "recording/<uuid:recording_id>/book-check",
        voice_book_pages.check,
        name="book-check",
    ),
    path(
        "book-check/<int:check_id>/<str:verdict>",
        voice_book_pages.decide,
        name="decide-book-check",
    ),
    path(
        "voice-match/<int:match_id>/<str:verdict>",
        assistant_pages.decide_voice_match,
        name="decide-voice-match",
    ),
    path(
        "recording/<uuid:recording_id>/stage/<int:stage>",
        assistant_pages.speakers_stage,
        name="speakers-stage",
    ),
    path(
        "recording/<uuid:recording_id>/corrections/<str:verdict>-many",
        assistant_pages.decide_corrections,
        name="decide-corrections",
    ),
    # The sign-out dialog's two downloads, across the whole Workspace.
    path(
        "download/<str:shape>",
        exports.workspace_download,
        name="workspace-download",
    ),
    # Cases: where a Recording lives once somebody means to keep it. Every one
    # of these answers "not found" while Folder management is off.
    path("cases", case_pages.cases_page, name="cases"),
    path("cases/new", case_pages.new_case, name="new-case"),
    path("cases/where", case_pages.where_it_could_go, name="where-it-could-go"),
    # The Retention policy: Keep on a warned Case, and the Recycle bin where
    # the clock's deletions wait.
    path("cases/bin", case_pages.recycle_bin, name="recycle-bin"),
    # Archived (Phase 14 chapter 2): the Preservation copies of Cases that are
    # gone for good, and the copy of a Case that waits in the Recycle bin.
    path("cases/archived", preservation_pages.archived, name="archived"),
    path(
        "cases/archived/<uuid:copy_id>/download",
        preservation_pages.archived_download,
        name="archived-download",
    ),
    path(
        "cases/archived/<uuid:copy_id>/remove",
        preservation_pages.archived_remove,
        name="archived-remove",
    ),
    path(
        "cases/archived/<uuid:copy_id>/saved",
        preservation_pages.archived_saved,
        name="archived-saved",
    ),
    path(
        "cases/bin/<uuid:case_id>/preservation/saved",
        preservation_pages.bin_saved,
        name="bin-preservation-saved",
    ),
    path(
        "cases/bin/<uuid:case_id>/preservation/download",
        preservation_pages.bin_download,
        name="bin-preservation-download",
    ),
    path(
        "cases/bin/<uuid:case_id>/preservation/make",
        preservation_pages.bin_make,
        name="bin-preservation-make",
    ),
    path(
        "cases/bin/what-would-go",
        case_pages.bin_what_would_go,
        name="bin-what-would-go",
    ),
    path("cases/bin/empty", case_pages.empty_bin, name="empty-bin"),
    path("case/<uuid:case_id>/keep", case_pages.keep_case, name="keep-case"),
    # Documents beside the cameras (Phase 8 chapter 4, part 1).
    path(
        "case/<uuid:case_id>/documents/add",
        document_pages.add,
        name="add-document",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>",
        document_pages.page,
        name="document",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/page/<int:number>.png",
        document_pages.picture,
        name="document-picture",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/state",
        document_pages.state,
        name="document-state",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/compare",
        document_pages.compare,
        name="document-compare",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/comparison",
        document_pages.comparison_state,
        name="document-comparison",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/comparison/act",
        document_pages.comparison_act,
        name="document-comparison-act",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/comparison/look",
        document_pages.comparison_look,
        name="document-comparison-look",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/comparison/page",
        document_pages.comparison_page,
        name="document-comparison-page",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/comparison/export",
        document_pages.comparison_export,
        name="document-comparison-export",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/download",
        document_pages.download,
        name="document-download",
    ),
    path(
        "case/<uuid:case_id>/document/<uuid:document_id>/act",
        document_pages.act,
        name="document-act",
    ),
    # Download notes (Phase 8 chapter 2): every note in the case, as Word.
    path("case/<uuid:case_id>/notes.docx", case_pages.notes_export, name="case-notes"),
    # The case's chronology (Phase 10 chapter 1).
    path(
        "case/<uuid:case_id>/chronology.json",
        case_chronology_pages.day,
        name="case-chronology",
    ),
    # The Incidents tab's strip (Phase 10 chapter 5, v1.180.0).
    path(
        "case/<uuid:case_id>/incidents/strip.json",
        case_chronology_pages.strip,
        name="case-incident-strip",
    ),
    # The Map tab (Phase 12 chapter 1): the cameras' paths from their files.
    path("case/<uuid:case_id>/map.json", camera_path_pages.map_json, name="case-map"),
    path("case/<uuid:case_id>/map", case_pages.map_page, name="case-map-page"),
    path(
        "case/<uuid:case_id>/paths/add",
        camera_path_pages.paths_add,
        name="case-paths-add",
    ),
    path(
        "recording/<uuid:recording_id>/path",
        camera_path_pages.add,
        name="camera-path-add",
    ),
    path(
        "recording/<uuid:recording_id>/path/remove",
        camera_path_pages.remove,
        name="camera-path-remove",
    ),
    path(
        "recording/<uuid:recording_id>/map-shape",
        camera_path_pages.map_shape,
        name="recording-map-shape",
    ),
    path(
        "recording/<uuid:recording_id>/path/offer",
        camera_path_pages.offer,
        name="camera-path-offer",
    ),
    path(
        "case/<uuid:case_id>/map/picture",
        camera_path_pages.picture,
        name="case-map-picture",
    ),
    path(
        "case/<uuid:case_id>/map/timelapse",
        camera_path_pages.timelapse,
        name="case-map-timelapse",
    ),
    path(
        "case/<uuid:case_id>/map/note-all",
        camera_path_pages.note_all,
        name="case-map-note-all",
    ),
    path(
        "case/<uuid:case_id>/paths/waiting/<uuid:waiting_id>/remove",
        camera_path_pages.waiting_remove,
        name="case-paths-waiting-remove",
    ),
    path(
        "case/<uuid:case_id>/paths/waiting/<uuid:waiting_id>/add-anyway",
        camera_path_pages.waiting_add_anyway,
        name="case-paths-waiting-add-anyway",
    ),
    path(
        "case/<uuid:case_id>/paths/waiting/remove-all",
        camera_path_pages.waiting_remove_all,
        name="case-paths-waiting-remove-all",
    ),
    path(
        "recording/<uuid:recording_id>/path/where",
        camera_path_pages.where,
        name="camera-path-where",
    ),
    # The same reading for all of a Speaker's lines at once (v1.287.0).
    path(
        "recording/<uuid:recording_id>/path/officers",
        camera_path_pages.officers,
        name="camera-path-officers",
    ),
    path(
        "case/<uuid:case_id>/chronology/running",
        case_chronology_pages.running,
        name="case-chronology-running",
    ),
    # An incident from a span (Phase 10 chapter 2, v1.167.0).
    path(
        "case/<uuid:case_id>/chronology/span",
        case_chronology_pages.span,
        name="case-chronology-span",
    ),
    path(
        "case/<uuid:case_id>/chronology/sitting",
        case_chronology_pages.span_sitting,
        name="case-chronology-sitting",
    ),
    path(
        "case/<uuid:case_id>/chronology/incident",
        case_chronology_pages.make_incident,
        name="case-chronology-incident",
    ),
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>/add-from-chronology",
        case_chronology_pages.add_to_incident,
        name="incident-add-from-chronology",
    ),
    # The Proposed events tab (Phase 10 chapter 4, v1.169.0).
    path("case/<uuid:case_id>/proposed.json", proposed_pages.tab, name="case-proposed"),
    path(
        "case/<uuid:case_id>/proposed/act",
        proposed_pages.act,
        name="case-proposed-act",
    ),
    path(
        "case/<uuid:case_id>/chronology.<str:kind>",
        case_chronology_pages.export,
        name="case-chronology-export",
    ),
    path(
        "recording/<uuid:recording_id>/clock",
        case_chronology_pages.place,
        name="recording-clock",
    ),
    path(
        "recording/<uuid:recording_id>/clock/off",
        case_chronology_pages.unplace,
        name="recording-clock-off",
    ),
    # Placed by sound, and the suggestion set aside (v1.186.0).
    path(
        "recording/<uuid:recording_id>/clock/by-sound",
        case_chronology_pages.place_by_sound,
        name="recording-clock-by-sound",
    ),
    path(
        "recording/<uuid:recording_id>/clock/not-this",
        case_chronology_pages.set_aside_match,
        name="recording-clock-not-this",
    ),
    path(
        "recording/<uuid:recording_id>/note/to-check",
        case_chronology_pages.to_check,
        name="note-to-check",
    ),
    path(
        "case/<uuid:case_id>/recordings.csv",
        case_pages.recordings_csv,
        name="case-list",
    ),
    # The English on its way, for the Recordings tab's rows (v1.256.0).
    path(
        "case/<uuid:case_id>/english",
        case_pages.english_state,
        name="case-english",
    ),
    path("case/<uuid:case_id>/restore", case_pages.restore_case, name="restore-case"),
    path("case/<uuid:case_id>/wipe", case_pages.wipe_case, name="wipe-case"),
    # The case's videos prepared for summaries and chat, on purpose (Phase 4 ch. 7).
    path("case/<uuid:case_id>/vision", case_pages.vision_case, name="vision-case"),
    path(
        "case/<uuid:case_id>/summaries-tonight",
        case_pages.summaries_tonight_case,
        name="summaries-tonight-case",
    ),
    # Incidents (Phase 6 chapter 1): the page of its own, its state and its
    # one act endpoint; and, from the case page, New incident and the offer.
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>",
        incident_pages.page,
        name="incident",
    ),
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>/state",
        incident_pages.state,
        name="incident-state",
    ),
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>/act",
        incident_pages.act,
        name="incident-act",
    ),
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>/export/<str:kind>",
        incident_pages.export,
        name="incident-export",
    ),
    path(
        "incident-camera/<uuid:camera_id>/lines",
        incident_pages.lines,
        name="incident-camera-lines",
    ),
    # A few seconds of a camera's sound, drawn, for Sync by hand (v1.255.0).
    path(
        "incident-camera/<uuid:camera_id>/sound",
        incident_pages.sound,
        name="incident-camera-sound",
    ),
    # Gideon on the incident page (Phase 7 chapter 5).
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>/chat",
        incident_pages.chat_state,
        name="incident-chat-state",
    ),
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>/chats",
        incident_pages.new_chat,
        name="incident-new-chat",
    ),
    # Find on the incident page (Phase 7 chapter 3).
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>/find",
        incident_pages.find,
        name="incident-find",
    ),
    # Clip this event (Phase 7 chapter 1).
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>/event/<uuid:event_id>/clip",
        incident_clips.make_clip,
        name="incident-clip",
    ),
    # The clip from the strip (Phase 6 chapter 5): a span, no event.
    path(
        "case/<uuid:case_id>/incident/<uuid:incident_id>/clip",
        incident_clips.make_clip,
        name="incident-span-clip",
    ),
    path(
        "case/<uuid:case_id>/incidents/new",
        incident_pages.new_incident,
        name="new-incident",
    ),
    path(
        "case/<uuid:case_id>/incidents/decline",
        incident_pages.decline_offer,
        name="decline-incident-offer",
    ),
    path(
        "case/<uuid:case_id>/incidents/add",
        incident_pages.add_to_incident,
        name="add-to-incident",
    ),
    path("case/<uuid:case_id>", case_pages.case_page, name="case"),
    # The Record page (Phase 3): a Recording made in the browser.
    # Recorded here (its old tab address redirects home), and the New recording page,
    # which a Case page also opens with its case preset.
    path("record", dictation_pages.record_tab, name="record"),
    path("record/new", live_pages.record, name="record-new"),
    path("record/start", live_pages.start, name="record-start"),
    path("record/people", live_pages.people, name="record-people"),
    path("record/colleague", live_pages.colleague, name="record-colleague"),
    path("record/preferences", live_pages.preferences, name="record-preferences"),
    # Dictations (Phase 3): the tab, the Dictate page, and a row's acts.
    # The old addresses, kept as redirects for a bookmark.
    path("dictations", dictation_pages.dictations, name="dictations"),
    path("dictate", dictation_pages.dictate, name="dictate"),
    path(
        "dictation/<uuid:recording_id>/state",
        dictation_pages.state,
        name="dictation-state",
    ),
    path(
        "dictation/<uuid:recording_id>/memo",
        dictation_pages.memo,
        name="dictation-memo",
    ),
    path(
        "dictation/<uuid:recording_id>/who", dictation_pages.who, name="dictation-who"
    ),
    path(
        "dictation/<uuid:recording_id>/send",
        dictation_pages.send,
        name="dictation-send",
    ),
    path(
        "dictation/<uuid:recording_id>/take-back",
        dictation_pages.take_back,
        name="dictation-take-back",
    ),
    path(
        "dictation/<uuid:recording_id>/hold",
        dictation_pages.hold,
        name="dictation-hold",
    ),
    # Folders under Recorded here (v1.266.0): a person's own, for sorting.
    path(
        "dictation/<uuid:recording_id>/folder",
        dictation_pages.folder_put,
        name="dictation-folder",
    ),
    path("dictation/folders/new", dictation_pages.folder_new, name="folder-new"),
    path(
        "dictation/folders/<int:folder_id>/rename",
        dictation_pages.folder_rename,
        name="folder-rename",
    ),
    path(
        "dictation/folders/<int:folder_id>/remove",
        dictation_pages.folder_remove,
        name="folder-remove",
    ),
    path(
        "record/<uuid:recording_id>/upload",
        live_pages.note_upload,
        name="record-upload",
    ),
    path("record/<uuid:recording_id>/ended", live_pages.ended, name="record-ended"),
    path(
        "record/<uuid:recording_id>/stretch", live_pages.stretch, name="record-stretch"
    ),
    path("record/<uuid:recording_id>/state", live_pages.state, name="record-state"),
    path("case/<uuid:case_id>/rename", case_pages.rename_case, name="rename-case"),
    # Sharing: the people a Case may be shared with, Share, Remove, Transfer.
    path("case/<uuid:case_id>/share/who", case_pages.share_who, name="share-who"),
    path("case/<uuid:case_id>/share", case_pages.share_case, name="share-case"),
    path("case/<uuid:case_id>/unshare", case_pages.unshare_case, name="unshare-case"),
    path(
        "case/<uuid:case_id>/transfer", case_pages.transfer_case, name="transfer-case"
    ),
    # The Speakers tab's acts: add a Person, and rename, edit, merge or delete one.
    path("case/<uuid:case_id>/people", people_pages.add_person, name="add-person"),
    # The Chat tab: the Case Chat's state, New chat, Ask, Delete, Export.
    path("case/<uuid:case_id>/chat", case_chat_pages.state, name="case-chat-state"),
    path("case/<uuid:case_id>/chats", case_chat_pages.new_chat, name="new-case-chat"),
    path("case-chat/<uuid:chat_id>/ask", case_chat_pages.ask, name="ask-case-chat"),
    path(
        "case-chat/<uuid:chat_id>/delete",
        case_chat_pages.delete_chat,
        name="delete-case-chat",
    ),
    path(
        "case-chat/<uuid:chat_id>/export",
        case_chat_pages.export,
        name="export-case-chat",
    ),
    path("person/<uuid:person_id>", people_pages.person_action, name="person-action"),
    path(
        "case/<uuid:case_id>/assign",
        case_pages.assign_recordings,
        name="assign-recordings",
    ),
    path(
        "case/<uuid:case_id>/divide",
        case_pages.divide_recordings,
        name="divide-recordings",
    ),
    path(
        "case/<uuid:case_id>/share/owner",
        case_pages.mark_owner,
        name="share-owner",
    ),
    path(
        "recording/<uuid:recording_id>/reviewed",
        case_pages.mark_reviewed,
        name="mark-reviewed",
    ),
    path("case/<uuid:case_id>/notes-page", notes_page.page, name="notes-page"),
    path(
        "case/<uuid:case_id>/notes-page/list",
        notes_page.list_json,
        name="notes-page-list",
    ),
    path(
        "case/<uuid:case_id>/notes-page/find",
        notes_page.find,
        name="notes-page-find",
    ),
    path(
        "case/<uuid:case_id>/vocabulary",
        vocabulary_pages.term_action,
        name="case-vocabulary",
    ),
    path(
        "case/<uuid:case_id>/side-rule",
        vocabulary_pages.side_rule,
        name="case-side-rule",
    ),
    path("case/<uuid:case_id>/delete", case_pages.delete_case, name="delete-case"),
    path(
        "case/<uuid:case_id>/what-would-go",
        case_pages.what_would_go,
        name="what-would-go",
    ),
    path("case/<uuid:case_id>/add", case_pages.add_recordings, name="add-recordings"),
    path(
        "case/<uuid:case_id>/download",
        case_pages.download_case,
        name="case-download",
    ),
    # The Preservation copy (Phase 14 chapter 1): how it stands, Make, Stop,
    # and the kept zip.
    path(
        "case/<uuid:case_id>/preservation",
        preservation_pages.status,
        name="preservation-status",
    ),
    path(
        "case/<uuid:case_id>/preservation/make",
        preservation_pages.make,
        name="preservation-make",
    ),
    path(
        "case/<uuid:case_id>/preservation/stop",
        preservation_pages.stop,
        name="preservation-stop",
    ),
    path(
        "case/<uuid:case_id>/preservation/download",
        preservation_pages.download,
        name="preservation-download",
    ),
    path(
        "case/<uuid:case_id>/download-clips",
        case_pages.download_case_clips,
        name="case-clips-download",
    ),
    # The Compilation (Phase 13 chapter 11): several Clips of the Case joined
    # into one file.
    path(
        "case/<uuid:case_id>/clip-sets",
        clip_pages.change_sets,
        name="clip-sets",
    ),
    path(
        "case/<uuid:case_id>/compilation/new",
        compilation_pages.arrange,
        name="compilation-arrange",
    ),
    path(
        "case/<uuid:case_id>/compilations",
        compilation_pages.make,
        name="compilation-make",
    ),
    path(
        "compilation/<uuid:compilation_id>",
        compilation_pages.rename,
        name="compilation-rename",
    ),
    path(
        "compilation/<uuid:compilation_id>/state",
        compilation_pages.state,
        name="compilation-state",
    ),
    path(
        "compilation/<uuid:compilation_id>/retry",
        compilation_pages.retry,
        name="compilation-retry",
    ),
    path(
        "compilation/<uuid:compilation_id>/delete",
        compilation_pages.delete,
        name="compilation-delete",
    ),
    path(
        "compilation/<uuid:compilation_id>/download",
        compilation_pages.download,
        name="compilation-download",
    ),
    # The Multiview (Phase 13 chapter 14): built on the page where it plays.
    path("case/<uuid:case_id>/multiview", multiview_pages.new, name="multiview-new"),
    path(
        "case/<uuid:case_id>/multiview/act",
        multiview_pages.act,
        name="multiview-act",
    ),
    path("multiview/<uuid:multiview_id>", multiview_pages.page, name="multiview"),
    path(
        "multiview/<uuid:multiview_id>/delete",
        multiview_pages.delete,
        name="multiview-delete",
    ),
    path(
        "multiview/<uuid:multiview_id>/clip",
        multiview_pages.clip,
        name="multiview-clip",
    ),
    path(
        "multiview/<uuid:multiview_id>/incident",
        multiview_pages.make_incident,
        name="multiview-incident",
    ),
    path(
        "recording/<uuid:recording_id>/move",
        case_pages.move_to_case,
        name="move-to-case",
    ),
    path(
        "recording/<uuid:recording_id>/case-details",
        case_pages.set_details,
        name="case-details",
    ),
    # Clips: a chosen span of a Recording, as a file for outside the app.
    path("clips", clip_pages.clips_page, name="clips"),
    path("clips/download", clip_pages.download_all_clips, name="download-clips"),
    path(
        "recording/<uuid:recording_id>/clips",
        clip_pages.clips_of,
        name="clips-of",
    ),
    path(
        "recording/<uuid:recording_id>/clips/save",
        clip_pages.save_clip,
        name="save-clip",
    ),
    path("clip/<uuid:clip_id>", clip_pages.change_clip, name="change-clip"),
    path(
        "clip/<uuid:clip_id>/rerender",
        clip_pages.rerender_clip,
        name="rerender-clip",
    ),
    path("clip/<uuid:clip_id>/delete", clip_pages.delete_clip, name="delete-clip"),
    # Phase 13 chapter 12: the first frame of a Clip's own file, and whether
    # its file is still being made.
    path("clip/<uuid:clip_id>/still", clip_pages.clip_still, name="clip-still"),
    path("clip/<uuid:clip_id>/state", clip_pages.clip_state, name="clip-state"),
    path(
        "clip/<uuid:clip_id>/download",
        clip_pages.download_clip,
        name="download-clip",
    ),
    # Caddy asks this before it serves a Playback copy, a waveform, or a Clip.
    path("media-auth", media_access.may_serve, name="media-auth"),
    # And before it serves the street map (Phase 12 chapter 1).
    path("maps-auth", media_access.may_serve_map, name="maps-auth"),
    # The Admin panel. Users never see any of it.
    path("panel/", panel.panel, name="panel"),
    path("panel/status", panel_pages.status, name="panel-status"),
    # Report a problem (Phase 8 chapter 3): the box's Send, and the Panel's page.
    path("report", reports.send, name="report"),
    path("panel/reports", panel_pages.reports_page, name="panel-reports"),
    path(
        "panel/reports/<uuid:report_id>/<str:state>",
        panel_pages.report_mark,
        name="panel-report-mark",
    ),
    path("panel/status/lines", panel_pages.status_lines, name="panel-status-lines"),
    path("panel/queue", panel_pages.queue_page, name="panel-queue"),
    path("panel/usage", panel_pages.usage_page, name="panel-usage"),
    path("panel/usage/report", panel_pages.usage_report, name="panel-usage-report"),
    path("panel/queue/state", panel_pages.queue_state, name="panel-queue-state"),
    path(
        "panel/queue/<uuid:job_id>/cancel",
        panel_pages.cancel_job,
        name="panel-cancel-job",
    ),
    # Endpoints (Phase 13 chapter 17): the call other programs make, with a
    # key and no session, and the Panel page it is controlled from.
    path(
        endpoints.PATH.lstrip("/"),
        endpoint_pages.transcriptions,
        name="endpoint-transcriptions",
    ),
    path("panel/endpoints", endpoint_pages.page, name="panel-endpoints"),
    path("panel/endpoints/switch", endpoint_pages.switch, name="panel-endpoint-switch"),
    path("panel/endpoints/limits", endpoint_pages.limits, name="panel-endpoint-limits"),
    path("panel/endpoints/add", endpoint_pages.add, name="panel-endpoint-add"),
    path(
        "panel/endpoints/service/<int:pk>",
        endpoint_pages.act,
        name="panel-endpoint-service",
    ),
    path(
        "panel/endpoints/service/<int:pk>/details",
        endpoint_pages.service_details,
        name="panel-endpoint-service-details",
    ),
    path("panel/users", panel_pages.users, name="panel-users"),
    path("panel/users/<str:username>", panel_pages.user_action, name="panel-user"),
    path(
        "panel/users/<str:username>/details",
        panel_pages.user_details,
        name="panel-user-details",
    ),
    path(
        "panel/users/<str:username>/workspace",
        panel_pages.workspace,
        name="panel-workspace",
    ),
    path(
        "panel/users/<str:username>/local",
        panel_pages.local_admin_action,
        name="panel-local-admin",
    ),
    path(
        "panel/local-admin",
        panel_pages.create_local_admin,
        name="panel-create-local-admin",
    ),
    path(
        "panel/directory/test",
        panel_pages.test_directory,
        name="panel-test-directory",
    ),
    path(
        "panel/directory/check",
        panel_pages.check_directory_now,
        name="panel-check-directory",
    ),
    path("panel/audit", panel_pages.audit_log, name="panel-audit"),
    path("panel/audit/check", panel_pages.integrity_check, name="panel-integrity"),
    path("panel/installation", panel_pages.installation, name="panel-installation"),
    path("panel/help", panel_pages.admin_guide, name="panel-help"),
    path("panel/assistant/test", panel_pages.test_engine, name="panel-test-engine"),
    path("panel/templates", template_pages.templates, name="panel-templates"),
    path("panel/appearance/logo", panel.logo, name="panel-logo"),
    path("panel/email/test", panel_pages.test_mail, name="panel-test-mail"),
    # The logo itself, for the sign-in page nobody has signed in to yet.
    path("branding/logo", views.logo, name="logo"),
    path(
        "panel/templates/prompt/<str:key>",
        template_pages.prompt_template,
        name="panel-prompt-template",
    ),
    path(
        "panel/templates/summary",
        template_pages.add_summary_template,
        name="panel-add-summary-template",
    ),
    path(
        "panel/templates/starters/<str:key>",
        template_pages.starter_questions,
        name="panel-starter-questions",
    ),
    path(
        "panel/templates/summary/<uuid:template_id>",
        template_pages.summary_template,
        name="panel-summary-template",
    ),
    path("panel/settings/<str:page>", panel.settings_page, name="panel-settings"),
    path("panel/settings/<str:page>/edit", panel.edit, name="panel-edit"),
    path("panel/apply", panel.apply, name="panel-apply"),
    path(
        "panel/vision/request/<uuid:request_id>",
        panel.vision_request,
        name="panel-vision-request",
    ),
    path("panel/cancel", panel.cancel_all, name="panel-cancel"),
    path("session", views.session_state, name="session-state"),
    # Maintenance windows (Phase 13 chapter 6): what the Maintenance page and
    # a covered page ask once a minute, and the Admin panel's page.
    path("maintenance/state", maintenance_pages.state, name="maintenance-state"),
    path("panel/maintenance", maintenance_pages.panel_page, name="panel-maintenance"),
    path("sign-in", views.sign_in, name="sign-in"),
    path("sign-out", views.sign_out, name="sign-out"),
]

# A local walk alone (docs/local-walk.md): Django's own server serves the
# recordings' playback copies when APP_LOCAL_MEDIA is set by run_local.sh, so
# the wall and the Preview can play and seek. On a server Caddy serves them
# and this never runs; the variable is set nowhere else.
if os.environ.get("APP_LOCAL_MEDIA") == "1":
    from django.urls import re_path

    from core import local_media

    urlpatterns.append(re_path(r"^case-media/(?P<path>.*)$", local_media.serve))
