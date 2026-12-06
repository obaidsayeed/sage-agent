---
name: sage-video-tools
description: How to edit video and audio on this Mac with ffmpeg/ffprobe 8.0.1, MLT melt 7.43.0 (Shotcut), and the FilmCraft 0.21.0 CLI - trim, concat, transitions, titles, loudness, renders to MP4/WAV - and verify the output. Use for video and audio edits. Not for animation, 3D, or image editing.
---

# Video and audio tools

Pinned tools:

```sh
MELT=~/Applications/Shotcut.app/Contents/MacOS/melt
FC=~/.local/bin/filmcraft-cli
FF=/opt/homebrew/bin/ffmpeg; FP=/opt/homebrew/bin/ffprobe
```

| Tool | Use for |
| --- | --- |
| ffmpeg / ffprobe 8.0.1 | Probe, trim, concat, `xfade`, overlay, audio clean-up and loudness, waveforms, frame extraction |
| melt 7.43.0 (Shotcut 26.11.15) | Multitrack edits as `.mlt` XML, text titles, loudness |
| FilmCraft 0.21.0 | Premiere-style timeline edits, styled titles, loudness on export, JSON results |

FilmCraft is an alpha clean-room rebuild of Premiere Pro by storytold.
Neither ffmpeg has `drawtext`, `subtitles`, or `ass`. Make text with melt or
FilmCraft, never with ffmpeg.

Run `"$FC" --version` (expect `filmcraft-cli 0.21.0`) and `"$MELT" --version`
(expect `melt 7.43.0`) when you use them. If a version is different, stop
and report it.

## Rules

- Do not install, update, download, or build anything.
- Write only to the output folder that the user names. If the user names
  none, use `~/Projects/sage-agent/video-output/<short-job-name>/`. Use
  absolute paths.
- Read only the input media that the user names. Never change, move, or
  delete inputs.
- Before each full render or export, run `test -f` on every input file.
  melt does not fail on missing media.
- Do not run network or app-opening commands (see "Do not run" in the
  FilmCraft section).

## Templates

Templates that worked are in `~/.local/share/sage-apps/templates/video/`.
Copy one into the output folder and edit the copy:

- `two_clips_titles_loudness.mlt`: two 6 s clips, 25-frame dissolve, a
  title track, a lower-third track, and a `loudness` filter.
- `filmcraft/build.jsonl`, `titles.jsonl`, `style.jsonl`, `export.jsonl`:
  the same edit in FilmCraft.
- `hand.mlt`, `fc_edit.jsonl`: older, simpler versions.

Replace `{OUT}` and `{IN}` with absolute paths. Also change the clip file
names, the frame numbers (`in`, `out`, lengths), and the title text.

## melt

Set the environment on every call:

```sh
QT_QPA_PLATFORM=offscreen LC_ALL=en_US.UTF-8 "$MELT" project.mlt \
  -consumer avformat:<out>/x.mp4 vcodec=libx264 acodec=aac pix_fmt=yuv420p -quiet
```

- Write the edit as MLT XML for anything with more than one track. Set
  `<profile>` (for example 1280x720 at 25 fps).
- `in` and `out` are inclusive frame numbers at the profile's frame rate.
  Length = clip a + clip b − mix frames (6 s + 6 s − 1 s = 11 s).
- Text: there is no `pango`. Use the `qtext` producer on its own track,
  composited with `qtblend`, or the `text` filter. Set `family=Arial` for
  bold text.
- For a title across a transition, use a separate title track in XML.
- In multitrack XML, add a `mix` audio transition for each overlap. After the
  overlap, add `composite` and `mix start=1 end=1` so track b stays visible
  and audible.
- Loudness in two passes: analyze with
  `"$MELT" edit.mlt -filter loudness program=-16 -consumer xml:<out>/work/loud.mlt all=1 video_off=1 -quiet`,
  copy the `results` property into the `loudness` filter of the project, and
  render. The test reached −15.8 LUFS for a −16 target.

## FilmCraft CLI

