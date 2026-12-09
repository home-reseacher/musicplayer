# Music player (FFmpeg + PySide6)

## Installation
1. Python 3.9+ and `pip install PySide6`.
2. FFmpeg (ffmpeg, ffprobe). The "FFmpeg…" button: automatic (the `tools` folder
   next to `allplayer`, then PATH), `tools` only, PATH only, or your own folder.
   CD, Blu-ray, tracker and game music need a build with libcdio, libbluray,
   libopenmpt, libgme. On Windows take a "full" build and check the result.
3. A console MediaInfo (CLI) in `tools` or PATH is recommended: fast batch reading of tags
   and the "File information" window (right click). Without it the tags are read by ffprobe,
   and the information window is unavailable.
4. If needed, put there as well: sidplayfp for SID, vgmstream-cli for game formats, 7z for ISO files with contents.
5. `./install.sh` (installs the `allplayer` command into `~/.local/bin`), then `allplayer --check` and `allplayer`; without installing - `./allplayer`.
   If the interface sometimes freezes: run `allplayer --watchdog`; on a freeze `~/allplayer-hang.log`
   will record what the main thread was doing - send the file. The meter refresh rate is `METER_FPS` in settings.py.
   Interface self-test: `allplayer --selftest` (a window with temporary settings, a scenario, a layout check,
   screenshots) - creates `selftest.zip` with a report; send it if something looks wrong.

## Interface and languages
The language (Русский, English, Español, Deutsch, Français, 中文) is chosen in the top right corner.
Help (the "?" icon) and the manuals `docs/manual.<language>.md` exist in all six languages;
the interface texts are in `mplayer/i18n.py`, the manuals in `mplayer/manual.py`
(`python3 -m mplayer.manual` recreates the files in `docs`). Messages of external programs
and the "File information" window are not translated.
The top row holds icons (Files, Folder, Audio CD, Clear, FFmpeg, Components, Error log
with a green/red rim, Help). Load while reading tags: Min. / Avg. / Std.
Error log: "Save log" and "Clear log"; clearing the music list does not touch the log.
On the screen, the right part shows the title and MediaInfo details of the file being played, the left part shows the row count.
The "Playlist" button (after "Folder"): M3U/M3U8, PLS, XSPF, JSPF, WPL/ZPL, ASX/WAX/WVX, B4S, MPCPL
(FPL and network streams are not supported). "Highlight colour" (right of "Components") cycles the screen glow.
Five filters: ORC, VCS, CR, NRS, MP3AS (ffmpeg chains in `mplayer/effects.py`, the order is fixed).
Filter button: off -> green (defaults) -> yellow (changed parameters, if there were any; otherwise it turns off) -> off.
With "Expert mode" (the red button) pressed, a second press selects the filter: a red rim and the knob window
(2-3 parameters within ±50%). Pressing again, or another button, deselects: yellow if the knobs were changed, otherwise off.
The logic is in `mplayer/filterstate.py`. A change is heard after about 0.5 s.
Settings (filters, knobs, selective playback, source and folder, language, glow, window)
are saved on exit; the previous list is restored (except CDs).

## Control buttons
| Button | Short press | Hold | Rim |
|---|---|---|---|
| Back / Forward | previous / next track from the start | from 2 s: moves along the list, the selected one plays on release | orange |
| Wind back / Wind forward | beginning, middle and end of the previous / next track | from 3 s: winds the current track | yellow |
| Play | play / pause | - | green |

Shorter than the threshold means a press. If you move the cursor off the button before the threshold
and release, the action is cancelled. The fragment length is taken from the list 10 / 30 / 50 s. After the three
fragments, playback continues down the list in the normal mode.
If "Selective playback" is on, "Back" / "Forward" start a track
from the first selected fragment.

Wind speed (seconds of recording per second of holding): tune it with the
`[` and `]` keys or `allplayer --wind 20`, then write it into `WIND_SPEED`
in `mplayer/settings.py`. The hold thresholds and the picture change interval are there too.

## Short list and covers
The list view is fixed: number, title, artist, album and time, and a third of the
window is given to images: from the album folder and the subfolders Scans, Covers, Artwork, Arts,
Booklet, Posters, Сканы, Обложки, Афиши; for CD1/CD2 - also from the common folder.
If an album has no images, images one level up are used (the artist folder).
The colours of the design are collected in `mplayer/theme.py`.

