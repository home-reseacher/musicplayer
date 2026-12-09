# Music Player - manual

## 1. Features
- Plays practically any audio format. FFmpeg is the decoding core; sound can be output through Qt, ALSA (aplay) or PulseAudio (pacat), as you choose.
- Reads ID3 tags (v1, v2.2, v2.3, v2.4, with cp1251 encoding errors corrected) and all kinds of CUE sheets: single file, file per track, EAC, embedded CUE, any encoding.
- Plays audio CDs, disc images (BIN+CUE, CCD+IMG, NRG, ISO) and unprotected Blu-ray discs.
- Gapless playback between tracks, selective playback mode with extra settings, winding, display of scans and posters (when available).
- The external programs used (ffmpeg, ffprobe, MediaInfo, sidplayfp, vgmstream-cli, 7z, cdparanoia) work "under the hood".

## 2. Quick start
Drag files or folders into the window or press the matching buttons on the top panel. A double click on a row or pressing Space starts playback.

## 3. Top panel icons
- **Files** - add files, CUE sheets and disc images.
- **Folder** - add a folder (with subfolders) or a Blu-ray disc (BDMV folder or ISO).
- **Audio CD** - play a disc from a drive (/dev/sr0, D: and so on).
- **Clear** - empty the list and stop playback.
- **FFmpeg** - path to FFmpeg: automatic, tools folder only, PATH only, custom folder. Only a working option is accepted.
- **Check components** - which external programs were found.
- **Error log** - the rim is green when there are no errors and red when there are. Opens the log (section 9).
- **Collapse / expand** - hides the settings and selective playback rows (the "Repeat" and "Shuffle" buttons stay), the artwork and the level meters: the window becomes narrower and lower, for small screens. If selective playback is on under the collapsed part, the button rim is red and the screen shows a reminder. On a small screen the view collapses by itself at the very first start; after that, manually only.
- **Help** - this manual.

The "Playlist" button (after "Folder") reads M3U, M3U8, PLS, XSPF, JSPF, WPL, ZPL, ASX, WAX, WVX, B4S and MPCPL lists; Windows paths and letter case are taken into account. The "Highlight colour" button (to the right of "Check components") cycles the glow: current (turquoise), dark cyan, red, violet, white, yellow. Languages in the language selector are shown by two letters.

## 4. Settings
- **Tag reading load:** *Min* (one thread, low priority, pauses; the PC stays responsive; default), *Mid* (two threads, low priority), *Std* (maximum speed). Tags are cached in the .mplayer_cache.json file in the home folder.
- **Output rate:** *Source* (each track at its own rate; a short pause when the rate changes) or one fixed rate of 44.1 - 192 kHz (everything is converted to a single rate, transitions without pauses).
- **Output:** Qt, ALSA (aplay) or PulseAudio (pacat) - the last two on Linux only.
- **Format:** 16-bit, 32-bit or float (floating point).
- **Language** of the interface; the choice is remembered.
- **Interface scale** (`UI_SCALE` in `mplayer/settings.py`): set manually: 1.0 is 100% (default), 0.85 is 85%, and so on; 0.85 suits 1366x768 laptops. Takes effect at start.
- Volume 100% - sound unchanged; below 100% the sound is attenuated on a quadratic scale (the value in dB is shown on the indicator).

## 5. Selective playback
Switch it on, tick the parts of the file (beginning, middle, end) and the length: 10, 15, 25, 30 or 50 s. The chosen parts of each piece are played; overlapping parts are merged. If the mode is on but no part is ticked, the piece plays whole at once and the switch turns itself off after 3 seconds. The Wind buttons use the same logic for one neighbouring piece.

## 6. Playback buttons
The buttons have no captions; tooltips appear on hover.

- **Previous / Next** (orange rim). A click plays the previous / next track. Holding for more than 2 s moves along the list (slowly at first, then faster); on release the selected row plays.
- **Wind back / Wind forward** (yellow rim). Held for less than 3 s: the beginning, middle and end of the previous / next piece play, then playback continues along the list. Held for more than 3 s: winding through the current piece while the button is held.
- **Play / pause** (green rim), **Stop** (no rim).
- If you move the cursor off a button to its edge and release it, the current action is cancelled.
- The winding speed is tuned with the [ and ] keys or by starting allplayer --wind 20; the permanent value is WIND_SPEED in mplayer/settings.py.