- Each call is a new headless session, and a reopened project has **no open
  sequence**. Use JSONL `run` scripts:
  - first: `"$FC" --save-as <out>/p.fcproj --compact run <out>/build.jsonl`;
  - after: `"$FC" --project <out>/p.fcproj --save --compact run <out>/next.jsonl`.
  Start every later script with `{"id":"sequence.open","params":{"item":<seq>}}`.
- `run` has no variables. Read ids (sequence, items, clips) from the JSON
  results of the first script or from `"$FC" --project p.fcproj inspect sequence`.
  In the templates, the sequence is item 7.
- Find commands with `"$FC" commands <word>` and parameters with
  `"$FC" describe <id>`.
- Time: use `frame=` for frame-exact edits. `graphics.newText` `time` takes
  ticks only: 254016000000 per second. `graphics.newText` `track` is 0-based
  (`1` = Video 2).
- Transitions: `sequence.applyVideoTransition` / `applyAudioTransition`
  with `edge:"out"` and `align:"start"` on clip A use A's tail. Place A's
  `duration` shorter than the media (for example 125 of 150 frames) so a
  handle exists.
- Export: `file.exportMedia {path, format:"h264", loudnessLufs:-16, wait:true}`.
  The test reached −16.0 LUFS. Never pass `--allow-offline`.
- **Do not run:** `"$FC" mcp` (no folder limits), the desktop app,
  `transcript.downloadModel`, `transcript.generate`, `tts.downloadVoices`
  (network), `file.reveal` (opens Finder),
  `file.projectSettings.scratchDisks`, autosave commands, `project.delete`.

## ffmpeg

- Use `-hide_banner -loglevel error -y`. Re-encode with
  `-c:v libx264 -pix_fmt yuv420p -c:a aac`.
- Crossfade: `xfade=transition=fade:duration=D:offset=O` and `acrossfade=d=D`
  after `trim`/`atrim`. Reset the time stamps: `setpts=PTS-STARTPTS` for
  video and `asetpts=PTS-STARTPTS` for audio. Tested on 2026-12-06: two
  1.5 s parts with `D=0.5`, `O=1` gave 2.48 s video and 2.5 s audio. The
  audio result was the same without `asetpts`, but keep it.
- Loudness: `loudnorm=I=-16:TP=-1.5:LRA=11` with `-ar 48000` (loudnorm
  resamples to 192 kHz). Add `afftdn=nr=20:nf=-30,` before it only when the
  job asks for denoise.

## Checks

Do these checks for every output:

1. `"$FP" -v error -show_entries format=duration:stream=codec_name,width,height,r_frame_rate,nb_frames -of json`.
   Compare with the expected frames and length. AAC can be a few ms longer.
2. Extract frames at key times with `-ss T -frames:v 1`, and at exact
   boundaries with `-vf "select='eq(n,N)'" -frames:v 1`. Read them.
3. Loudness: `"$FF" -hide_banner -nostats -i x.mp4 -af ebur128=framelog=quiet -f null - 2>&1 | grep -A 10 'Summary:' | grep -E 'I:|LRA:'`.
   Do not use `tail`: in ffmpeg 8.0.1 the summary is not at the end (test on
   2026-12-06).
   Make a waveform with `showwavespic` and Read it.
4. Fix and render again. Count only full renders and exports, not
   analysis passes or one-frame tests. Stop after 5 for one job and report.

## Known behavior

- **melt returns exit 0 and draws a black "INVALID" frame when a media file
  is missing.** Check inputs before, and frames after, every render.
- melt: `family=Helvetica` with `weight=700` renders regular. The default
  "Sans" font is missing.
- melt: a title attached with `-attach-cut` disappears during a `-mix`.
- melt's `mix` is a linear crossfade (a dip of about 2.5 dB).
- FilmCraft: a single `exec` on a reopened project fails with
  `no sequence is open`.
- FilmCraft: `seconds=` rounds (5.5 s became 137 frames).
- FilmCraft: with no handle, the transition holds the last frame.
- FilmCraft: `file.exportMedia` exits 1 on offline media.
- FilmCraft can leave a `.p.fcproj.lock` file. It is harmless.
