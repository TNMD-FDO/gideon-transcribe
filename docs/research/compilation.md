# The Compilation: how several Clips become one file

Written 2026-12-20 for Phase 13 chapter 11 (`docs/spec/SPEC-PHASE-13.md`),
which fixes what a Compilation is (two to sixty Ready Clips of one Case, in
a chosen order, one mp4 of 1280 by 720, a card before each Clip, where each
is from on every frame, captions on request) and leaves the commands to the
build. This note records the commands as built in v1.306.0, why the file is
made in parts and joined, the one place a title meets an ffmpeg parser, what
was tried before it was written, and what is still owed on the worker.

## Why parts, and a join by copy

The Clips of one Case do not match. One is 640 by 480 at 25 frames a
second, the next 1920 by 1080 at 30, a third is sound alone, a fourth an
Incident clip that is already a wall of cameras. Three ways to make one
file from them were weighed:

- **One command with one filter graph for everything** (every Clip an
  input, each scaled and padded, all fed to the `concat` filter). It is one
  encode, but sixty inputs open at once, one failure loses the whole run
  with no word on which Clip it was, and the graph for sixty Clips with
  cards between is a string nobody can read in a log.
- **The concat demuxer straight over the Clips' own files, by copy.** No
  encoding at all, and wrong: the demuxer needs every file to have the same
  codec settings, picture size and sound layout, which Clips do not, and a
  card has to be made from nothing anyway.
- **Each piece made a part of one exact shape, then the parts joined by
  copy.** Built. A card is a part; a Clip is a part; a Clip of sound alone
  is a part whose picture is its card held for its length. Every part is
  H.264 at 1280 by 720, 30 frames a second, `yuv420p`, with AAC sound at
  48 kHz in two channels, in an MPEG transport stream. Parts of one shape
  join by copy with no second encoding, so each Clip's picture is encoded
  once, from the Clip's own file. One command per part keeps memory flat
  however many Clips there are, a failure names its step in the log, and
  the timeout of each step is its own.

The transport stream is the container for the parts because it is made to
be cut and joined: it carries its headers in the stream, so parts
concatenate without the timestamp trouble mp4 parts give. The joined file
is an mp4, so the AAC sound passes through `aac_adtstoasc` on the way
(transport streams carry AAC with ADTS headers, mp4 does not), and
`+faststart` puts the index at the front so the browser can seek at once.

The concat demuxer and its `safe` option are described in ffmpeg's formats
documentation, <https://ffmpeg.org/ffmpeg-formats.html#concat-1>; the
bitstream filter in <https://ffmpeg.org/ffmpeg-bitstream-filters.html#aac_005fadtstoasc>;
`drawtext`, its `textfile` and `expansion` options and the `%{pts}`
function in <https://ffmpeg.org/ffmpeg-filters.html#drawtext-1>. Those
pages were the reference for the option names; what the options do here was
settled by running them (below), not by reading.

## The commands

All are built as lists of arguments (no shell) in `app/core/media.py` and
run through `media.make_part`, which uses `media._run` as every other call
does (so the thread cap is prepended) and raises `MediaError` with the
reason class `compilation_render_failed` when a command ends badly or
leaves no file.

A card (`media.card_arguments`), three seconds of black with its lines
centred and silence under it:

```
ffmpeg -nostdin -y -v error
  -f lavfi -i color=c=black:s=1280x720:r=30:d=3.000
  -f lavfi -i anullsrc=r=48000:cl=stereo
  -t 3.000
  -vf format=yuv420p,drawtext=fontfile='<font>':fontsize=22:fontcolor=white@0.75:textfile='<line 0>':expansion=none:x=(w-tw)/2:y=313,drawtext=...
  -r 30 -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p
  -c:a aac -b:a 128k -ar 48000 -ac 2 -f mpegts part-000.ts
```

A Clip with a picture (`media.fitted_arguments`), fitted inside the frame
by its display aspect with black bars, which is the Incident clip's own
scale and pad:

```
ffmpeg -nostdin -y -v error -i <the Clip's file> -t <its length>
  -vf setpts=PTS-STARTPTS,fps=30,
      scale=w='trunc(min(1280,720*dar)/2)*2':h='trunc(min(720,1280/dar)/2)*2',
      pad=1280:720:-1:-1:color=black,setsar=1,format=yuv420p
      [,subtitles='<captions>':force_style='...']
      [,drawtext=fontfile='<font>':fontsize=20:fontcolor=white:borderw=2:bordercolor=black@0.5:textfile='<corner line>':x=12:y=10]
  -af aresample=48000:first_pts=0,aformat=channel_layouts=stereo,apad
  -r 30 -c:v libx264 ... -c:a aac -b:a 128k -ar 48000 -ac 2 -f mpegts part-001.ts
```

A Clip whose file has no sound track takes `anullsrc` as a second input
and maps it (`-map 0:v:0 -map 1:a:0`): a part without sound would make the
joined file lose its sound from that point on. `apad` with `-t` makes the
sound exactly as long as the picture, so parts do not drift apart over
sixty joins.

A Clip of sound alone is the card command again with the Clip's file as
its sound and the Clip's length as its length, the line "sound only" added
to the card and the captions drawn at the bottom when they are asked for.

The join (`media.join_arguments`):

```
ffmpeg -nostdin -y -v error -f concat -safe 0 -i parts.txt
  -c copy -bsf:a aac_adtstoasc -movflags +faststart <id>.partial.mp4
```

`parts.txt` lists `file 'part-000.ts'` and so on, names the app made
itself, relative to the list, in a folder made for this one join under the
scratch directory and removed with everything in it when the join ends.
`-safe 0` is needed only because the folder's path is absolute; no name in
the list comes from a person. The joined file is written beside its final
name as `<id>.partial.mp4` and moved into place in one step, so a
Compilation is never served half written, and one being made again keeps
its old file until the new one is whole.

## Where a title meets a parser

A card carries a Clip's title, a corner line a Recording's title or an
Incident's name. People type those, and ffmpeg's filter strings have three
levels of escaping. No typed word passes through any of them:

- Every line of a card and every corner line is written to a file of its
  own and read by `drawtext` through `textfile`. The filter string holds
  only the file's path, which the app made.
- A card's lines are drawn with `expansion=none`, so nothing in a title
  means anything.
- The corner line needs expansion on, for the running time
  (`%{pts:gmtime:<second>:%T}`, the Recording's own second at the Clip's
  first frame, counted up by the part's own clock). In that file two
  characters mean something to the expander, the percent sign and the
  backslash, and `media.corner_text` escapes exactly those two. Tried with
  a name of `Officer1 100% \ {x}: 'name'`: the frame showed it as typed.
- Captions are an `.srt` file read by the `subtitles` filter, as a Clip's
  own burned captions are.

The font is the one the image already carries for burned captions
(`media.CAPTION_FONT_FILE`).

## What it costs

Each Clip's picture is encoded once more (the Clip's file is already an
encode of the Playback copy), at `veryfast` and `crf 23`, the Clip's own
settings. On the build PC three Clips, 75 seconds of film with cards
between, were made in 8 seconds. The join itself copies and takes about a
second. A Compilation is given its own length plus five minutes plus
thirty seconds a Clip in all, and each step its own share of that; one
that runs out fails as `compilation_render_failed`.

One Compilation is joined at a time (the queue lock `compilation`), on the
media worker, beside Clips' renders and not instead of them.

## Tried before it was written

With ffmpeg on the build PC (9.0.2; the app's image has 7.1, and nothing
here is newer than that):

- A three second card, a 640 by 480 Clip at 25 frames with captions and
  the corner line, a 1920 by 1080 Clip with one channel of sound, and a
  part of sound alone, each encoded to a transport stream and joined by
  copy. Every command ended with 0. The result was 1280 by 720 H.264 with
  48 kHz two-channel AAC and 15.09 seconds long (3 + 4 + 5 + 3).
- The joined file's nominal frame rate read 240/1 while its average was
  30: a transport stream's time base, not its content. `-r 30` on every
  part settles what each part writes; the joined mp4 of the real run below
  averaged 29.96 frames a second and plays and seeks as any other.
- Through the app's own code on the practice Case: a Compilation of three
  Clips with cards, the corner line and captions, then the same row made
  again with two Clips and no cards. The chapter's "Tried before the
  Release" has what was seen.

## Owed on the worker

The media worker's queue and lock, the image's font and ffmpeg 7.1 were
not part of the trial. After the upgrade: make one Compilation of two or
three real Clips on the server, play it, press a block of its strip, and
download it. If a card or corner line is missing its words, the font path
is the first thing to look at.
