---
name: sage-cap
description: How to record the screen or one window to a local file and export it to MP4, GIF, or MOV with the user's Cap app (cap-cli). Use only when the user asked for a recording. Local only; never upload or share. Not for video editing after export.
---

# Cap screen recording

The user's Cap app has a local CLI, `cap-cli`. Use it to record the screen or
one window and export the recording to MP4, GIF, or MOV. Do not edit video
after export with this skill (use sage-video-editor).

## Rules

- Do not edit project source code.
- Do not install, update, or build anything.
- Print only the fields that you need.

## Privacy rules

- Record only when the user asked for a recording. A screen recording can
  show private data from any open app.
- Always set `--duration` (default 10 s; ask the user before you go above
  300 s). Never leave a detached recording running: if you use `--detach`,
  run `record stop` and check `record status` before you report.
- Do not capture the microphone (`--mic`), the camera (`--camera`), or
  system audio (`--system-audio`) unless the user asked for that input.
- Prefer one window (`--window ID`) over a whole screen when the user
  names an app. `record windows --json` shows window titles, which can be
  private: print only the id and app name that you need.
- Cap also saves `cursor.json` and `keyboard.bin` (pressed keys, for its
  key overlay) in `content/segments/*/`. Keys typed during a recording,
  including passwords, can be in `keyboard.bin`. Do not read these files.
  Tell the user their sizes, and warn the user not to type secrets while
  Cap records. Delete the `.cap` folder after export only if the user
  asked.
- Do not open, read, screenshot, or describe the frames of a recording
  unless the user asked. Check files by their metadata
  (`project validate`, `ffprobe`).
- Never upload or share a recording.
- Never run these commands: `upload`, `auth`, `account`, `organizations`,
  `library`, `caps`, `notifications`, `analytics`, `developers`, `jobs`,
  `update`, `agents`, `mcp`. They use the Cap cloud account, change the app,
  or share data.

## Preconditions

- The CLI is `/Applications/Cap.app/Contents/MacOS/cap-cli` (it is not on
  `PATH`). Set `C=/Applications/Cap.app/Contents/MacOS/cap-cli` in each Bash
  call. Run `"$C" version` and expect `cap 0.6.`. If it is missing or
  another version, stop and tell the user.
- Run `"$C" doctor --json` and check `permissions.screenRecording` is
  `granted` and `captureReady` is `true`. If not, stop and tell the user:
  "Turn on iTerm2 in System Settings > Privacy & Security > Screen & System
  Audio Recording." Do not try to change permissions.

## Files

- Write only to the output folder that the user names. If the user names
  none, use `~/Projects/sage-agent/cap-output/<short-job-name>/`. Make it
  with `mkdir -p` if it does not exist.
- `--path` must be a new `.cap` folder that does not exist yet. Without
  `--path`, Cap writes to the current directory.

## Commands

Set `C=/Applications/Cap.app/Contents/MacOS/cap-cli`.

- Targets: `"$C" record screens --json` (id `1` was the built-in display in
  the test), `"$C" record windows --json`.
- Record: `"$C" record start --screen 1 --duration 5 --fps 30 --path OUT/name.cap --json 2>&1 | tail -1`
  → `{"type":"stopped","path":"...","recordingMetaExists":true}`. The
  command writes many ffmpeg log lines to stderr: keep only the last line.
- Check: `"$C" project validate OUT/name.cap --json` → `"valid": true`,
  `durationSeconds`.
- Export: `"$C" export OUT/name.cap -o OUT/name.mp4 --json 2>&1 | grep -E '"type":"(Completed|Error)"'`.
  Options: `--format mp4|gif|mov`, `--fps`, `--resolution WxH`,
  `--quality maximum|social|web|potato` (MP4 only; it changes the bit rate,
  not the frame size). Always set `--fps` to the recorded rate: without it,
  MP4 export uses 60 fps and repeats frames. `--resolution` is a maximum
  box: Cap keeps the aspect ratio (864x540 gave 836x540).
- Verify: `ffprobe -v error -show_entries format=format_name,duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate,nb_frames -of compact OUT/name.mp4`.
  Read `avg_frame_rate`, not `r_frame_rate` (the source reports 120/1).
- Status: `"$C" record status --json` returns `[]` when nothing records.

## Known behavior (from the install test, 2026-12-04, Cap 0.6.3)

- A 3 s recording of screen 1 at 15 fps took 3.9 s; export to MP4 took
  2.0 s. Output: H.264 1672x1080, 15 fps, 2.93 s, 864 KB, plus an AAC
  track (silent, because no audio input was on). The `.cap` folder was
  5.7 MB.
- Worker test: 4 s at 20 fps of screen 1 (3456x2234) gave a 9.1 MB `.cap`;
  MP4 export 1.3 s (1672x1080, the studio-mode default frame size), GIF
  export 0.5 s.
- `doctor` warns that the `cap` shim is not installed and shows
  `cap-exporter` as not present. Export works anyway; ignore both.
- Screen Recording permission belongs to iTerm2, the app that runs Claude
  Code. In another terminal, the permission check fails.
- zsh does not split words in `$var`: `set -- $var`, `for x in $list`, and
  `$CMD args` do not split. Quote `"$C"`. Never use `path` as a variable
  name: in zsh it overwrites `PATH`.

## Report to the user

Keep it short and keep the evidence:

1. What was captured (screen or window id, duration, fps) and which inputs
   were on (microphone, camera, system audio: each on or off).
2. Each file written: path, format, duration, resolution, size.
3. The validate and export results.
4. The sizes of `cursor.json` and `keyboard.bin`, and the warning not to
   type secrets while Cap records.
5. Anything that failed, and anything that you did not do because of the
   rules.