## 7. Filter buttons
Six filters: RG (Replay Gain, EBU R128), ORC (Old Recording Cleaner), VCS (Vinyl Crackles Softener), CR (Cassette Restoration), NRS (Noisy Recording Salvage), MP3AS (MP3 Artifact Softener). The ffmpeg chain is built in the fixed order RG, ORC, VCS, CR, NRS, MP3AS; the buttons can be pressed in any order. A button has four positions. 1) Off. 2) One press - on, green glow (default parameters). 3) A second press - yellow glow: on with changed parameters (if they were changed now or earlier; otherwise the filter switches off). 4) With the "Expert mode" button pressed (the half-sunk red button under the "Next" button, its caption to the left) the second press selects the filter: red glow and the window of controls (changed parameters apply if there are any, otherwise the defaults). Pressing the selected filter again or pressing another button drops the selection: the glow turns yellow if the parameters were changed, otherwise the filter switches off. The "Expert mode" button works like a shutter: when pressed, the shutter over the control window slides left. While no filter is selected, the window shows a warning ("at your own risk"); selecting a filter replaces it with the controls like a drum turning from top to bottom. The window shows 2-3 parameters within ±50% of the usual ones; a change is heard after about half a second.

## 8. Screen, clock and volume
- On the left of the screen: the number of rows in the list, tag reading progress, the error count and messages.
- On the right: artist and title, and below them MediaInfo details: format, lossy / lossless, sample rate, bit depth, channels, bitrate and mode (VBR/CBR), file size; album, track number, year, genre, encoder; the current output rate and format.
- The time and volume indicators are styled like the screen and sit in the lower right part of the window. The time fader can be dragged or its groove clicked; the volume changes with the fader or the mouse wheel.

All settings (filters and knobs, selective playback, source and folder, language, highlight, window size) are saved on exit; the previous list is restored, except CDs.

The "Repeat" and "Shuffle" buttons (before the "Selective playback" block) work like on hardware players and do not interfere with each other. "Repeat" cycles: off, one piece (green glow), the whole list or disc (yellow glow). "Shuffle" (green glow): each piece plays once per round, and after the round playback stops; together with repeat list the rounds go on without stopping. Repeat one has priority over shuffle. "Next" and "Previous" respect both modes: with repeat list, "Next" on the last piece goes to the first; in shuffle order, "Previous" returns to the previously played piece.

The filter buttons stand in two columns of three: RG and ORC, VCS and CR, NRS and MP3AS. RG is volume levelling. It can be switched only with "Expert mode" on: a press switches RG on and selects it (red glow, the control in the window is a four-position switch), a second press switches this filter off; an RG that is on but not selected is marked with orange glow. The positions: 1/R128 - the EBU R128 standard (loudnorm), levels the whole recording; 2/DAN - dynamic normalisation (dynaudnorm), the best compromise, default; 3/DAN-L - the same, gentler; 4/CMP+DAN - compressor plus dynamic normalisation, the strongest levelling. The tooltips of the positions appear on hover.

The two level meters (L and R; LED bars by default, needles are switched on with the METER_STYLE constant in `mplayer/settings.py`) show the level before the volume control: by default the classic VU (average, inertia about 300 ms); the peak PPM is switched on with the METER constant in `mplayer/settings.py`. The scale colour does not depend on the screen glow.

The tooltip with the full file path in the list appears after 3 seconds, while the cursor rests on a row (HOVER_SECONDS in `mplayer/settings.py`).

Multichannel recordings are mixed down to stereo; the DOWNMIX constant in `mplayer/settings.py`: "standard" - ordinary downmix, "voice" - louder centre (clearer voice).

For headphones, HEADPHONES: "crossfeed" (partial mixing of the channels) or "earwax" (widening of the image); off by default. Takes effect from the next track. "hrir" - virtual speakers (a special adjustment based on a database of psychoacoustic data): HRIR_DIR is the folder with files like `*_distcm_300_el_0_az_30.wav`. Use the anechoic version. HRIR_EARS - the channel numbers of the left and right ear in the file (0 and 1 by default), HRIR_GAIN - gain, dB. Stereo plays as two speakers at ±30°, multichannel recordings as 5.1. For headphones only.

Filters change on the fly without a break in the sound: the change is heard after about half a second. On the next start playback continues from the place where the program was closed (RESUME in `mplayer/settings.py`).

## 9. Error log
Shows reading and playback errors. The button glow is red when there are errors in the log. **Save log** writes it to a text file. **Clear log** deletes the entries from the log, and the button glow turns green. Clearing the music list does not clear the log.

## 10. List view
- **List** (fixed view): #, title, artist, album, time; the right third of the window shows disc scans and posters of the current album or artist. They are searched for in the album folder and in the subfolders Scans, Covers, Artwork, Arts, Booklet, Posters, Сканы, Обложки, Афиши; for CD1/CD2 also one level up; if the album has no pictures, in the artist folder. One picture is shown still, several change every 10 s (a click turns them manually).
- Right click on a row: "Play" and "File information" (the full MediaInfo report).

## 11. Hotkeys
Space - play / pause. *[* and *]* - winding speed. A double click plays the selected piece. The mouse wheel works only in the music list, on the filter knobs and on the volume control.

## 12. Limitations
- Copy-protected discs are not supported. MDS/MDF, CHD, CD+G and cdrdao .toc are not supported.
- The output is always stereo: multichannel recordings are mixed down to two channels. SID files play for 3 minutes.
- Messages of external programs and the "File information" window are not translated.
