# Changelog

## Unreleased

- Added: recordings in `.ts`, `.m2ts`, `.avi` and `.flv` chunks are found in a folder and played, next to `.mp4`, `.mkv`, `.webm` and `.mov`. Contributed by [@zaytrillinaudio](https://github.com/zaytrillinaudio) in [#4](https://github.com/crisptech/puretech-player/pull/4).
- Added: start times are read from names like `20250304_140208.mp4` and `VID_20250304_140208.mp4`, as phones, dash cams and many recorders write them. Contributed by [@SarahGit345](https://github.com/SarahGit345) in [#8](https://github.com/crisptech/puretech-player/pull/8).
- Fixed: numbered clips without times in their names play in number order: `clip2.mp4` now comes before `clip10.mp4`. Lists given to `Source.from_files` keep their order. Contributed by [@SarahGit345](https://github.com/SarahGit345) in [#9](https://github.com/crisptech/puretech-player/pull/9).
- Changed: Pure Tech is now Crisp Tech. The license, author details and about text name Crisp Tech, and links point to github.com/crisptech, where the project now lives (old links still forward).

## 0.1.3 - 2026-11-12

- Fixed: no video played at all with an FFmpeg built without dav1d, the AV1 decoder (gyan.dev's essentials build, as Chocolatey installs it, and many Linux packages). The player asked every decoder for dav1d's `-max_frame_delay`, which such a build answers with "Unrecognized option" before reading a frame, so playback went straight to `ended`. The option is now given only to an FFmpeg that has dav1d (asked once per FFmpeg). On a GitHub runner with that build: 0 frames shown before, every frame after.

## 0.1.2 - 2026-11-12

- Fixed: a clip planned from a file whose keyframes are more than a second apart (cameras often use 2 to 4 s) ran to the end of the file instead of stopping at the out point, because ffprobe counts its scan from the keyframe it seeks to. With a keyframe every 3 s, a 4 to 8 s clip of a 12 s file planned to end at 12 s; it now ends at 8 s (tested; red before, green after).
- Fixed: each FFmpeg decoder a player stopped left its input pipe open until Python collected it, and Python warns about every one (an error in test suites that treat warnings as errors). The pipes are now closed as each decoder ends.
- Fixed: a damaged or unreadable chunk in a day folder stopped playback there. It is now skipped and the rest of the day plays (2 s good, one broken, 2 s good: both good chunks now play, where playback used to end after the first).
- Fixed: a file nothing can read, or a failure on the render thread (a lost graphics device, say), ended playback without a word. The player now goes to the `error` state with the reason, and `close()` still works.
- Fixed: resuming after a pause with the sound buffer full left the sound off for good. The sound card is now started again on resume.
- Fixed: `close()` called from a callback (on the render thread) waited on itself, and a player closed a sound engine its caller had passed in. Both fixed; the caller's engine is left for the caller.
- Fixed: when FFmpeg couldn't start, two pipes were left open on every try; now none are.

## 0.1.1 - 2026-10-30

- Fixed: after `Grid.step()`, `Grid.position` stayed at the time the grid paused instead of the frame on screen, and `play()` went on from there, so the picture froze until the clock caught up. Now the grid's clock moves to the frame the sound tile (or the first tile) steps to: after stepping 6 frames forward and 2 back, the position is exact (was 4 frames behind) and the next frame shows 36 to 55 ms after `play()` instead of 175 ms.

## 0.1.0 - 2026-10-30

- First version of the engine: plays a folder of chunked recordings (HH-MM-SS files in YYYY-MM-DD day folders) as one timeline, crossing from file to file without a pause and keeping sound continuous.
- Plays H.264, H.265, AV1 and H.266 through FFmpeg; a codec change between chunks just works.
- Drawn with Direct3D 11: FFmpeg sends YUV and the graphics card converts and scales it. Falls back to GDI by itself.
- Sound through WASAPI shared mode; the sound card's clock leads and the picture follows. Files without sound play on a steady clock.
- Speeds from 0.25x to 16x: sound up to 2x (pitch kept), frames thinned from 4x, keyframes only from 8x.
- Frame-accurate seeking that shows the keyframe at once and then the exact frame, also where FFmpeg's H.266 decoder starts late or a screen recording has no frame at the target, and stepping one frame forward or back (also across chunk boundaries).
- Gaps between recordings are reported, and skipped or waited through.
- Grid: several sources on one clock, sound from the one you pick.
- Lossless clip export (stream copy across chunks) that first tells you the real keyframe-snapped start and end.
- `demo.py` to open a folder and try it all; `tools/measure.py` to compare against ffplay.
- `warm_up()` starts Direct3D in the background when your app starts, and every view shares one device, so a video's first frame never waits for the graphics driver (about 200 ms).
- H.266 seeks start on the right keyframe, from a keyframe index each file gets in the background: the exact frame shows in 251 ms instead of 452 ms at 1080p30.
- Less memory: FFmpeg keeps one finished frame waiting instead of eight, and the player one queued frame instead of two (AV1 1080p30 135 to 112 MB, H.264 151 to 124 MB).
- Less CPU: FFmpeg's log is read by the frame reader between frames, and the sound thread wakes every 50 ms.
- Fixed: a seek that landed exactly on a keyframe could show the frame without reporting its time (`on_time`).
- Measured against ffplay 9.0.1 on 8 files (H.264, H.265, AV1, H.266 at 1080p30 and 720p15): lower or equal CPU on all 8 (H.264 1080p30 16.9% of a core against 21.9%, H.266 52.0% against 107.9%), less memory on 7 (H.264 1080p30 124 against 166 MB), faster seeks on 6 (29 to 54 ms against 41 to 64 ms), faster or equal first frame on all 8, no dropped frames, and 128 KB of Python against a 15.1 MB ffplay.exe. H.266 seeks (230 against 182 ms to the first picture) and H.266 1080p30 memory (732 against 713 MB) are still behind; the README has every number.
