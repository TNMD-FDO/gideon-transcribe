# WhisperX service API and operating contract

The WhisperX service is the independent transcription engine of Gideon Transcribe. It transcribes, aligns, and diarizes one audio file per request on the GPU, using a fresh, pinned build of WhisperX and nothing reused from any older app. It is not part of the app: it has its own folder in the repository, `whisperx-service/`, with its own Dockerfile, `compose.yaml`, `.env.example`, `models.yaml`, version number, and README, and it runs without the app. Any application that holds a token for it is a Consumer and uses the same contract; Gideon Transcribe is the first Consumer. The service runs exactly one job at a time across every Consumer, in arrival order within a priority (the `priority` request field, 0 for every job unless the Consumer asks), and that serial behaviour is part of its published contract, not an internal detail.

This document is the contract: the HTTP API under `/v1/`, the job states and failure classes, the queue and its durability, the models and their pins, the tokens, the limits, and the operating rules. It carries every decision the planning tickets made about the service; the app-side behaviour (how the app maps a Recording to Runs, what users see, the admin settings) lives in the app's chapters. In the repository this document ships as `docs/whisperx-api.md`, beside the service's own README.

## Principles and vocabulary

1. **Independent.** The service is its own folder in the repository with its own image, Compose file, version, and README, and runs without the app. Other Consumers use the same contract.
2. **One job at a time across every Consumer, enforced here.** The app's Queue orders and presents; the service's line is the only place the GPU rule is enforced, so no Consumer can bypass it. A future move to parallel transcription (a second worker or a second GPU) is a change to the service that every Consumer inherits without code changes of its own.
3. **Recognition only.** The app prepares audio and merges results; the service transcribes, aligns, and diarizes one file per request. It tolerates any audio ffmpeg can decode and documents the prepared WAV (16 kHz, mono, 16-bit PCM, the format WhisperX's own loader produces) as the expected input. The service never trims or drops audio; the only way it can leave speech out is a voice-activity decision, and every such setting is recorded in the result.
4. **Holds nothing it could leak.** No titles, file names, or user names travel to the service; audio is deleted the moment a job ends; results wait at most 24 hours; logs carry metadata only.
5. **Every setting used is echoed in every result**, so a Consumer's Provenance can name them without guessing.

Words. The service's own API says `job`. Inside the app, one Side's pass through the service is a **Run**; a Job has one Run per Side, and the app merges the Runs' Segments into the one Transcript by time. So two lines exist by design and their units differ: the app's Job is one Recording, the service's job is one Side. A multi-Side Recording (a Two-channel call, or distinct audio tracks) is several requests that the app merges. An application holding a token is a **Consumer**. The app keeps its own Queue for what the service cannot know: Batches, per-user limits, the order of a Recording's Sides, the Workspace keep-alive rule, and what users see.

## The serial rule and the durable line

- First in, first out across every Consumer. One job runs at a time. A Consumer sees only its own jobs, but each job's `position` and `audio_minutes_ahead` count everyone's: `position` is the number of jobs ahead of this one (the running job counts as one) and `audio_minutes_ahead` is their audio minutes, across every Consumer.
- The line lives in the service's own SQLite database on its own volume, so a restart keeps every queued job in order. A job that was running when the service stopped goes back to the head of the line once (`attempt` becomes 2); if it is interrupted again it fails with `service_restarted`. A queued job is run when its turn comes even if its Consumer has stopped polling; a Consumer that has given up on a job deletes it to free the GPU.
- Duplicate protection: a submission whose `client_reference` matches a queued or running job from the same Consumer returns that job's status (`200`, not a new `202`).
- No per-Consumer caps inside the service; the app's Queue sets per-user limits (see the transcription queue chapter).
- **Speed and the estimated wait.** The status endpoint publishes `speed`: audio minutes processed per wall-clock minute, a rolling average of the last ten completed jobs, kept per model and separately for Diarization on and off. Translate and transcribe are not separated, since their speeds match. The service never states a wait; the Consumer multiplies `audio_minutes_ahead` by the matching speed. Polling every three to five seconds is the intended use.
- Reference points from the research, until measured: WhisperX quotes about seventy times real time for batched transcription (with large-v2, no GPU named), and pyannote quotes about half a minute per hour of audio for community-1 on a datacentre card (31 seconds per hour on hour-long files, 37 seconds per hour on five-minute files, on an H100). The Phase 1 benchmark gate replaces these with measured numbers on the service's GPU.

## The API under `/v1/`

JSON over HTTP under `/v1/`, with a bearer token on every request except the liveness check: the token is presented as `Authorization: Bearer <token>`. Async throughout, because hour-long jobs exceed any proxy timeout: submit returns at once; the Consumer polls status, fetches the result, then deletes the job. The API is versioned by path, so a breaking change gets `/v2/` rather than a surprise; the service's own version number is reported in every result and on the status endpoint.

| Method and path | What it does |
|---|---|
| `POST /v1/jobs` | Submit. Multipart body: an `audio` file part and a `request` JSON part. Returns `202` with the job id, its position, and the audio minutes ahead. |
| `GET /v1/jobs/{id}` | Status (the status body below). |
| `GET /v1/jobs/{id}/result` | The result once `state` is `done`; `409` with the status body before that; `410` after the result was deleted. |
| `DELETE /v1/jobs/{id}` | Cancel a queued or running job, or delete a finished one (releases the result at once). |
| `GET /v1/jobs` | The caller's own jobs, newest first; every job for an admin token. |
| `GET /v1/models` | The allow-list, with `cached` and `loaded` flags per model. |
| `GET /v1/status` | Token-gated service status (below). |
| `GET /healthz` | Unauthenticated liveness: `200` when the API is up and the model process is alive or loading. |

A job belongs to the token that created it; any other token gets `404` for it, except an admin token.

### Submit: `POST /v1/jobs`

Request: a multipart body with two parts.

- `audio`: the audio file. Any audio ffmpeg can decode is accepted; the expected input is a prepared WAV, 16 kHz, mono, 16-bit PCM. One file is one job; a Consumer with several Sides sends several requests.
- `request`: a JSON object with the fields below. Unknown fields are refused.

| Field | Type | Allowed values | Default | Meaning |
|---|---|---|---|---|
| `task` | string | `transcribe`, `translate`, `translate_if_needed`, `diarize` | `transcribe` | What to produce. `transcribe` writes the speech in its own language. `translate` writes English, whatever the language spoken (Translation is to English only). `translate_if_needed` transcribes when the speech is English and translates otherwise (see Language detection and tasks). `diarize` (service 0.4.0) writes no words: it says who spoke when over the whole file, for a Consumer that transcribed the file in pieces and needs one set of speakers across them. It implies `diarize`, loads no Whisper model, and follows the same diarizer rules; `model` is still validated and reported. |
| `translate_if_mixed` | boolean | `true`, `false` | `false` | Applies only to `task=transcribe` with `language` empty: when detection finds a mixed file, the service runs translate instead. Consumers that leave it false see no change. |
| `language` | string | a two-letter Whisper language code, or empty | empty | Empty means detect the language once from the opening audio (three windows, below). A code switches detection off. The service never switches language mid-file. |
| `model` | string | `large-v3`, `large-v3-turbo` | `large-v3-turbo` | The allow-list. Anything else is `400`. |
| `diarize` | boolean | `true`, `false` | `false` | Separate the audio into Speakers. |
| `speakers` | empty | empty | empty | **Refused whenever given, from service 0.9.0**: `400`, `reason_class` `hint_not_supported` (with `diarize`), or `invalid` naming the missing `diarize` (without it). Until 0.9.0 this was the Speaker-count hint, `{"exactly": N}` or `{"between": [N, M]}`, which only the pyannote diarizer took. Nemotron counts the voices itself, up to eight. The field stays known so that a Consumer still sending it is told why instead of being told the field is unknown. |
| `diarizer` | string | `nemotron` | `nemotron` | Which model tells voices apart when `diarize` is true: Nemotron 3 Diarization, in the service's own `diarizer` container (Phase 5 chapter 4, ADR 0014). It is the only one from service 0.9.0. From 0.3.0 to 0.8.2 `pyannote` was a second value (and before 0.3.0 the only diarizer); it was taken out with its gated model and its token (the app's ADR 0033), and a job that sends `pyannote` is refused, `400 invalid`, with a message that says so. The field stays, so a Consumer that sends `nemotron` changes nothing. |
| `recogniser` | string | `whisper`, `qwen3-asr`, `cohere-transcribe` | `whisper` | Which model writes the words (Phase 1 chapter 7, ADR 0025; from service 0.8.0). `whisper` is everything in this document as written. `qwen3-asr` runs Qwen3-ASR-1.7B and its forced aligner in the service's own `recogniser` container (below): the service cuts the ASR audio into pieces of about 45 seconds at the quietest point near each target, sends each with the prompt rule's text as the model's context, takes the aligner's time for every word, builds the segments from the words (a pause of 0.7 s, a sentence end, a change of language between pieces, 15 seconds or 40 words), gives a word the aligner left with no length a span of up to 0.3 s, diarizes as under Whisper and splits a segment where the speaker changes. Each piece keeps its own language, detected by the model unless `language` names one. Refused under `qwen3-asr`, `400`: `task=translate` and `task=translate_if_needed` and `translate_if_mixed=true` (`reason_class` `recogniser_cannot_translate`: the model writes the speech in its own language and never English, whatever the language turns out to be; a Consumer that wants English asks for `transcribe` and translates the words afterwards, the app's ADR 0026), and `fit_words_over_whole` (no reason class: the fitting is Whisper's path). `503 recogniser_unavailable` when the container does not answer at submit; the Fast lane's copy names no container and refuses every such job. `model` is validated and reported as under Whisper and not used. `cohere-transcribe` (service 0.13.0) runs Cohere Transcribe 2.0 in the service's own `cohere` container (below, and the section "From service 0.13.0" under the result): the same pieces, each read plainly and read once more only if it looped, the model's own word times, no catch and no Second reading. The same refusals as under `qwen3-asr`, with the same reason class, and one more: a `language` outside the model's fourteen (`ar de el en es fr it ja ko nl pl pt vi zh`) is `400` with no reason class, and a Consumer that knows the language sends such a job with `recogniser=whisper`. With `language` left out the service finds it, and a job whose language turns out to be outside the fourteen is written by Whisper and says so in `settings_used`. `model` then names the Whisper model that detection, and such a job, uses. |
| `vocabulary` | list of strings | up to 200 terms | empty | Names and terms to improve recognition. Built into the prompt (below). |
| `context` | string | one line, up to 500 characters | empty | One line in the style of the speech, for example `Interview of a witness by an investigator about a robbery`. Built into the prompt first. |
| `return_speaker_embeddings` | boolean | `false` | `false` | **`true` is refused from service 0.9.0**: `400`, `reason_class` `embeddings_not_supported` (with `diarize`), or `invalid` naming the missing `diarize`. The vectors were the pyannote diarizer's, and Nemotron returns none. Voices are compared through `POST /v1/voices` instead (ADR 0021). `false`, or the field left out, is accepted as before. |
| `priority` | whole number | 0 to 100 | 0 | Where the job goes in the line: a higher number runs before a lower one, and equal numbers run in arrival order. Added in service 0.2.0 for the app's Live recordings, which ask 100 so a meeting that has just ended is transcribed before the batches waiting. `position` and `audio_minutes_ahead` count what will run before this job under the rule. |
| `client_reference` | string | any | none (optional) | The Consumer's own id for this request, used for duplicate protection. The app sends the Run id. |
| `fit_words_over_whole` | boolean | `true`, `false` | `false` | Service 0.7.0 (the app's ADR 0023). Before the word fitting runs, every segment's text is joined into one segment spanning the whole file, so the fitter may place every word anywhere in it and skips sound that has no words. For a Consumer re-reading a short window to place its words: Whisper stamps the words it writes at the start of what it was given when the file opens with speech it does not write down, and the fitting is otherwise confined to that stamp. Refused (`400`) over 60 seconds of audio and with `task=diarize`. Changes nothing when alignment does not run (translate, no alignment model). Reported back in `settings_used`. |
| `second_reading` | boolean | `true`, `false` | `false` | Service 0.11.0 (the app's Phase 1 chapter 7, "Second reading"). Under `recogniser=qwen3-asr` only: after the first reading, each thin piece is read again in three cuts, and the cuts' words take the place of the piece's first reading only where the Whisper model `large-v3` has at least half of them in the same order (the result section below has the rule and the counts it reports). Refused, `400` with no reason class, with `recogniser=whisper` or `task=diarize`: neither has pieces to read again. Left out or `false`, a job is read once, exactly as under 0.10.0. Refused under `cohere-transcribe` too (0.13.0). |
| `side_levels` | boolean | `true`, `false` | `false` | Service 0.13.0. Under `recogniser=cohere-transcribe` only: the result carries `levels`, how loud the prepared audio is in every tenth of a second, for a Consumer that holds both Sides of a call and must say which heard a line louder (the app's Phase 1 chapter 7, "A call with two Sides"). Refused, `400` with no reason class, under any other recogniser and with `task=diarize`. |

**A `speakers` hint without `diarize` is refused**, `400` with a `reason_class`, not ignored (settled 2026-09-03; the two sources disagreed and the refusal was chosen). A Consumer that sends a Speaker-count hint without asking for Diarization has a bug, and silently dropping the hint hides it until someone wonders why the result has no Speakers. From service 0.9.0 a hint with `diarize` is refused too (`hint_not_supported`): no diarizer takes one.

**The prompt rule.** The service builds Whisper's prompt itself: the `context` line first, then the Vocabulary as one sentence:

```
Names and terms: a, b, c.
```

The model's previous-text slot holds 223 tokens, and WhisperX applies the same prompt to every 30-second chunk, so the prompt is kept short by design: the service encodes the prompt, and when it exceeds 200 tokens it drops Vocabulary terms from the end of the list until it fits, then reports `vocabulary_terms_used` and `prompt_tokens` in the result. The Vocabulary sentence follows the `context` line after a single space, and a context line that does not already end a sentence gains a full stop so the two do not run together; the count is the model's own tokenizer's. The prompt goes in as `initial_prompt`, set on every job: a job with no `context` and no Vocabulary runs with no prompt, never the last job's (service 0.7.1). `hotwords` and `prefix` are not used, because they share the same slot and `prefix` would silence the hotwords. `suppress_numerals` is off, so amounts and dates come out as digits.

Facts behind the rule, from the WhisperX service research file: WhisperX's batched pipeline encodes `initial_prompt` as the previous-text tokens and repeats the same prompt for every chunk in the batch, not only the first; each of the `hotwords`, previous-text, and `prefix` slots is capped at 223 tokens separately; the generation length limit is 448 tokens, prompt included, and WhisperX passes it with no prompt-length check, so the 200-token cap keeps the prompt well inside it.

**Validation at submit** (fast failure, `400` with a `reason_class` unless another code is named):

- unknown fields;
- a `model` outside the allow-list;
- `speakers` without `diarize` (see the rule above the Validation list);
- `between` with N greater than M;
- a `context` over 500 characters;
- more than 200 Vocabulary terms;
- a diarize request when the diarization model is not in the cache: `model_unavailable`. A diarize request never waits until after transcription to discover the model is missing;
- an upload with no decodable audio stream: `bad_input`, found by an ffprobe of the uploaded file;
- audio over the length limit: `too_long`, measured by ffprobe at submit;
- a body over the size limit: `413`, `too_large`.

Response: `202` with the job's `id`, `position`, and `audio_minutes_ahead`. A duplicate (a `client_reference` matching a queued or running job of the same Consumer) returns `200` with that job's status body instead.

### Poll: `GET /v1/jobs/{id}`

The status body:

| Field | Content |
|---|---|
| `id`, `client_reference`, `consumer` | The job's identity; `consumer` is the token's name. |
| `state` | `queued`, `running`, `done`, `failed`, `cancelled`. |
| `stage` | While running: `loading model`, `transcribing`, `aligning`, `diarizing`, `finishing`. |
| `percent` | Present only while `transcribing`. WhisperX's progress callback reports per voice-activity chunk (each at most 30 seconds), and results arrive in bursts as each batch finishes, so the number moves in steps of one batch. The total is known before generation starts because voice-activity detection runs first. Language detection and model load report nothing. |
| `position`, `audio_minutes_ahead` | Jobs ahead of this one (the running job counts as one) and their audio minutes, across every Consumer. |
| `created`, `started`, `finished` | Timestamps (UTC). |
| `attempt` | 1, or 2 after the one automatic retry. |
| `failure` | When failed: `reason_class` and a short safe message (never file names or text). |

The app renders `stage` as the plain-word Step a user reads (loading the model, transcribing, aligning words, separating speakers, finishing); the service's values are the ones above.

### Fetch: `GET /v1/jobs/{id}/result`

`200` with the result body once `state` is `done`; `409` with the status body before that; `410` after the result was deleted (by the Consumer, or by the 24-hour rule).

| Part | Content |
|---|---|
| `audio` | `duration_seconds`, `sample_rate`, `channels`, as received. |
| `language` | `requested` (the code given, or empty), `detected` and `probability` (the winner of detection), `windows` (one entry per detection window: `offset_seconds`, `language`, `probability`), `combined` (a figure per language: the mean of the probabilities of the windows that heard it, counting a window that heard something else as zero, so it stays between 0 and 1 whether a Run got one window or three), and `mixed` (`true` or `false`). |
| `word_timestamps` | An object: `present` (`true` or `false`) and `reason`, which is empty when they are present and otherwise one of: `translation` (alignment is disabled whenever the service ran translate, including when it chose to) or `no_alignment_model` (a language WhisperX cannot align, or whose model could not be fetched). |
| `segments` | Ordered: `start`, `end`, `text`, `speaker` (present when diarized), `words`. |
| `words` (inside each segment) | `word`, `start`, `end`, `score`, `speaker`; a word the aligner could not place carries only `word`. |
| `speakers` | An object: `labels`, the labels found in the engine's own form (`speaker_0` and on; `SPEAKER_00` and on in results pyannote made, until service 0.9.0). Until 0.9.0 a job that asked for embeddings under pyannote also had `embeddings` (one list of floats per label) and `embedding_dimension` here; no result carries them now. Labels are per job; the app renames them before anyone sees them, and prefixes them with the Side for a multi-Side Recording. |
| `settings_used` | `task` (as requested), `task_run` (`transcribe` or `translate`, what the service actually ran), `task_reason` (`requested`, `english_detected`, `mixed_detected`), `language`, `model` and its revision, `compute_type` (`float16`), `batch_size`, `vad` (`method`, `onset`, `offset`, `chunk_seconds`), `diarize` and the hint as applied, `vocabulary_terms_given`, `vocabulary_terms_used`, `context_given`, `prompt_tokens`, `return_speaker_embeddings`. |
| `service` | `version`, `api_version`, and the pins (whisperx, faster-whisper, ctranslate2, torch, pyannote.audio (the package, which WhisperX's voice-activity detection is built on); until 0.9.0 the pyannote diarization model's revision; from 0.3.0 also the diarizer container's NeMo commit and the Nemotron revision). |

From service 0.3.0 `settings_used` also carries `diarizer` (`nemotron`; `pyannote` too in results from before 0.9.0) and `diarizer_version` (the model's revision), `speakers` (always empty from 0.9.0) and `return_speaker_embeddings` (always `false` from 0.9.0) are still echoed, so the shape is the one every result has had; and under `nemotron` the `speakers.labels` are `speaker_0`, `speaker_1` and on, in the model's order of arrival; the Consumer renames both forms alike. `timings_seconds.diarize` covers the call to the diarizer container.

From service 0.4.0 a `task=diarize` job's result has the same parts with `segments` empty, `word_timestamps` `{present: false, reason: "diarize_only"}`, `language` with nothing detected, `settings_used.task_run` `diarize`, and under `speakers`, beside `labels`, the `turns`: an ordered list of `start`, `end` and `speaker`, one entry per stretch of speech, in the diarizer's own labels. `timings_seconds` has zero for `load`, `transcribe` and `align`.

From service 0.8.0 a job under `recogniser=qwen3-asr` has the same parts, with: `language` on every segment (the code of the piece it came from) and, under `language`, `pieces` (one entry per piece: `offset_seconds`, `seconds`, `language`) beside `windows`, which is empty, since no Whisper detection ran; `detected` the language with the most seconds, `probability` its share of them, `mixed` when a second language holds at least ten seconds and a tenth of the file; `word_timestamps` present; `settings_used.model` `qwen3-asr-1.7b` with `model_revision` its pinned revision and `model_note` naming the Whisper model the request carried, `recogniser` `qwen3-asr`, `recogniser_version` and `aligner_version` (the two pinned revisions), `attention`, `piece_seconds` (45), `pieces` (how many), `words_unlengthed` (the words given a span), `speakers_filled` (from 0.8.1: the segments none of whose words fell inside a diarizer span, each given the speaker of its nearest neighbour in time, the previous one when the gaps are equal; a file with no speaker anywhere is left as it is), `compute_type` `bfloat16`, no `batch_size` and no `vad`; `service.recogniser` the container's package versions (qwen-asr, transformers, torch, flash-attn). `timings_seconds.transcribe` covers every piece, aligner included, and `align` is zero. Under `whisper`, `settings_used.recogniser` reads `whisper` from 0.8.0 and nothing else moves.

From service 0.10.0 a job under `recogniser=qwen3-asr` carries the **Doubtful words** catch (the app's Phase 1 chapter 7; the counts behind it are in `docs/research/doubtful-words.md`). Over music or steady noise the recogniser writes a run of words again and again with nothing between, and writes words the aligner gives no length. The service counts first: `settings_used.repeat_share` is the share of the job's words that are a repeat's second and later writings (0 to 1, four places), where a repeat is a run written back to back inside one piece, compared without case or punctuation: one word six times or more, two words four times or more, three to twelve words three times or more. It is on every such job. `settings_used.repeats_caught` is `true` only when that share is over 0.25 and those later writings number at least 100 words (so that a clip of a few seconds in which one thing really is said six times over is left alone), both fixed figures and not request fields. **When it is `false` the result is exactly what 0.9.0 returned**: no word left out, no segment cut differently, no `doubt` anywhere, and `repeats_shown_once`, `words_left_out` and `pieces_unclear` all 0. When it is `true`: each repeat keeps its first writing, as a segment of its own that is never cut inside, and its other writings are left out of `segments` (`repeats_shown_once` the repeats, `words_left_out` the words that went with them); and a piece holding at least ten words, of which at least half the aligner gave no length, is unclear audio (`pieces_unclear` how many), none of whose words is left out and none of whose segments runs into another piece. A marked segment has `doubt`, an object: `repeated` (how many times the segment's words were written, on the one kept), `unclear` (`true`, on every segment of an unclear piece), either or both, and `piece` (the index of the piece the segment came from, counted from 0, as in `language.pieces`). A segment split where the speaker changes keeps its `doubt` on each part. No other segment has the key. Under `whisper`, and for `task=diarize`, nothing moves and none of the five keys is present. A Consumer that ignores all of it loses nothing but the marks. **From service 0.12.0 one repeat is kept once on any such job, whatever its share**: a repeat written at least 10 times in a piece written at 6 words a second or more. From 0.12.1 the pace is the piece's own, the words written for the piece over the seconds of audio it holds, and a piece under 20 seconds is never judged; 0.12.0 took the pace from the repeat's first and last word times, which on a stuck piece the aligner spreads far past the end of the piece, so that it acted on almost nothing. The three figures are fixed and are not request fields. Such a repeat keeps its first writing as a segment of its own with `doubt.repeated`, exactly as on a job where `repeats_caught` is `true`, and its other writings are left out. `settings_used.repeats_faster_than_speech` says how many repeats went this way (0 on a job where `repeats_caught` is `true`, since there every repeat goes under the first rule, and 0 on a job with none), and from 0.12.1 `settings_used.repeats_ten_or_more` says how many repeats of at least 10 writings the job held, whether or not any was left out; `repeats_shown_once` and `words_left_out` count them. `repeats_caught` keeps its meaning, the whole job over the quarter, so from 0.12.0 a job where it is `false` is exactly what 0.9.0 returned only where `repeats_faster_than_speech` is also 0; on such a job no piece is unclear audio and `pieces_unclear` is 0. Where the job asks for a Second reading, a piece's words are counted as this catch would leave them, so a piece whose repeat is shown once can be thin. (From its v1.299.0 the app draws nothing from `doubt.unclear`: it says a whole Recording's audio is not clear from `repeats_caught`, and from `settings_used.words_unlengthed` against the words returned, by a rule of its own in its Phase 1 chapter 7. The service still sends every key and nothing in this contract moves.)
| `timings_seconds` | `queued`, `load`, `transcribe`, `align`, `diarize`, `total`. |
| `gpu` | `uuid`, `name`. |

From service 0.11.0 a job under `recogniser=qwen3-asr` that sends `second_reading: true` is given a **Second reading** (the app's Phase 1 chapter 7; the counts behind it are in `docs/research/second-reading.md`). On a long piece the recogniser sometimes stops writing while people are still speaking, and reads the same sound in full in shorter cuts. After every piece has been read once the service looks for each thin piece: at least 20 seconds long, with at least 15 seconds of sound above the file's own background (each 20 ms against the tenth and ninety-fifth parts of the file's levels: louder than the quiet by 6 dB or by two fifths of the way to the loud, whichever is more; loudness, not speech), and fewer words than seconds of that sound, the words counted as the Doubtful words catch would leave them. Each is read again by the recogniser container in three cuts, made at the quietest point within 2 seconds of each target, a last cut under 5 seconds joined to the one before, with the job's own context. Where the cuts wrote at least 10 words more than the first reading kept, Whisper `large-v3` (the job's own `model` on a copy of the service that does not hold it) is loaded, reads the piece once in the job's language with the job's vocabulary and context, and the cuts' words take the place of the piece's first reading only where Whisper has at least half of them in the same order, compared without case or punctuation. Every other piece keeps its first reading, word for word. Whisper is let go again before the diarizer runs. The Doubtful words catch then runs over the words as they stand, and the segments are built as ever; no segment is marked, and every word in the result is the recogniser's own. `settings_used` says what was done: `second_reading` (`true`; `false` on every job that did not ask, which carries none of the rest), `pieces_thin`, `pieces_read_again`, `pieces_checked` (those Whisper read), `pieces_recovered` (those whose words were replaced), `words_recovered` (the words that added, summed), `second_reading_stopped` (`true` when a reading failed: the Second reading ends there, the pieces already recovered stay, every other keeps its first reading, the job goes on and the journal has the fault), `second_reading_model` and `second_reading_model_revision` (the Whisper model that checked, `null` where no piece was worth checking and none was loaded) and `second_reading_seconds`. `timings_seconds.transcribe` includes it, and the `transcribing` stage's percentage runs to 90 on the first reading and to 100 on the second. The seven figures are fixed and are not request fields. Under `whisper`, and for `task=diarize`, the field is refused and nothing moves.

From service 0.13.0 a job under `recogniser=cohere-transcribe` has the same parts as one under `qwen3-asr`, made differently (the app's Phase 1 chapter 7, "Cohere Transcribe writes uploads", ADR 0035; the counts are in `docs/research/cohere-as-the-writer-stage-0.md`). **The language:** the model does not say what it heard. From service 0.13.1 no Whisper model is loaded for such a job and nothing is detected before the model reads (0.13.0 ran the three-window detection where no `language` was sent, and handed the job to Whisper where the winner was outside the fourteen; both are gone). With `language` sent, the model is told it; without, it is told nothing. Where `language` is empty, `en` or `es`, each segment's `language` is the service's own count of its small words (two or more of one language's and not a tie; a segment of four words or fewer on one, with none of the other's; a segment with none takes the one before it, the first segments the one after, and where none says anything every segment carries the language sent, or `en`). With any other `language` every segment carries it. `language.mixed` and the shares are summed from the segments' own seconds; `language.detected` is the language sent, or without one the most spoken. **The reading:** a piece under half a second is not sent. Each piece is read plainly; where that reading holds a run of one to twelve words written back to back ten times or more, the piece is read once more with the decoding setting that forbids a run of eight word-parts from being written twice, and the second reading stands. The words carry the model's own times, so no word is without a length. The segments are built as under `qwen3-asr` with one figure changed: a sentence end starts a new segment only once the segment holds twelve words. **Nothing is caught:** no `doubt` on any segment, no word left out, and none of the keys of the two paragraphs above. `settings_used` carries `recogniser: "cohere-transcribe"`, `model: "cohere-transcribe-2.0"`, `model_revision` and `recogniser_version` (the pinned revision), `language_told` (the code the model was told, or null), `language_found_by` (`request` or, from 0.13.1, `small_words`; `whisper_windows` and the key `language_detect_seconds` were 0.13.0's alone), `line_languages` (`one` or `small_words`), `pieces`, `piece_seconds`, `sentence_least_words` (12), `pieces_read_again`, `repeats_ten_or_more` (counted on the reading that was kept), `words_written`, `words_unsure` and `pieces_unsure` (a piece whose **Sureness**, the mean log-likelihood of the word-parts the model wrote, is under `unsure_below`, -0.3), `sureness_mean`, `repeat_share` as under `qwen3-asr`, `repeats_caught: false`, `second_reading: false`, `words_unlengthed: 0`, `words_untimed` and `pieces_untimed` (a piece whose times could not be read, its words spread evenly; none in the trial), `vocabulary_terms_given` and `vocabulary_terms_used: 0` (the model takes no vocabulary and no context; both are accepted and not used), and `prompt_tokens: 0`. None of these acts on anything in the service. `service.cohere` carries the container's package versions. With `side_levels: true` the result has one more top-level part, `levels`: `{"step_seconds": 0.1, "db": [...]}`, the mean square of each tenth of a second of the prepared audio in decibels to one decimal place, with silence at -120.


Word timestamps are required in the result whenever the task run is not translation, because the app's viewer underlines the current word during playback. Word scores are available to the app. Timestamps are rounded to three decimals by WhisperX.

### Delete or cancel: `DELETE /v1/jobs/{id}`

- A queued job is simply removed from the line; it ends `cancelled`.
- A running job is stopped by killing the model process (see Cancel and the supervised model process); it ends `cancelled` and the GPU is free within seconds.
- A finished job (`done`, `failed`, or `cancelled`) is deleted, and its result is released at once.

A regular token can cancel or delete only its own jobs; an admin token can cancel any job.

### List: `GET /v1/jobs`

The caller's own jobs, newest first, each as a status body: every job that is still queued or running, whatever their number, and the 200 newest that have ended (since v1.134.0; before it the whole list was cut at 200, and a long line lost its oldest queued jobs from the answer). The app's worker calls this every few seconds and gets every Run of its own in one call; a Run it does not find in the list is asked for by its id (`GET /v1/jobs/{id}`) before it is taken for lost. For an admin token: every job (ids, Consumer names, stages, timings, never content).

### Models: `GET /v1/models`

The allow-list (`large-v3`, `large-v3-turbo`), with `cached` (the files are in the model folder) and `loaded` (held by the model process now) flags per model.

### Status: `GET /v1/status` (token-gated)

| Field | Content |
|---|---|
| `model_loaded` | The model the model process holds, and its revision. |
| `gpu` | `uuid`, `name`, `vram_used_gb`, `vram_free_gb`, reported at all times. |
| `queue` | `length`, `audio_minutes`. |
| `current_job` | `id`, `consumer`, `stage`. For a regular token whose own job is not the one running, `id` and `consumer` are empty and `stage` stands: that something is running, and how far along it is, is what a Consumer needs to judge its own wait; whose job it is, is not. |
| `speed` | Audio minutes per wall-clock minute, per model, Diarization on and off (the rolling average of the last ten completed jobs). |
| `versions` | service, API, pins. |
| `uptime_seconds` | |
| `last_failure` | `reason_class`, `time`. |
| `recognisers` | From 0.8.0: `whisper` (always true) and `qwen3-asr`, whether the recogniser container answers now. From 0.13.0 also `cohere-transcribe`, whether the `cohere` container does. |
| `tokens` | Name and last-used time per token; the token values never. |

Other Consumers' job ids are never shown here, only counts.

### Liveness: `GET /healthz`

Unauthenticated. Answers `200 ok` when the API is up and the model process is alive or loading. The Compose healthcheck and any future proxy use it; the app's Upload page calls it when it opens and when Submit is pressed.

### Job states

| State | Meaning | What happens next |
|---|---|---|
| `queued` | In the line; `position` and `audio_minutes_ahead` say where. | Its turn makes it `running`; a delete makes it `cancelled`. |
| `running` | The model process holds it; `stage` and, while transcribing, `percent` say how far. | Completion makes it `done`; a failure makes it `failed`; a delete or an admin cancel makes it `cancelled`; a service stop puts it back at the head of the line as `queued` once, and a second interruption makes it `failed` with `service_restarted`. |
| `done` | The result is ready to fetch. | The Consumer fetches and deletes it. If nobody deletes it, the result is removed after 24 hours (the state stays `done`, and a fetch answers `410`) and the row after 30 days. |
| `failed` | `failure.reason_class` says why. | A delete removes it; otherwise the row goes after 30 days. |
| `cancelled` | Deleted by its Consumer or an admin token while queued or running. | A delete removes it; otherwise the row goes after 30 days. |

### Error responses

Request-time refusals are plain HTTP:

| Code | When |
|---|---|
| `400` | An invalid field, or a submit-time reason class (`bad_input`, `too_long`, `model_unavailable`), with a `reason_class` in the body. |
| `401` | A missing or unknown token. |
| `404` | A job that is not the caller's (an admin token excepted), or does not exist. |
| `409` | A result that is not ready; the body is the status body. |
| `410` | A result already deleted. |
| `413` | A body over the size limit; `reason_class` is `too_large`. |

## Failure reason classes

The nine classes. A failed job carries one in `failure.reason_class`; a refused submission carries one in its `400` or `413` body. The app records the service's class in its audit log as the Job's Reason class, so the classes are fixed words, never free text.

| Class | When | Retried |
|---|---|---|
| `bad_input` | No decodable audio (at submit, or a decode failure mid-job). | no |
| `too_large` | Body over the size limit (submit). | no |
| `too_long` | Audio over the length limit (submit). | no |
| `model_unavailable` | The model is not cached and cannot be fetched, or, until service 0.9.0, the licence gate refused it (submit, for the ASR models; no model is gated from 0.9.0). A missing alignment model whose fetch failed mid-job is not a failure but the `no_alignment_model` flag. | no |
| `gpu_error` | CUDA fault or out-of-memory. | once, after a model process reload |
| `timeout` | Past the job time limit. | no |
| `cancelled` | Deleted by its Consumer or an admin token. | no |
| `service_restarted` | Interrupted by a service restart twice. | no |
| `internal` | Anything else, with the details in the journal. | no |
| `recogniser_cannot_translate` | From 0.8.0: `task=translate`, `translate_if_needed` or `translate_if_mixed` with `recogniser=qwen3-asr` or, from 0.13.0, `cohere-transcribe` (submit). | no |
| `recogniser_unavailable` | From 0.8.0: the recogniser container does not answer, at submit (`503`) or during a job under `qwen3-asr` (the job fails with this class). From 0.13.0 the same for the `cohere` container and a job under `cohere-transcribe`. | no |

Once the model cache is filled the service runs offline, so a withdrawn licence acceptance shows up only as a failing `pull`, never as a failing job; `model_unavailable` kept its licence-gate meaning for a model that was never pulled. From service 0.9.0 no model the service uses is behind a gate, so there is no acceptance to withdraw.

## Cancel and the supervised model process

Nothing in WhisperX, faster-whisper, or CTranslate2 can interrupt a running batch. The facts, from the WhisperX service research file: CTranslate2's Whisper `generate` has no callback and no stop flag, and its asynchronous form offers only `done()` and `result()`; faster-whisper's generator stops later batches when abandoned but the in-flight call still completes; WhisperX's `transcribe` is eager and exposes no flag. An exception raised inside the per-chunk progress callback would propagate out, but that is language semantics, not a documented feature, and the current batch (up to `batch_size` chunks of 30 seconds) finishes first. The hard stop is to kill the process.

So the service is two processes:

- the **API**, FastAPI on uvicorn, which holds the line, the SQLite database, the tokens, and the status surface;
- one supervised **model process**, which holds the loaded model and runs one job at a time.

Cancelling a running job kills the model process; the GPU is free within seconds, the job ends `cancelled`, and the next job sees `loading model` while the supervisor starts a fresh process. A queued job is simply removed. The same kill-and-reload path handles a timeout and a GPU fault, and it isolates the API from the Blackwell memory fault the driver's release notes list (a sporadic illegal memory access from `cuTensorMapEncodeTiled` for backing allocations under 128 KB). Retry: a job that fails with a CUDA fault or out-of-memory is run once more after the reload before it is reported as `gpu_error`; nothing else is retried. A cancel therefore costs the next job a model reload (well under a minute).

## Language detection and tasks

**Detection.** When `language` is empty the service detects the language once, before transcription, and never switches language mid-file. It samples **three 30-second windows**: the start, one third in, and two thirds in. A file under 90 seconds gets as many non-overlapping windows as fit, at least one. Each window reports a language and a probability. The service asks the model for the probability directly, because WhisperX's own detect call runs on the first 30 seconds only and returns just the code (it logs the probability and does not return it); CTranslate2's `detect_language` returns pairs of language and probability ordered from best to worst.

- A file is **mixed** when at least two windows report different languages, each with a probability of 0.5 or more.
- Otherwise the language with the highest combined probability is the detected language. `detected` and `probability` in the result describe that winner; `windows`, `combined`, and `mixed` carry the rest.
- Under translate with `language` empty, the service passes Whisper the non-English language with the highest combined probability. English speech passes through untranslated under the translate task anyway.
- Detection is best effort: an interpreted interview where every window holds both languages may still come out as one language.

When `language` holds a code there is no detection, so the mixed rule cannot fire, and the Consumer gets exactly the language it asked for.

**What each task does.**

| `task` | `language` | What the service runs | `task_run` | `task_reason` |
|---|---|---|---|---|
| `transcribe` | a code | Transcribe in that language. No detection. | `transcribe` | `requested` |
| `transcribe` | empty | Detect, then transcribe in the detected language. When the file is mixed and `translate_if_mixed` is `true`, translate the whole file to English instead. When mixed and the flag is `false`, transcribe in the winning language. | `transcribe`, or `translate` under the mixed rule | `requested`, or `mixed_detected` |
| `translate` | a code | Translate to English from that language. No detection. | `translate` | `requested` |
| `translate` | empty | Detect, then translate to English, telling Whisper the non-English language with the highest combined probability. | `translate` | `requested` |
| `translate_if_needed` | `en` | Transcribe. No detection. | `transcribe` | `requested` |
| `translate_if_needed` | any other code | Translate. No detection. | `translate` | `requested` |
| `translate_if_needed` | empty | Detect, then transcribe when the detected language is English and translate otherwise. A mixed Run is translated whatever its winning language, without consulting `translate_if_mixed`, which belongs to the plain transcribe task: the point of this task is English out, and the English part of a mixed Run passes through translate untouched. | `transcribe` or `translate` | `english_detected` when it transcribed, `mixed_detected` for a mixed Run, `requested` otherwise |

`word_timestamps.reason` is `translation` whenever the service ran translate, including when it chose to.

## Alignment

After transcription, WhisperX aligns the text to the audio with a per-language alignment model to produce word timestamps; Diarization runs after that and assigns Speakers to Segments and to timed words.

| Task run and language | Alignment | `word_timestamps` |
|---|---|---|
| translate (requested or chosen) | Disabled: WhisperX hard-codes `no_align = True` for `task=translate` ("translation cannot be aligned"). Diarization still runs, and Speakers are assigned per Segment only. | `false`, reason `translation` |
| transcribe, a language with an alignment model in the cache | Runs. | `true` |
| transcribe, a language WhisperX can align whose model is not cached | One fetch attempt is made for it; if the network refuses, the job completes with Segment timing only and never fails. | `true` if fetched, otherwise `false`, reason `no_alignment_model` |
| transcribe, a language WhisperX cannot align | No alignment. | `false`, reason `no_alignment_model` |

Which languages have alignment models, from the pinned stack research file: torchaudio bundles for English, Spanish, French, German, and Italian (fetched from `download.pytorch.org` into `TORCH_HOME`), and HuggingFace wav2vec2 models for 36 other languages (ja, zh, nl, uk, pt, ar, cs, ru, pl, hu, fi, fa, el, tr, da, he, vi, ko, ur, te, hi, ca, ml, no, nn, sk, sl, hr, ro, eu, gl, ka, lv, tl, sv, id); anything else has no default alignment model. The `pull` command fetches the models for the languages in `WHISPERX_ALIGN_LANGUAGES`, default `en,es`, so English and Spanish are aligned offline from the first run; any other language's model is fetched on first use when the network allows. The HuggingFace alignment models are hosted in third-party repositories that can disappear, which is why the pulled ones are pinned and cached.

**Fitted over the whole file** (`fit_words_over_whole`, service 0.7.0): the text of every segment is joined into one segment over the whole file before the alignment model runs, so a word may land anywhere in the file; meant for a file under a minute, and refused above 60 seconds, because on a long file the segments are what keep the fitting tractable. The result's segments are then the fitter's, one per file unless it splits them.

Alignment facts a Consumer should know: one alignment model is used for the whole file; characters outside its dictionary map to a wildcard and Segments with no dictionary characters are left unaligned; numerals and currency cannot be aligned, so those words carry only `word`; a word without timing gets no `speaker`.

## Voice activity

The service uses WhisperX's own voice-activity detection, which is pyannote-based; its weights ship inside the WhisperX package (no download, no licence gate). The defaults are WhisperX's: onset 0.50, offset 0.363, 30-second chunks. Silero is not used, because WhisperX fetches it at run time from an unpinned repository. The thresholds are service settings, `WHISPERX_VAD_ONSET` and `WHISPERX_VAD_OFFSET`, echoed in every result under `settings_used.vad` so a Provenance can show them. The only way the service can leave speech out is a voice-activity decision, which is why the Phase 1 benchmark gate's dropped-speech check on the jail-call files exists; it may lower the thresholds, and any change is recorded in the settings.

From the pinned stack research file, the levers that actually reach the engine: voice-activity gating (WhisperX's README says it reduces hallucination), `suppress_numerals`, `initial_prompt` and `hotwords`, `no_repeat_ngram_size`, `repetition_penalty`, and the onset and offset thresholds. faster-whisper's temperature fallback, compression-ratio, log-probability, no-speech and hallucination-silence thresholds, and `condition_on_previous_text` are declared by WhisperX but never passed to CTranslate2. Hallucination on silent audio and boundary drift between the ASR and Diarization voice-activity passes are open WhisperX issues.

## Tokens

A tokens file, mounted read-only into the service, one Consumer per line: a name, the token (64 hexadecimal characters), and an optional `admin` mark.

```
# name          token                                                              role
transcribe      0f3c...64 hex characters...a91e
it              7b2d...64 hex characters...c04f                                    admin
```

- The service reloads the file when it changes; no restart.
- The command `make-token <name>` generates a token and prints the line for the tokens file. It does not write the file itself: the file reaches the container as a read-only secret, and a running service has no business adding Consumers to itself. On a full installation `./transcribe make-token` generates the line and puts it in the file in one step. For the app's own token the install does this in the same step as the app's other secrets and hands the token to the app (the app reads it from the secret file its `.env` names as `WHISPERX_TOKEN_FILE`; see the Architecture and deployment chapter of the Phase 1 specification). The file lives at `whisperx-service/secrets/tokens` under the Install home and is never committed.
- A token is presented as `Authorization: Bearer <token>` on every request except `/healthz`. Tokens are compared in constant time and never logged. The last-used time per token is kept in the service database and shown on the status endpoint.
- A **regular token** sees and cancels only its own jobs. The app holds a regular token.
- An **admin token** lists every job (ids, Consumer names, stages, timings, never content) and can cancel any of them, so IT can clear a wedged line from a terminal without touching containers.
- Job ownership follows the token: any other regular token gets `404` for a job it did not create.

## Limits and retention

All settings are in the service's environment file, `whisperx-service/.env`. The ceilings sit above the app's own limits so other Consumers are not bound by app policy.

| Setting | Default | Effect |
|---|---|---|
| `WHISPERX_MAX_UPLOAD_GB` | 2 | Largest request body (a 16 kHz mono WAV of over 17 hours). Over it: `413`, `too_large`. |
| `WHISPERX_MAX_AUDIO_HOURS` | 8 | Longest audio, measured by ffprobe at submit. Over it: `400`, `too_long`. |
| `WHISPERX_JOB_TIMEOUT_BASE_MINUTES` and `WHISPERX_JOB_TIMEOUT_PER_AUDIO_HOUR_MINUTES` | 30 and 60 | A job may run for 30 minutes plus one minute per minute of audio; past that it fails with `timeout` and the model process is restarted. |
| `WHISPERX_RESULT_HOURS` | 24 | How long an unfetched result is kept. |
| `WHISPERX_JOB_HISTORY_DAYS` | 30 | How long a job's metadata row is kept. |

**What the service keeps, and for how long.**

- The uploaded audio is deleted the moment a job finishes, fails, or is cancelled.
- The result, which holds Transcript text, is deleted when the Consumer deletes the job after fetching it, or after 24 hours, whichever comes first.
- The job's row (id, Consumer, timings, outcome, settings, reason class) stays for 30 days for troubleshooting and holds no text.
- All of it lives under the service's own state folder, `<App data folder>/whisperx/` (the database, in-flight audio, results awaiting collection).

**Backup.** Nothing of the service's state (`whisperx/`: job database, in-flight audio, results) or its model cache is backed up; its secret file (`tokens`; until service 0.9.0 also `hf_token`) rides in the app's Snapshot with the app's other secrets. After a restore the service's job ids in the dump mean nothing, so the app fails in-flight Runs rather than resuming them; the service stops and starts with the stack during a restore, and `pull` rebuilds the model cache afterwards.

## Models, the model folder, and `pull`

### The allow-list and residency

Two models: `large-v3-turbo` (the default since the Phase 1 benchmark gate) and `large-v3`. The turbo model is about twice as fast on paper and was about 40 per cent faster measured, uses about 4 GB less video memory, and still translates. The English-only distil model (`distil-whisper/distil-large-v3.5-ct2`) is excluded because it cannot translate. Each job names its model; the model process keeps the last-used model loaded and swaps when a job asks for the other (one reload, well under a minute); nothing unloads when idle. The default for the app's own requests is an admin-panel setting (see the admin settings catalogue); the service's default serves other Consumers.

Compute type `float16` only: CTranslate2 disables INT8 on this GPU generation. The batch size is a service setting, `WHISPERX_BATCH_SIZE`, default 16, and must always be set explicitly, because WhisperX falls back to a batch of one when it is omitted (the library resolves a missing batch size to 1; the command line's default is 8 and the README's example is 16). Memory scales with the batch size times 30 seconds of audio, because every batch item is one voice-activity chunk padded to a full 30-second window whatever its real length; the one measured pair in the research is large-v2 at float16, 4525 MB unbatched against 6090 MB at a batch of 8.

Model quality figures from the research, for the benchmark gate to test: large-v3 has 1550M parameters, 10 to 20 percent fewer errors than v2, Open ASR WER 7.44 and RTFx 145.51; large-v3-turbo has 809M parameters and 4 decoder layers, WER 7.83 and RTFx 200.19, and supports translate. The weights are small against the card: large-v3 3.09 GB, large-v3-turbo 1.62 GB, the diarization model 32.6 MB.

### The model folder

One mounted folder, `<App data folder>/models/whisperx/`, holds everything, addressed by the environment:

| Variable | What lands there |
|---|---|
| `HF_HOME` | The HuggingFace cache: the two ASR models, the diarizer's, the voices' and the recogniser's models, and any alignment model fetched from the hub (the hub cache is `$HF_HOME/hub`). |
| `TORCH_HOME` | The torchaudio alignment bundles for English, Spanish, French, German, and Italian, and torch hub. |
| `CUDA_CACHE_PATH`, with `CUDA_CACHE_MAXSIZE` raised to 4 GiB (4294967296, the maximum; the default is 1 GiB) | The driver's compute cache. CTranslate2's kernels for this GPU generation are compiled from PTX by the driver on first load, and the driver caches the result; keeping the cache on the mounted folder means the first-load pause is paid once per image rather than once per container start. The driver invalidates the cache after a driver upgrade, so expect one more pause then. |

The voice-activity weights need no folder: they ship inside the WhisperX package. The WhisperX service research file's example layout mounts the folder at `/models` inside the container, with `HF_HOME=/models/hf` (so the hub cache is `/models/hf/hub`), `TORCH_HOME=/models/torch`, and `CUDA_CACHE_PATH` beside them; WhisperX's own command line reuses one model folder for the ASR download root, the alignment model folder, and the Diarization cache folder alike.

### `models.yaml`

Every model is pinned to a revision in the service's `models.yaml`, and `pull` verifies what it fetched.

| Model | Repository | Licence | Pin |
|---|---|---|---|
| ASR, `large-v3` | `Systran/faster-whisper-large-v3` | MIT | the revision in `models.yaml` |
| ASR, `large-v3-turbo` | `mobiuslabsgmbh/faster-whisper-large-v3-turbo` | MIT | the revision in `models.yaml` |
| Diarization, until service 0.9.0 | `pyannote/speaker-diarization-community-1` | CC-BY-4.0, gated | **No longer listed and never fetched** (the app's ADR 0033). It was pinned at revision `3533c8cf8e369892e6b79ff1bf80f7b0286a54ee`. A copy fetched by an earlier version stays in the model folder until an admin deletes it; nothing reads it. |
| Diarizer (from 0.3.0) | `nvidia/Nemotron-3-Diarization` | OpenMDW-1.1, not gated | the revision in `models.yaml`, pinned by the build |
| Recogniser (from 0.8.0) | `Qwen/Qwen3-ASR-1.7B` and `Qwen/Qwen3-ForcedAligner-0.6B`, the `recogniser` entry's `asr` and `aligner` | Apache-2.0, not gated | the revisions in `models.yaml`, pinned by the build from the trial of 2026-10-26 |
| Cohere Transcribe (from 0.13.0) | `CohereLabs/cohere-transcribe-2.0`, the `cohere` entry, without the repository's `assets/` folder | Apache-2.0, not gated | the revision in `models.yaml`, the one the trial of 2026-12-29 ran |
| Alignment, one per language in `WHISPERX_ALIGN_LANGUAGES` | the torchaudio bundle for `en` and `es`; a HuggingFace wav2vec2 model for the other languages WhisperX supports | per model | a pin per model (see Left to the build) |

Every model in `models.yaml` is open from service 0.9.0: none is behind a licence gate, and the pull needs no HuggingFace account and no token.

### The `pull` command

```
docker compose run --rm whisperx pull
```

Run at install (before the first start), after an image update when the Release notes say the models changed, and after a restore. It fetches the two ASR models, the diarizer's, the voices', the recogniser's and Cohere Transcribe's models, and the alignment models for the languages in `WHISPERX_ALIGN_LANGUAGES` (default `en,es`), checks each against its pin in `models.yaml`, and reports. It needs `huggingface.co` and `*.hf.co` reachable, and nothing else: every model is open and no token is read (until service 0.9.0 the pull also fetched pyannote's gated diarization model when a token was stored).

### Offline after the pull

After the pull the service runs offline: `HF_HUB_OFFLINE=1` (no HTTP calls; only cached files are read, and the etag check on them is skipped), with pyannote's telemetry off (`PYANNOTE_METRICS_ENABLED=0`; pyannote 4 otherwise reports the pipeline class, file duration, and speaker-count arguments on every call; the switch stays although the pyannote pipeline is no longer run, because the package is still in the image for WhisperX's voice-activity detection). No exception since service 0.5.0: a transcribe job in a language whose alignment model was not pulled completes with Segment timing only and `no_alignment_model`, never fails and never fetches; the attempt to load is made once per language for the life of the model process and its outcome remembered. (Until 0.5.0 such a job made one fetch attempt, by repository name and without a revision, the one path on which an unpinned file could reach the service.) The sentence-splitting table the aligner reads (nltk's `punkt_tab`) is fetched at image build into the image under `NLTK_DATA`, never at run time.

Every pinned model is loaded from the folder its revision was fetched into, and never by repository name (the two ASR models since service 0.5.0; the diarization model from the start). Fetching one exact revision leaves the cache with no note of where a branch points, so a lookup by name cannot be answered from the cache and reaches for the network; naming the folder keeps the service offline and makes the pin bind when a job runs as well as when the model was fetched.

### No HuggingFace token (from service 0.9.0)

The service reads no HuggingFace token and needs no HuggingFace account. Every model it fetches is open.

Until service 0.9.0 one model was not: `pyannote/speaker-diarization-community-1`, the pyannote diarizer's, free (CC-BY-4.0) but behind a gate that needed a user account's acceptance of its conditions and a token belonging to that account. The token was a secret of the service, read from the file named by `HF_TOKEN_FILE` (`whisperx-service/secrets/hf_token`), and `./transcribe install` asked for it. From service 0.3.0 it was optional, because Nemotron became the default diarizer; from the app's v1.272.0 the install no longer asked; and in service 0.9.0 the pyannote diarizer was taken out, with the model, the secret and the key (the app's ADR 0033).

**An office that gave a token before.** The file `whisperx-service/secrets/hf_token`, the line `HF_TOKEN_FILE=` in the service's `.env`, and the model's copy in the model folder (`models--pyannote--speaker-diarization-community-1` under `hf/hub`) are left where they are by an upgrade and are read by nothing. An admin may delete all three, and may then delete the token at HuggingFace. The app's release notes for v1.273.0 give the commands.

## Egress

**Egress.** At install and upgrade only (the pull): `huggingface.co` and its download hosts as `*.hf.co`. HuggingFace routes large-file downloads through regional hosts under `hf.co` that it changes without notice (a model's weight was served from `us.aws.cdn.hf.co` on the day this was tested, which was none of the three hosts documented until then, though all three resolved), so an office that filters egress allows the wildcard, never a list of names. At image build: GitHub's raw file host, for the nltk table. At run time the service makes no network call beyond the Docker network it listens on (since service 0.5.0; until then one alignment fetch attempt could be made, as Offline after the pull records).

## The pinned stack

The service is built on Python 3.12 on the pinned base image with the pins below, chosen for two RTX PRO 6000 Blackwell cards (compute capability 12.0, `sm_120`, 96 GB each) under NVIDIA driver 595 on an Ubuntu 26.04.1 host with Docker. Every pin, reason, and risk is from the pinned stack research file; the WhisperX maintainers' own lock file locks the same torch, torchvision, torchcodec, transformers, and cuDNN, and this set moves pyannote.audio, ctranslate2, and faster-whisper forward for the Blackwell INT8 fix.

| Component | Pin | Why | Risks the research named |
|---|---|---|---|
| Base image | `nvidia/cuda:12.8.2-base-ubuntu24.04` | CUDA 12.x runs on any driver from 525 up, and driver 595 runs it fine. The only ubuntu26.04 CUDA images are 13.3.x, which need driver 610 or later. The torch cu128 wheels bring their own CUDA 12.8 libraries, so the `base` variant is enough. | The 12.8.2 ubuntu24.04 images have no cudnn variant; if a system cuDNN is ever wanted, use `12.9.2-cudnn-runtime-ubuntu24.04`. The driver's release notes validate the card on Ubuntu 24.04 and 22.04, not 26.04; the container toolkit lists 26.04 as tested. |
| Python | 3.12 | whisperx needs 3.10 to 3.13; torch 2.8.0 ships cp39 to cp313; torchcodec 0.7 needs 3.13 or lower. | |
| whisperx | 3.8.6 | The latest stable release; 3.8.7rc1 is a prerelease. | Its `torch~=2.8.0` pin anchors the whole stack (torch, transformers, huggingface-hub); moving needs a new whisperx release. Open issues: hallucination on silent audio (#820) and Silero-against-pyannote boundary drift between ASR and Diarization (#1288). |
| faster-whisper | 1.2.1 | The latest release. | On Linux it needs cuBLAS for CUDA 12 and cuDNN 9, which the torch pins supply; its README documents `LD_LIBRARY_PATH` pointing at the pip `nvidia.cublas.lib` and `nvidia.cudnn.lib` folders. |
| ctranslate2 | 4.8.2 | The latest release; includes the sm120 INT8 fix from 4.6.2 and CUDA 12.8 wheels from 4.6.3. | The wheels carry no `sm_120` SASS (the build's arch list tops out at 8.6 plus PTX), so on this GPU generation the kernels run from driver-JIT-compiled PTX: a first-load pause (paid once thanks to the persisted compute cache) and no Blackwell-tuned kernels. INT8 gives `CUBLAS_STATUS_NOT_SUPPORTED` on this generation and is disabled since 4.6.2, so `float16` only. No CUDA 13 wheels exist (issue #1933 open). |
| torch, torchaudio | 2.8.0+cu128, from `download.pytorch.org/whl/cu128` | whisperx pins `~=2.8.0`. Torch 2.7 introduced Blackwell support in the cu128 wheels; 2.8 added the sm12x FP8 paths. | PyTorch stable is 2.13 with a CUDA 13 default; do not use it, because CTranslate2 ships CUDA 12 wheels only and a cu13 torch would put the wrong cuBLAS on the path. PyTorch issue #164342 (`sm_120` in stable wheels) is open; 2.8.0 works through the cu128 build path. |
| torchvision | 0.23.0 | whisperx pins `~=0.23.0`; pairs with torch 2.8. | |
| torchcodec | 0.7.0 | whisperx wants 0.6 to below 0.8, pyannote wants 0.7 or later; 0.7 pairs with torch 2.8. | Needs FFmpeg 4 to 9 in the image. |
| nvidia-cudnn-cu12, cublas, cuda-runtime | 9.10.2.21, 12.8.4.1, 12.8.90 | The exact pins carried by torch 2.8.0; the CTranslate2 wheels are built against the same CUDA 12.8.93 and cuDNN 9.10.2.21. | Compute capability 12.0 needs CUDA 12.8 or later and driver 570.26 or later; CUDA 12.8 added compiler support for SM_100, SM_101, and SM_120. |
| pyannote.audio | 4.0.7 | The latest release; needs torch 2.8 or later and torchcodec 0.7 or later; whisperx needs 4.0.0 or later. Kept after service 0.9.0, although the pyannote diarizer is gone: whisperx requires the package and its voice-activity detection is built on it. | Telemetry is on by default: set `PYANNOTE_METRICS_ENABLED=0`. |
| transformers | 4.57.6 | The last 4.x. whisperx caps `huggingface-hub<1.0.0`, and transformers 5.x needs `huggingface-hub>=1.5`, so 5.x is unresolvable. | Frozen by whisperx's pins. |
| huggingface-hub | 0.36.2 | The last 0.x; satisfies whisperx, transformers, and pyannote together. | Frozen by whisperx's pins. |
| Everything the pins above pull in | `requirements-held.txt` (named `constraints.txt` until v1.268.5), 114 packages, each at one version | Held since v1.268.2 at what the image on the office's server held on 2026-12-11, so a rebuild resolves to the same tree whatever day it runs. Until then they arrived as whatever pip resolved when the layer was built. | certifi, the list of certificate authorities the model pull trusts, is the one line that moves by itself, when a newer list is published; it guards the service's only connection to the outside. Nothing else in the file moves without the benchmark gate. |
| ASR models | `Systran/faster-whisper-large-v3` (3.09 GB, MIT); `mobiuslabsgmbh/faster-whisper-large-v3-turbo` (1.62 GB, MIT) | faster-whisper's own name map. | `distil-whisper/distil-large-v3.5-ct2` (1.51 GB, MIT) is English-only with no translate, so it is excluded. |
| Diarization model | `nvidia/Nemotron-3-Diarization`, in the `diarizer` container (see that section) | The only diarizer from service 0.9.0. | Until 0.9.0 the service could also run `pyannote/speaker-diarization-community-1` (WhisperX's default; CC-BY-4.0 behind an automatic gate that needed a token and an acceptance); taken out by the app's ADR 0033. |
| Compute type | `float16` | INT8 is disabled on this GPU generation. | The research's INT8 speed and memory figures do not apply. |
| Voice activity | WhisperX's bundled pyannote weights | No download, no gate. | Silero downloads unpinned from GitHub at run time; not used. |

Other Blackwell facts the research named: driver 595 has a known sporadic illegal memory access from `cuTensorMapEncodeTiled` on Blackwell for backing allocations under 128 KB (the supervised model process contains it); the HuggingFace alignment models download from third-party repositories that can disappear, so the ones the service uses are pulled and pinned; translation loses word timing by design.

## The runtime

**Processes and stack.** FastAPI on uvicorn for the API, SQLite for the line and the job rows, and the supervised model process that holds the loaded model (see Cancel and the supervised model process). Everything the service stores is under the two mounted folders below.

**Where it ships.** The folder `whisperx-service/` in the app's repository (`TNMD-FDO/gideon-transcribe`):

```
whisperx-service/
  Dockerfile          on nvidia/cuda:12.8.2-base-ubuntu24.04 with the pinned stack
  compose.yaml        the service, its network, its volumes, its healthcheck
  models.yaml         every model pinned to a revision
  requirements-held.txt  every package the direct pins pull in, held at one version
  .env.example        every setting with a comment; the only environment file tracked
  README.md           for a non-programmer: run pull,
                      make a Consumer token; the GPU budget line the benchmark gate fills in
  .env                the office's settings (ignored, never committed)
  secrets/            tokens (ignored, never committed)
```

The service's `.env` holds `WHISPERX_GPU_UUID`, the limits and timeouts, the voice-activity thresholds, `WHISPERX_BATCH_SIZE`, and `WHISPERX_ALIGN_LANGUAGES`. `./transcribe install` writes the GPU UUID into it from `nvidia-smi -L`. (Until service 0.9.0 it also held `HF_TOKEN_FILE`, and the install asked for the HuggingFace token until the app's v1.272.0.)

**The Compose service.** The app's `compose.yaml` `include`s `whisperx-service/compose.yaml`, so one `docker compose up -d` brings everything up, and the service folder still runs on its own for a second Consumer or a test bench. The service name is fixed at `whisperx`, because documented commands use it (`docker compose run --rm whisperx pull`).

| Fact | Value |
|---|---|
| Image | `ghcr.io/tnmd-fdo/gideon-transcribe-whisperx`, tagged with the Release tag and pinned by digest once published; `build:` from `whisperx-service/` beside it with no pull policy, so Compose pulls first and builds only when the pull finds nothing. |
| Runs as | The app user. |
| Network | `whisperx`, declared by the service's Compose file under that fixed name; the app's `app` and `worker` services join it; open to a second Consumer's project as an external network. |
| Port | 8000, inside the `whisperx` network only (the app's `WHISPERX_URL` is `http://whisperx:8000`). No published host port. No hostname of its own while the app is its only Consumer; a public route, hostname, and certificate name for a second Consumer are future work. |
| GPU | One card, reserved by UUID through CDI (`driver: cdi`, `nvidia.com/gpu=<UUID>`, the value from `WHISPERX_GPU_UUID`), never by index. No app container sees a GPU. |
| Volumes | `<App data folder>/models/whisperx/` (the model folder, the CUDA compute cache) and `<App data folder>/whisperx/` (the state folder). The tokens file reaches the container as a read-only secret. |
| Healthcheck | `GET /healthz`. |
| Restart | `unless-stopped`. |
| Memory | A starting limit of 32 GB of RAM, tuned at the build gate. |
| Logging | The Docker daemon's journald driver. |

**GPU memory.** The service uses as much of its card as it needs. The facts: PyTorch's per-process memory fraction does not cover CTranslate2's allocator (CTranslate2 allocates through its own `cuda_malloc_async` or `cub_caching` allocators, and no CTranslate2 setting caps total device memory), and the only hard caps on a card are MIG partitioning or an MPS pinned-memory limit, neither of which is used. So the number is set by configuration (model, batch size) and known by measurement: the status endpoint reports `vram_used_gb` and `vram_free_gb` at all times, and the Phase 1 benchmark gate records the peak at the batch size it chooses in the service README under "GPU budget", the figure IT checks before any other model is placed on that card. When the app's optional Local engine shares the card, its memory fraction (`LLM_LOCAL_GPU_FRACTION`, starting value 0.55) is the ceiling that keeps the two apart. The weights themselves are small (under 4 GB for large-v3 with the diarization model); activation memory follows the batch size.

**Logs.** Job id, Consumer name, stage, timings, reason classes, model loads, token reloads; never file names, transcript text, Vocabulary, the context line, or token values. The service never prints transcript text or Vocabulary at its normal log level. A debug level exists for IT, off by default, and the README states what it reveals (still never text). Logs go to the system journal, are kept as long as the host's journal, and are never the record.

**Versions.** The service has its own version number, reported in every result and on the status endpoint; the API is versioned by path (`/v1/`).

## Operating notes for a second Consumer

The service was built so that another application can use it beside the app without any change to either.

From 2026-12-27 (ADR 0034) these notes are for a part of this project only. A program outside it, on this server or another machine, is not given a token or a place on the service's network: an Admin adds it as a Service of the app's transcription Endpoint (Phase 13 chapter 17), and it calls the app.

1. **Get a token.** An admin runs `make-token <name>` on the server; the line lands in the tokens file and the service picks it up without a restart. Keep the token as a secret; present it as `Authorization: Bearer <token>`.
2. **Reach the service.** Join the `whisperx` Docker network as an external network and call `http://whisperx:8000/v1/`. There is no published port and no hostname; a route from outside Docker is future work, and `/healthz` is the endpoint any future proxy would check.
3. **Send prepared audio.** Any ffmpeg-decodable audio is accepted, but the expected input is a WAV at 16 kHz, mono, 16-bit PCM, one file per job. Send nothing identifying: no titles, file names, or user names travel to the service. Set `client_reference` to your own id so a repeated submission returns the existing job instead of a second one.
4. **Poll, fetch, delete.** Poll every three to five seconds, or list your jobs in one call. Work out your own wait from `audio_minutes_ahead` times the matching `speed` figure from `/v1/status`; the service never states a wait. Fetch the result within 24 hours, then delete the job; audio is already gone when the job ends, and the result goes at 24 hours whether or not you fetched it.
5. **Expect the line.** You see only your own jobs, but `position` and `audio_minutes_ahead` count everyone's, and one job runs at a time across every Consumer. The service applies no per-Consumer caps; apply your own. A queued job is run when its turn comes even if you stopped polling, so delete jobs you no longer want. Cancelling a running job frees the GPU within seconds and costs the next job a model reload.
6. **Choose settings per job.** Name the model per job or take the service's default (`large-v3`); leave `translate_if_mixed` false and `task` at `transcribe` or `translate` unless you want the three-window detection rules; `translate_if_needed` is there when you want English whatever is spoken. Word timestamps are absent under translate. Speaker labels come as `speaker_0` and on; rename them yourself. Send no `speakers` hint and do not ask for `return_speaker_embeddings`: both are refused from service 0.9.0, and the diarizer counts the voices itself, up to eight.
7. **Stay under the ceilings.** 2 GB per request body, 8 hours of audio, and a running time of 30 minutes plus one minute per minute of audio, by default; a service admin can change them in the service's `.env`, and the app's own limits sit below them.
8. **Read every result's `settings_used`, `service`, and `timings_seconds`** for your own provenance; every setting used is echoed, with the pins and the model revision.
9. **When something wedges**, the holder of an admin token can list every job and cancel any of them from a terminal; the status endpoint's `last_failure` and the journal (metadata only) say why.

## Two copies on one card

A Consumer may run the service twice from the same image, the second as a fast lane for short jobs that must not wait behind long ones (the app's `whisperx-fast`, under a Compose profile). The rules: each copy has a state folder of its own, because the job database is SQLite and two writers would corrupt it; the model folder may be shared, since a model file is only read; each copy reserves its card by UUID as usual and they may name the same card, in which case each loads its own copy of the model into memory (about eight gigabytes for the default) and the card's memory has to hold both beside anything else on it; the serial rule holds per copy, so two jobs can run at once, one in each. A Consumer keeps for each job which copy holds it, since ids are per copy. Nothing in the service knows about the other copy, which is the point.

## The diarizer container (from service 0.3.0)

Nemotron 3 Diarization does not run inside the WhisperX image: the model needs NeMo past its last release (a pinned source commit, ADR 0014), and NeMo's own pins would move a stack that is held still on purpose. It runs as a second container of the service's Compose project, `diarizer`, built from this repository as the third image, on the same card as the WhisperX service by the same UUID, on the `whisperx` network with no published port, holding about 2 GB of the card while a job diarizes and nothing between jobs.

- **Its API is the WhisperX service's alone.** `POST /v1/diarize` takes the prepared WAV (16 kHz, mono) and answers with the spans, `{"spans": [{"start", "end", "speaker"}], "model": {"name", "revision", "nemo"}}`, seconds to three decimals, `speaker_0` and on in order of arrival; `GET /healthz` says it is up. No token: the network is private, and a Consumer never calls it.
- **The WhisperX service** transcribes and aligns as today, asks the container for the spans whenever a job asks for speakers (from service 0.9.0; before it, when the job said `diarizer=nemotron`), and gives each word its Speaker with WhisperX's `assign_word_speakers`. A job that asks for speakers while the container is down fails `service_unreachable` before transcription starts, the way a missing model fails `model_unavailable`.
- **Its stack**: torch 2.8.0 with CUDA 12.8 (the WhisperX image's wheels, so the driver requirement does not rise), NeMo's ASR extra from a source archive of one commit checked by sha256, the offline chunking from the model card in its environment file (spkcache 264, fifo 40, chunk 340, right context 40, update period 300, in frames of 80 ms), batch size 1. The pins and the reasons are in `docs/research/nemotron-3-diarization.md`.
- **Its weights** are the `diarizer` entry of `models.yaml`, fetched by `pull` into the shared model cache and read offline; not gated, so no HuggingFace account or token is involved.
- **Two copies on one card** (below) applies to the WhisperX service; the diarizer runs once and serves both lanes in arrival order.
- **A second duty, the voices (ADR 0021; service 0.6.0).** The container loads NVIDIA's TitaNet-large beside Nemotron (`nvidia/speakerverification_en_titanet_large`, revision pinned in `models.yaml` under `voices`, CC-BY-4.0, about 100 MB, under a gigabyte of the card; optional, a folder without it still diarizes and `/healthz` says `voices.loaded: false`). Between the service and the container the request is framed, not multipart: four bytes big-endian giving a JSON part's length, the JSON, then the WAV. The JSON is `{"stretches": [{"id", "label", "spans": [[start, end], ...]}], "sure_seconds": 2.0}`; a stretch's clip is its spans laid end to end, so a Consumer sends a line's own words and leaves out the words the diarizer gave to another label. The answer is `{"stretches": [{"id", "label", "net_seconds", "rms_dbfs", "vector"}], "labels": [{"label", "vector", "members", "dropped", "sure_stretches"}], "sure_seconds", "model": {"name", "revision", "nemo"}, "seconds", "card_peak_gb"}`: each vector 192 numbers of unit length; a stretch under half a second of speech gets `null`; a label's vector is the mean of its stretches of `sure_seconds` or more, outliers dropped and the mean re-taken until it settles, at least three stretches, else `null`; `rms_dbfs` is the clip's loudness for the hand-over's guard. Nothing is stored. The measurement behind the model and its rules is `docs/research/speaker-verification.md`.
- **The Consumer's request, `POST /v1/voices`** on the WhisperX service, under the same token as the jobs: a multipart body with an `audio` part (the prepared WAV the Consumer holds for the job, 16 kHz mono 16-bit) and a `request` JSON part of the same shape as above, answered in the request itself (seconds, not a job) with the container's answer plus `service: {version, api}`. Refusals: `400 invalid` when the request part is not JSON, has no stretches, a stretch lacks a label or its spans, or `sure_seconds` is outside 0.5 to 10; `bad_input` when the container refuses the audio; `413 too_large` over the upload limit; `503 diarizer_unavailable` when the container is down or does not answer; `model_unavailable` when the voices model is not in the model folder (run `pull` and restart the diarizer). The status body's `diarizers` gains `voices`, whether the model answers now.

## The recogniser container (from service 0.8.0)

Qwen3-ASR does not run inside the WhisperX image: its package pins transformers 4.57.6 and brings FlashAttention 2, and the WhisperX stack is held still on purpose (ADR 0025). It runs as a third container of the service's Compose project, `recogniser`, built from this repository as the fourth image, on the same card as the WhisperX service by the same UUID, on the `whisperx` network with no published port and no token.

- **What it serves:** Qwen3-ASR-1.7B and Qwen3-ForcedAligner-0.6B, the `recogniser` entry of `models.yaml`, fetched by `pull` into the shared model folder and read offline. It loads both on the first piece it is sent, not at start, so a service whose Consumers stay on Whisper pays nothing on the card for it; once loaded it holds about 5.5 GB and about 7 to 8 GB while a piece is recognised. Its host-memory limit is 10 GB.
- **The call:** `POST /v1/recognise`, framed as the voices request is (four bytes big-endian giving a JSON part's length, the JSON, then one piece as a 16 kHz mono 16-bit WAV). The JSON is `{"context": "...", "language": "Spanish"}`, the language optional and by the model's own names. The answer is `{"text", "language", "words": [{"text", "start", "end"}], "seconds", "audio_seconds", "card_peak_gb", "model": {"name", "revision", "aligner", "aligner_revision"}}`, the times in the piece's own seconds; a word the aligner could not time has `start` equal to `end`. A piece over 180 seconds is refused (`413`); the service cuts at about 45. `GET /healthz` answers as soon as the process is up, with `loaded` saying whether the models are on the card and the package versions.
- **The WhisperX service** cuts, sends one piece at a time, moves the words to the whole file's clock, spans the unlengthed ones, builds the segments and diarizes, so a Consumer sees one result shape whichever recogniser ran. A job under `qwen3-asr` whose container stops answering fails `recogniser_unavailable` (until service 0.11.0 the line could not record that class, and such a job stayed `running` and held every job behind it; see the amendments). From 0.11.0 a cut is never made within a second of the end of the file, and a piece under a tenth of a second is answered as holding no word without being sent: the container cannot read a few milliseconds, and answered with a fault. The container does the model's work on a thread, off its event loop, so `/healthz` answers while a piece is recognised or the models load (from the app's v1.163.1; before it, a submit that arrived while another job's pieces ran found the health probe unanswered and was refused `503 recogniser_unavailable`).
- **Two copies on one card** (below) applies to the WhisperX service; the recogniser runs once and serves the batch copy alone, the Fast lane naming no container.

## The Cohere Transcribe container (from service 0.13.0)

Cohere Transcribe 2.0 does not run inside the recogniser image: it needs Transformers 5.27.1 and Qwen3-ASR's package pins 4.57.6 (the app's ADR 0035). It runs as a fourth container of the service's Compose project, `cohere`, built from this repository as the fifth image (`whisperx-service/cohere/`; its base and pins are `docs/research/cohere-transcribe-image.md`), on the same card as the WhisperX service by the same UUID, on the `whisperx` network with no published port and no token. The WhisperX service reaches it at `COHERE_URL` (`http://cohere:8300` in the Compose file; empty on the Fast lane, whose copy refuses every such job).

- **What it serves:** `CohereLabs/cohere-transcribe-2.0`, the `cohere` entry of `models.yaml`, fetched by `pull` into the shared model folder and read offline. It loads on the first piece it is sent, not at start. In the trial the card held about 4.1 GB once it was loaded and about 4.4 GB while a piece was read; its host memory limit is 10 GB.
- **The call:** `POST /v1/recognise`, framed as the recogniser's is (four bytes big-endian giving a JSON part's length, the JSON, then one piece as a 16 kHz mono 16-bit WAV, at most 180 seconds). The JSON is `{"language": "es", "again": false}`: the language optional and by its two-letter code, `again` true for the second reading of a piece that looped. The answer is `{"words": [{"text", "start", "end"}], "text", "sureness", "word_parts", "cuts", "untimed", "again", "seconds", "audio_seconds", "card_peak_gb", "model": {"name", "revision"}}`. `GET /healthz` says whether the model is loaded and which packages it runs on.
- **The WhisperX service** finds the language, cuts, sends one piece at a time, reads a looped piece again, moves the words to the whole file's clock, builds the segments and diarizes, so a Consumer sees one result shape whichever recogniser ran. A job whose container stops answering fails `recogniser_unavailable`.
- **Beside Whisper:** detection under a job with no `language` loads the job's Whisper model in the WhisperX container and lets it go before the first piece is sent, so the two are on the card together only for those seconds. Their cost per job was not measured in the trial.

## Left to the build

- **The benchmark gate.** The Phase 1 benchmark gate on real hardware decides, and records in the service README: the model choice between `large-v3` and `large-v3-turbo` for the app's default; the batch size for `WHISPERX_BATCH_SIZE`; the measured speed figures that replace the research's reference points (about seventy times real time for batched transcription, about half a minute per hour of audio for Diarization on a datacentre card); the measured VRAM peak at the chosen batch size, written under "GPU budget" as the figure IT checks before another model is placed on the card; and the dropped-speech check on the jail-call files, which "may lower the thresholds, and any change is recorded in the settings". The gate also includes the translation leg (four checks defined in the Transcription, translation, and diarization choices chapter) and decides the Phone preprocessing profile, "band filter and gentle noise reduction for narrowband calls", which is "added as a third profile only if the Phase 1 benchmark gate shows it measurably lowers errors on the jail-call and phone files" (the Media handling chapter; it touches the service only through the ASR audio it receives).
- **The first smoke check after install** is a real `pull` of the diarization model with the stored token: "`pull` fetches the diarization model with the stored token" is routed to the build as the first smoke check after `./transcribe install`, where it already sits as step 5 of the first-run list. The licence ticket is reopened only if that pull fails for a reason to do with the gate or the token. (Closed for good by service 0.9.0: the model is no longer fetched and there is no token.)
- **The embedding dimension.** The research could not find community-1's embedding dimension (its config sits behind the gate); the build measures the vector length once at first run and reports it as `embedding_dimension`. (No result carries embeddings from service 0.9.0.)
- **Progress for aligning and diarizing.** WhisperX offers progress callbacks in all three stages; the contract publishes `percent` only while transcribing. The build may keep the other callbacks for the journal but must not add fields to the status body without a new API version.

## Sources

WhisperX service API and operating contract; Pinned WhisperX stack for the target GPU generation; Accept the diarization model licence and create the HuggingFace token; Translation-to-English behaviour (the contract amendments only); Deployment topology on the rebuilt server (the Compose service name, network, internal port, memory limit, secret file paths, and the journal retention amendment); GitHub distribution and install story (the image name, the repository tree, the egress hosts, and the `./transcribe check` shape); ADR 0002 (a fresh, pinned, ASR-only WhisperX service); ADR 0005 (the serial rule lives in the service); the WhisperX service research file; the pinned stack research file.

## Settled by the build

The points the tickets left open were settled during the Phase 1 build and are
written into the contract above, so that a second Consumer reads one document
and not a history. What was decided, on 2026-09-03:

- The ASR revisions and the alignment checksums are in `models.yaml`, taken
  from what the first `pull` fetched. Every pinned model is loaded from its own
  revision's folder rather than by name.
- `combined` is a mean per language rather than a sum, so it stays between 0
  and 1 whatever number of windows a Run got, and a Consumer can hold it
  against a threshold.
- `translate_if_needed` translates a mixed Run whatever its winning language,
  with `task_reason` `mixed_detected`.
- `word_timestamps` is an object of `present` and `reason`; `speakers` is an
  object of `labels`, with `embeddings` and `embedding_dimension` only when
  they were asked for.
- `current_job` shows another Consumer's stage but neither its id nor its name.
- `make-token` prints a line rather than writing the read-only tokens file.
- The prompt joins with a single space after the context line, which gains a
  full stop when it has none, and `prompt_tokens` is the model's own
  tokenizer's count.
- The single alignment fetch lifts the offline flag around that one call only,
  is tried once per language for the life of the model process, and remembers
  its outcome.
- Language detection is counted inside the `load` timing, because the six
  timings a result carries are fixed and detection is work done before any
  transcription starts. What it cost per job goes to the journal instead.
- The debug log level is described in the service README.

## Amendments applied

- 2026-12-30, **service 0.13.1** (v1.320.1; the app's Phase 1 chapter 7, "Cohere Transcribe writes uploads", the amendment of v1.320.1; ADR 0035 as amended): under `recogniser=cohere-transcribe` nothing is detected before the model reads. The three-window detection no longer runs for such a job, no Whisper model is loaded for it, and no job is handed to Whisper for a language outside the fourteen; `settings_used` loses `language_detect_seconds`, `recogniser_asked` and `recogniser_reason`, and `language_found_by` is `request` or `small_words`. The segments of a job that names `es` or `en` are counted by their small words as those of a job that names none are; a job that names any other language carries it on every segment. Nothing moves for a job under `whisper` or `qwen3-asr`. `models.yaml` is unchanged.
- 2026-12-30, **service 0.13.0** (v1.320.0; the app's Phase 1 chapter 7, "Cohere Transcribe writes uploads", ADR 0035): a third value of `recogniser`, `cohere-transcribe`, with its refusals; one request field, `side_levels`, and the result part `levels` it asks for; the paragraph "From service 0.13.0" under the result, with the keys of `settings_used`; `recognisers` in the status gains `cohere-transcribe`; the model's row in the table of models; the section on the `cohere` container, the fifth image built here. Nothing moves for a job under `whisper` or `qwen3-asr`: the catch, the Second reading and every key they report are as under 0.12.1. `models.yaml` gains the model, so the Release's first line says the models changed.
- 2026-12-29, **service 0.12.1** (v1.319.1): **a fault mended in the rule 0.12.0 added.** The pace that decides whether a repeat of 10 writings or more is kept once is now the piece's own (its words over its seconds of audio, on a piece of at least 20 seconds) and no longer the span between the repeat's first and last word times: on a stuck piece the aligner gives almost no word a length and hands out times that run minutes past the piece, so under 0.12.0 such a repeat measured as slow speech and stayed. One key is added to `settings_used` on every `qwen3-asr` job, `repeats_ten_or_more`. No request field, no reason class and nothing under `whisper` moves. No package changes; the WhisperX image is rebuilt for its own code alone.
- 2026-12-29, **service 0.12.0** (v1.319.0; the app's Phase 1 chapter 7, "Repeats in one stretch"): under `qwen3-asr` a repeat written at least 10 times at 6 words a second or more (as 0.12.1 measures it, above) is kept once on any job, and no longer only on a job whose `repeats_caught` is `true`. One key is added to `settings_used`, `repeats_faster_than_speech`, on every such job. **This changes a result that 0.10.0 promised would not change**: a job with `repeats_caught: false` can now have segments left out and a `doubt` on the one kept, where it holds such a repeat; `repeats_shown_once` and `words_left_out` are then above 0. A Consumer that read `repeats_caught` to learn whether anything was left out reads `repeats_shown_once` instead. No request field, no reason class and nothing under `whisper` moves. No package changes; the WhisperX image is rebuilt for its own code alone, and the recogniser and diarizer images are not touched.
- 2026-12-18, **service 0.11.1** (v1.303.1): no request field, no result key and no reason class moves. **A fault mended in how the service lets go of a Whisper model.** After the first job under 0.11.0 that asked for a Second reading on the office's server, the WhisperX container still held about 4.5 GB of the card, though the service had let its Whisper model go. The cause is in the pinned whisperx (3.8.6), which loads five of its parts (`alignment`, `asr`, `audio`, `diarize`, `log_utils`) the first time one of its functions is called: something those parts import keeps hold of the functions that were running at that moment, for the life of the process. So the first job in a model process to load a Whisper model was never done with, as far as memory goes: its model stayed on the card (3.8 GB, measured) and its audio in the container's memory, whatever was let go afterwards. It did not add up from job to job, and a restart cleared it. This is older than 0.11.0: the letting-go before a job under `qwen3-asr` (0.8.0, ADR 0025) will have freed nothing where the model process's first Whisper job had loaded the model, which was not measured before. Two guards. The model process loads those five parts itself as it starts, after it reports ready and before it takes a job (about two seconds, no memory on the card), so what is kept is a function that holds nothing. And letting go now asks CTranslate2 to unload the model's weights before the service drops its own hold, so the card is freed whatever else still holds the Python object. Measured on the office's server in a throwaway process inside the container, with the same job: 3,844 MiB left on the card as shipped in 0.11.0, 38 MiB with the parts loaded ahead, and the library's unloading alone took a held model from 3,844 to 68 MiB. No package changes; the WhisperX image is rebuilt for its own code alone.
- 2026-12-18, **service 0.11.0** (v1.303.0; the app's Phase 1 chapter 7, "Second reading"): one request field, `second_reading`, under `qwen3-asr` only and `false` unless sent; the result section's paragraph; ten keys in `settings_used` on a job that asks. A job that does not ask returns exactly what 0.10.0 returned, with `second_reading: false` beside it. Additive: no reason class and nothing under `whisper` moves; the one new refusal is of the new field where it has no meaning. While a job's pieces are checked the WhisperX container holds Whisper `large-v3` beside the recogniser container's models, and lets it go before the diarizer runs; until 0.11.0 the two recognisers were never on the card together (the app's box ledger, GPU 1). **Two faults mended.** A job under `qwen3-asr` whose recogniser container stopped answering part way was given the class `recogniser_unavailable`, as this contract has said since 0.8.0, and the line's own list of classes lacked it: the job could not be marked failed, stayed `running`, and no job behind it started until it was deleted or the service restarted. The class is in the list now, and a class the line does not know ends the job as `internal` and never leaves it running. And the cut between two pieces could land at the very end of a file whose last 46 to 50 seconds were quietest at the end, leaving a last piece of a few milliseconds that the recogniser container could not read; the tail now stays on the piece before it, as the rule for a tail under a second always said. No package changes; the WhisperX image is rebuilt for its own code alone, and the recogniser and diarizer images are not touched.
- 2026-12-15, **service 0.10.0** (v1.279.0; the app's Phase 1 chapter 7, "Doubtful words"): under `qwen3-asr` the service counts the share of a job's words that are a repeat's later writings (`settings_used.repeat_share`, on every such job) and, only over a quarter and from a hundred such words (`repeats_caught`), keeps each repeat once, marks the pieces where half or more of the words got no length from the aligner, and says so on each such segment (`doubt`) and in `settings_used` (`repeats_shown_once`, `words_left_out`, `pieces_unclear`). Every other job returns exactly what 0.9.0 returned. Additive: no request field, no reason class, no refusal, and nothing moves under `whisper`. No package changes, so no image is rebuilt for a new pin; the WhisperX image is rebuilt for its own code alone.
- 2026-12-14, **service 0.9.0** (v1.273.0, the app's ADR 0033): **the pyannote diarizer is taken out, and `/v1/` changes in a way the rule above says should be a `/v2/`.** The exception was taken on purpose and is the maintainer's: no Consumer is known to ask for pyannote (the app stopped in v1.270.0, ADR 0032), and a second address for a choice nobody makes would add more than it removes. What changes for a Consumer: `diarizer=pyannote` is refused (`400 invalid`, with the reason); a `speakers` hint and `return_speaker_embeddings: true` are refused whatever the diarizer (`hint_not_supported`, `embeddings_not_supported`), where they were accepted with pyannote; `/v1/status` reports `diarizers` as `nemotron` and `voices`, without `pyannote`; no result carries `speakers.embeddings`. What does not change: a job that sends `diarizer=nemotron`, or leaves it out, with no hint and no embeddings, is accepted and answered exactly as before, and that is every job the app sends. `models.yaml` loses `diarization`; the `pull` reads no token and prints no line about a gated model; the Compose file no longer mounts `hf_token` and the service's `.env` no longer needs `HF_TOKEN_FILE`. The pyannote.audio package stays in the image at its pin (whisperx requires it, and its voice-activity detection is built on it), so no pin moves. The sections "The HuggingFace token" and "The HuggingFace gate" are replaced by "No HuggingFace token", which keeps what an office that gave a token before needs to know.
- 2026-12-13, service 0.8.2 still (v1.268.5): nothing in the contract moves and no package changes. The file that holds each image's indirect packages is renamed from `constraints.txt` to `requirements-held.txt` in `whisperx-service/`, `whisperx-service/diarizer/` and `whisperx-service/recogniser/`; the three Dockerfiles and the `-c` line in each `requirements.txt` name the new file. The reason is GitHub's dependency scanner, which by 2026-12-13 no longer followed the `-c` line and reads a list of packages only by a name like this one (`docs/research/dependabot-2026-12-13.md`). The entry below for v1.268.3 says the `-c` line makes the scanner read the held packages; that was so of the scanner in September and was no longer so when v1.268.3 went out.
- 2026-12-11, service 0.8.2 still (v1.268.3): nothing in the contract moves and no package changes. `requirements.txt` in `whisperx-service/` and in `whisperx-service/recogniser/` each gain the line `-c constraints.txt`, as the diarizer's has always had, so that GitHub's dependency scanner reads the held packages of all three images; the Dockerfiles go on naming the file on pip's command line as well.
- 2026-12-11, service 0.8.2 still (v1.268.2): nothing in the contract moves and no code of the service changes. The image's indirect packages, held by nothing until now, are held by `whisperx-service/constraints.txt` at what the running image held, and certifi in it moves from 2026.7.22 to 2026.11.20: the older list trusts certificate authorities whose keys were stolen, and the model pull is the one time the service speaks to the outside (`docs/research/dependabot-2026-12-11.md`). The pinned stack's table gains the row.
- 2026-12-11, service 0.8.2 (v1.268.0): nothing in the contract moves. `POST /v1/voices` waits on the diarizer container on a thread, and the diarizer container does the work of `/v1/diarize` and `/v1/voices` on a thread, as the recogniser container has since the app's v1.163.1: while either worked, the service answered nothing else (a submit, a Consumer's poll, `/healthz`), and the diarizer did not answer the service's health probe, so the next job was refused `diarizer_unavailable`. At its start the service removes any file in its audio and results folders that no job names, left by a service stopped while it was receiving a submission or reading voices. Found by reading the code.
- 2026-10-27, service 0.8.1 (v1.161.0): under `qwen3-asr` with `diarize`, a segment with no speaker takes its nearest neighbour's, counted in `settings_used.speakers_filled`. Under the finer cutting a fragment outside every diarizer span was a segment of its own with no speaker (21 of 436 on the office's first run), where Whisper's longer utterance had carried it under one; the Whisper path is unchanged.
- 2026-10-27, service 0.8.0 (v1.160.0, ADR 0025): the recogniser choice built as the planned section of 2026-10-26 drew it, with these differences settled by the build: `translate_if_needed` is refused at submit whatever the language, since the language is not known until the job runs; the Fast lane refuses `qwen3-asr` (`recogniser_unavailable`) rather than running Whisper quietly; the container loads its models on the first piece; `settings_used` also carries `aligner_version`, `attention` and `pieces`, and `service.recogniser` the container's versions. The request field, the result's additions, the status body's `recognisers`, the two reason classes, `models.yaml`'s `recogniser` entry and the container's section.
- 2026-10-26, service 0.7.1 (v1.159.2): the prompt is set on every job. The model is held across jobs and whisperx never clears `initial_prompt`, so a job with no `context` and no Vocabulary was transcribed with the previous job's prompt, which could be another Consumer's or another Case's names. Found by reading the code; a test now pins it.
- 2026-10-22, service 0.7.0 (v1.153.0, the app's ADR 0023): the request field `fit_words_over_whole`, its two refusals (over 60 seconds; with `task=diarize`), the Alignment section's paragraph, `settings_used.fit_words_over_whole`. Found on an office jail call: a re-read of a short window placed a block's words at the window's start twice over, because Whisper's own utterance stamps confined the fitting; fitted over the whole piece the words land where they are said.
- 2026-10-19, service 0.6.0 (v1.139.0, ADR 0021): the voices built; the shape as drafted with `id`, `spans`, `net_seconds`, `rms_dbfs`, the label rows' counts and `sure_seconds` added; the refusals named; `models.yaml` gains `voices` with its one file; the status body's `diarizers.voices`.
- 2026-10-19, not yet built (ADR 0021; the voice plan, stage two): the diarizer container's second duty, `POST /v1/voices` with TitaNet-large, and the Consumer-facing request the WhisperX service will carry for it; the shape as drafted here, the refusals left to the build.

- v1.134.0 (2026-10-14): `GET /v1/jobs` lists every queued and running job of the caller and caps only the ended ones at 200; the app asks `GET /v1/jobs/{id}` for a Run it does not find in the list before it takes it for lost.
- Service 0.4.0 (2026-09-26): the `diarize` task and the result's `speakers.turns`, for the app's Live recordings, whose stretches are diarized one by one and, under Nemotron, carried no voice prints to match their speakers by; one pass over the whole file at Stop matches them instead.
- From Phase 5 chapter 4 (The diarizer, 2026-09-24) to the request fields, the result, `models.yaml`, the token and a new section: `diarizer` (`nemotron` by default from 0.3.0, `pyannote`), the refusals `hint_not_supported` and `embeddings_not_supported`, `settings_used.diarizer` and `diarizer_version`, the `nvidia/Nemotron-3-Diarization` pin, the token optional, and the `diarizer` container. ADR 0014.
- From "Translation-to-English behaviour" to the request fields: `task` gains `translate_if_needed`; new field `translate_if_mixed`, default `false`.
- From "Translation-to-English behaviour" to language detection: three 30-second windows replace detection from the first 30 seconds; the mixed rule (two windows, different languages, each 0.5 or more); the winner by highest combined probability; under translate the non-English language with the highest combined probability is passed to Whisper.
- From "Translation-to-English behaviour" to the result body: `language` gains `windows`, `combined`, `mixed`; `settings_used` gains `task_run` and `task_reason`; `word_timestamps.reason` is `translation` whenever translate ran, including when the service chose it; speed figures stay per model and Diarization setting, translate not separated.
- From "Backup and restore" (recorded on the contract ticket) to retention and state: nothing of the service's state or model cache is backed up; `hf_token` and `tokens` ride in the app's Snapshot; after a restore the job ids mean nothing and the app fails in-flight Runs; the service stops and starts with the stack; `pull` rebuilds the cache.
- From "Accept the diarization model licence and create the HuggingFace token" (recorded on the contract ticket) to `models.yaml` and the reason classes: the diarization model pinned at revision `3533c8cf8e369892e6b79ff1bf80f7b0286a54ee`; one acceptance and one token, no second gated repository; a withdrawn acceptance shows only as a failing `pull`; `model_unavailable` keeps its licence-gate meaning.
- From "Accept the diarization model licence and create the HuggingFace token" to egress: the download hosts are `*.hf.co`, never a list of names; and to the check: a token is tested by fetching a file behind the gate, never by reading its permissions back.
- From "Deployment topology on the rebuilt server" (its amendment to the Audit log ticket) to the logging rule: container logs are kept as long as the host's journal, not 30 days.
- From "Deployment topology on the rebuilt server" and "GitHub distribution and install story" to the runtime: the Compose service `whisperx`, the `whisperx` network, port 8000 inside it, the image `ghcr.io/tnmd-fdo/gideon-transcribe-whisperx` with `build:` beside it, the 32 GB RAM starting limit, `HF_TOKEN_FILE` in the service's `.env`, the secret file paths, and the `.gitignore` rules.
- From the dependencies pass of 2026-10-14 (service 0.5.0, app v1.136.0) to Offline after the pull and egress: no fetch at run time at all; the alignment exception withdrawn; the ASR models loaded by their pinned folders; the nltk sentence-splitting table built into the image.