The mouse wheel works only in the music list, on the filter knobs and on the volume control.

The "Repeat" and "Shuffle" buttons (before the "Selective playback" block) work as in hardware players and are independent: repeat - off / one (green) / list (yellow); shuffle - once per round, with endless list repeat; "Forward"/"Back" take both modes into account (`mplayer/order.py`).
The filters are in two columns of three (RG ORC / VCS CR / NRS MP3AS). RG is loudness levelling: it is switched
only in expert mode (a press turns it on and selects it - red rim, and the window shows a four-position
switch instead of knobs: R128 / DAN / DAN-L / CMP+DAN, DAN by default; pressing again turns it off); an RG that is on
but not selected is orange; in normal mode the stored state applies. The chains are in `mplayer/effects.py` (LOUD_MODES).
Two level meters (LED bars, `METER_STYLE="needle"` for needles; before the volume control): VU by default, PPM via the `METER` constant in
`mplayer/settings.py`. The file path tooltip in the list appears after `HOVER_SECONDS` (3 s). Image folders: Scans,
Covers, Artwork, Arts, Booklet, Posters and others, case-insensitive.
The interface scale is manual, `UI_SCALE` in settings.py (1.0 = 100%, 0.85 for 1366x768 laptops). The collapsed view is a button in the top row.
Multichannel recordings: `DOWNMIX` ("standard"/"voice"), and for headphones `HEADPHONES` ("crossfeed"/"earwax") in `mplayer/settings.py`.
`HEADPHONES = "hrir"` gives virtual speakers from an HRIR set (`HRIR_DIR`, `HRIR_EARS`, `HRIR_GAIN`).
Filters are switched without a break in the sound (`Engine.set_filters`). After launch, "Play" continues from the place
where the program was closed (`RESUME` in `mplayer/settings.py`). The widths of the covers window and the row-count window are set in `mplayer/settings.py` (ART_WIDTH, STATUS_WIDTH); the rest is shared by the list and the information window. On the first launch the window opens at its smallest width.
The time and volume indicators are stacked at the right edge between the time groove (above) and the volume groove (below).

## Features
- Selective playback: the beginning, middle and/or end of each track in the list,
  10, 30 or 50 seconds each. Overlapping fragments are merged.
- Volume 100% - the sound is unchanged; mono is copied into both channels without attenuation.
- `ffmpeg` decodes, QtMultimedia outputs the sound: volume and pause without a restart,
  the next track of the same rate follows without a gap.
- Output rate: source or a single one (44.1 / 48 / 96 / 192 kHz); the choice is remembered.
- Load while reading tags: "Quiet" (default: one thread, low priority,
  pauses), "Normal" (two threads, low priority), "Fast".
- The file list appears at once, tags are read in the background and cached
  in the file `.mplayer_cache.json` in the home folder.
- List of extensions: `mplayer/formats.py`.
- `.pcm` and `.raw` have no header and are played as 16 bit, 44100 Hz, stereo.
- Tags: ID3v1, ID3v2.2/2.3/2.4 (with cp1251 correction), others via ffprobe.
- CUE: single file, file per track, the EAC variant, BINARY/MOTOROLA, mixed-mode discs,
  embedded CUE; encodings UTF-8, UTF-16, cp1251, cp1252, cp932.
- Discs: audio CD, BIN+CUE images, CCD+IMG, NRG, Blu-ray (a BDMV folder or ISO).

## Limitations
- Copy-protected discs are not supported.
- MDS/MDF, CHD, CD+G (2448 sector) and cdrdao .toc are not supported.
- When the rate changes in "Source" mode, the output is reopened (a short pause).
- The output is always stereo: multichannel recordings are downmixed to two channels.
- SID files play for 3 minutes.

## If the sound differs from another program
`allplayer --compare file.mp3` writes to `player.wav` what the player sends to
the output, and compares it with mpg123 if it is installed.

On Linux, the "Output" list lets you choose ALSA (aplay) or PulseAudio (pacat)
instead of Qt.

## Tests
`python3 -m unittest discover -s tests`
