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
