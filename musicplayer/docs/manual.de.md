# Musikplayer - Handbuch

## 1. Funktionen
- Spielt praktisch jedes Audioformat. Den Decoder-Kern bildet FFmpeg; der Ton kann wahlweise über Qt, ALSA (aplay) oder PulseAudio (pacat) ausgegeben werden.
- Liest ID3-Tags (v1, v2.2, v2.3, v2.4, mit Korrektur von cp1251-Kodierungsfehlern) und alle Arten von CUE: eine Datei, Datei pro Titel, EAC, eingebettetes CUE, beliebige Kodierungen.
- Spielt Audio-CDs, Disc-Abbilder (BIN+CUE, CCD+IMG, NRG, ISO) und ungeschützte Blu-ray-Discs.
- Lückenlose Wiedergabe zwischen den Titeln, Modus der Auswahlwiedergabe mit zusätzlichen Einstellungen, Spulen, Anzeige von Scans und Postern (falls vorhanden).
- Die verwendeten externen Programme (ffmpeg, ffprobe, MediaInfo, sidplayfp, vgmstream-cli, 7z, cdparanoia) arbeiten „unter der Haube“.

## 2. Schnellstart
Ziehen Sie Dateien oder Ordner in das Fenster oder drücken Sie die entsprechenden Tasten der oberen Leiste. Ein Doppelklick auf eine Zeile oder die Leertaste startet die Wiedergabe.

## 3. Symbole der oberen Leiste
- **Dateien** - Dateien, CUE und Disc-Abbilder hinzufügen.
- **Ordner** - Ordner (mit Unterordnern) oder Blu-ray-Disc (BDMV-Ordner oder ISO) hinzufügen.
- **Audio-CD** - Disc aus dem Laufwerk spielen (/dev/sr0, D: usw.).
- **Leeren** - Liste leeren und Wiedergabe stoppen.
- **FFmpeg** - Pfad zu FFmpeg: automatisch, nur Ordner tools, nur PATH, eigener Ordner. Nur eine funktionierende Variante wird akzeptiert.
- **Komponenten prüfen** - welche externen Programme gefunden wurden.
- **Fehlerprotokoll** - der Rand ist grün ohne Fehler, rot bei Fehlern. Öffnet das Protokoll (Abschnitt 9).
- **Ein- / ausklappen** - blendet die Zeilen für Einstellungen und Auswahlwiedergabe (die Tasten „Wiederholen“ und „Zufall“ bleiben), die Cover und die Pegelanzeigen aus: das Fenster wird schmaler und niedriger, für kleine Bildschirme. Ist unter dem eingeklappten Teil die Auswahlwiedergabe eingeschaltet, ist der Rand der Taste rot, und die Anzeige zeigt einen Hinweis. Auf einem kleinen Bildschirm klappt die Ansicht beim allerersten Start von selbst ein; danach nur von Hand.
- **Hilfe** - dieses Handbuch.

Die Taste „Wiedergabeliste“ (nach „Ordner“) liest Listen im Format M3U, M3U8, PLS, XSPF, JSPF, WPL, ZPL, ASX, WAX, WVX, B4S und MPCPL; Windows-Pfade und Groß-/Kleinschreibung werden berücksichtigt. Die Taste „Leuchtfarbe“ (rechts von „Komponenten prüfen“) schaltet das Leuchten der Reihe nach um: aktuell (türkis), dunkles Cyan, Rot, Violett, Weiß, Gelb. Die Sprachen im Auswahlfeld sind mit zwei Buchstaben bezeichnet.

## 4. Einstellungen
- **Last beim Tag-Lesen:** *Min.* (ein Thread, niedrige Priorität, Pausen; der PC bleibt flüssig; Standard), *Mittel* (zwei Threads, niedrige Priorität), *Std.* (maximale Geschwindigkeit). Tags werden in der Datei .mplayer_cache.json im Home-Ordner zwischengespeichert.
- **Ausgabefrequenz:** *Original* (jeder Titel mit eigener Frequenz; kurze Pause beim Wechsel) oder eine feste Frequenz von 44,1 - 192 kHz (alles wird auf eine Frequenz umgerechnet, Übergänge ohne Pausen).
- **Ausgabe:** Qt, ALSA (aplay) oder PulseAudio (pacat) - die letzten beiden nur unter Linux.
- **Format:** 16 Bit, 32 Bit oder float (Gleitkomma).
- **Sprache** der Oberfläche; die Wahl wird gespeichert.
- **Skalierung der Oberfläche** (`UI_SCALE` in `mplayer/settings.py`): von Hand einzustellen: 1.0 ist 100% (Standard), 0.85 ist 85% usw.; 0.85 passt für Laptops mit 1366x768. Wirkt beim Start.
- Lautstärke 100% - Ton unverändert; unter 100% wird der Ton quadratisch abgeschwächt (der Wert in dB steht auf der Anzeige).

## 5. Auswahlwiedergabe
Schalter einschalten, die Teile der Datei (Anfang, Mitte, Ende) und die Dauer wählen: 10, 15, 25, 30 oder 50 s. Von jedem Stück werden die gewählten Teile gespielt; sich überschneidende Teile werden zusammengefasst. Ist der Modus eingeschaltet, aber kein Teil angehakt, wird das Stück sofort vollständig gespielt, und der Schalter schaltet sich nach 3 Sekunden selbst aus. Die Spultasten verwenden dieselbe Logik für ein benachbartes Stück.

## 6. Wiedergabetasten
Die Tasten haben keine Beschriftung; Tooltips erscheinen beim Darüberfahren.

- **Zurück / Weiter** (oranger Rand). Klick: vorheriger / nächster Titel. Länger als 2 s halten: Bewegung durch die Liste (erst langsam, dann schneller); beim Loslassen wird die gewählte Zeile gespielt.
- **Zurückspulen / Vorspulen** (gelber Rand). Kürzer als 3 s: Anfang, Mitte und Ende des vorherigen / nächsten Stücks werden gespielt, dann geht die Wiedergabe in der Liste weiter. Länger als 3 s: Spulen durch das aktuelle Stück, solange die Taste gehalten wird.
- **Wiedergabe / Pause** (grüner Rand), **Stopp** (ohne Rand).
- Fährt man mit dem Zeiger über den Rand der Taste hinaus und lässt sie los, wird die laufende Aktion abgebrochen.
- Die Spulgeschwindigkeit stellt man mit den Tasten [ und ] oder durch den Start mit allplayer --wind 20 ein; der feste Wert ist WIND_SPEED in mplayer/settings.py.

## 7. Filtertasten
Sechs Filter: RG (Replay Gain, EBU R128), ORC (Old Recording Cleaner), VCS (Vinyl Crackles Softener), CR (Cassette Restoration), NRS (Noisy Recording Salvage), MP3AS (MP3 Artifact Softener). Die ffmpeg-Kette wird in der festen Reihenfolge RG, ORC, VCS, CR, NRS, MP3AS aufgebaut; die Tasten lassen sich in beliebiger Reihenfolge drücken. Eine Taste hat vier Stellungen. 1) Aus. 2) Ein Druck - an, grünes Leuchten (Standardparameter). 3) Zweiter Druck - gelbes Leuchten: an mit geänderten Parametern (wenn sie jetzt oder früher geändert wurden; sonst wird der Filter ausgeschaltet). 4) Bei gedrückter Taste „Expertenmodus“ (die halb versenkte rote Taste unter der Taste „Weiter“, die Beschriftung links davon) wählt der zweite Druck den Filter: rotes Leuchten und das Fenster mit den Reglern (es gelten die geänderten Parameter, falls vorhanden, sonst die Standardwerte). Erneutes Drücken des gewählten Filters oder Drücken einer anderen Taste hebt die Wahl auf: das Leuchten wird gelb, wenn die Parameter geändert wurden, sonst wird der Filter ausgeschaltet. Die Taste „Expertenmodus“ wirkt wie ein Rollladen: beim Drücken fährt die Blende über dem Reglerfenster nach links. Solange kein Filter gewählt ist, zeigt das Fenster einen Warnhinweis („auf eigene Gefahr“); bei der Wahl eines Filters wird er wie von einer sich drehenden Trommel von oben nach unten durch die Regler ersetzt. Das Fenster zeigt 2-3 Parameter im Bereich von ±50% der üblichen; eine Änderung ist nach etwa einer halben Sekunde zu hören.

## 8. Anzeige, Uhr und Lautstärke
- Links in der Anzeige: Zeilenzahl der Liste, Fortschritt beim Tag-Lesen, Fehlerzahl und Meldungen.
- Rechts: Interpret und Titel, darunter MediaInfo-Angaben: Format, verlustbehaftet / verlustfrei, Abtastrate, Bittiefe, Kanäle, Bitrate und Modus (VBR/CBR), Dateigröße; Album, Titelnummer, Jahr, Genre, Encoder; aktuelle Ausgabefrequenz und aktuelles Ausgabeformat.
- Zeit- und Lautstärkeanzeige sind wie ein Bildschirm gestaltet und befinden sich im unteren rechten Teil des Fensters. Den Zeitregler kann man ziehen oder in die Rinne klicken; die Lautstärke ändert sich mit dem Regler oder dem Mausrad.

Alle Einstellungen (Filter und Regler, Auswahlwiedergabe, Quelle und Ordner, Sprache, Leuchtfarbe, Fenstergröße) werden beim Beenden gespeichert; die Liste des letzten Starts wird wiederhergestellt, außer CDs.

Die Tasten „Wiederholen“ und „Zufall“ (vor dem Block „Auswahlwiedergabe“) arbeiten wie bei Hardware-Playern und stören einander nicht. „Wiederholen“ schaltet im Kreis: aus, ein Stück (grünes Leuchten), ganze Liste oder Disc (gelbes Leuchten). „Zufall“ (grünes Leuchten): jedes Stück wird einmal pro Runde gespielt, nach der Runde hält die Wiedergabe an; zusammen mit der Listenwiederholung laufen die Runden ohne Halt weiter. Die Wiederholung eines Stücks hat Vorrang vor der Zufallsreihenfolge. „Weiter“ und „Zurück“ beachten beide Modi: bei Listenwiederholung springt „Weiter“ vom letzten Stück zum ersten; in der Zufallsreihenfolge führt „Zurück“ zum zuvor gespielten Stück.

Die Filtertasten stehen in zwei Spalten zu je drei: RG und ORC, VCS und CR, NRS und MP3AS. RG ist die Lautstärkeangleichung. Sie lässt sich nur bei eingeschaltetem „Expertenmodus“ schalten: ein Druck schaltet RG ein und wählt es (rotes Leuchten, das Bedienelement im Fenster ist ein Schalter mit vier Stellungen), ein zweiter Druck schaltet diesen Filter aus; ein eingeschaltetes, aber nicht gewähltes RG ist durch orangefarbenes Leuchten gekennzeichnet. Die Stellungen: 1/R128 - Standard EBU R128 (loudnorm), gleicht die ganze Aufnahme an; 2/DAN - dynamische Normalisierung (dynaudnorm), der beste Kompromiss, Standard; 3/DAN-L - dasselbe, schonender; 4/CMP+DAN - Kompressor plus dynamische Normalisierung, die stärkste Angleichung. Die Tooltips der Stellungen erscheinen beim Darüberfahren.

Die zwei Pegelanzeigen (L und R; standardmäßig LED-Balken, Zeiger werden mit der Konstante METER_STYLE in `mplayer/settings.py` eingeschaltet) zeigen den Pegel vor dem Lautstärkeregler: standardmäßig das klassische VU (Mittelwert, Trägheit etwa 300 ms); das Spitzen-PPM wird mit der Konstante METER in `mplayer/settings.py` eingeschaltet. Die Farbe der Skala hängt nicht vom Leuchten des Bildschirms ab.

Der Tooltip mit dem vollständigen Dateipfad in der Liste erscheint nach 3 Sekunden, wenn der Zeiger ruhig auf einer Zeile steht (HOVER_SECONDS in `mplayer/settings.py`).

Mehrkanalaufnahmen werden zu Stereo gemischt; Konstante DOWNMIX in `mplayer/settings.py`: „standard“ - übliche Abmischung, „voice“ - lauterer Center (Stimme verständlicher).

Für Kopfhörer HEADPHONES: „crossfeed“ (teilweise Mischung der Kanäle) oder „earwax“ (Verbreiterung des Klangbildes); standardmäßig aus. Wirkt ab dem nächsten Titel. „hrir“ - virtuelle Lautsprecher (eine spezielle Anpassung auf Grundlage einer Datenbank psychoakustischer Daten): HRIR_DIR ist der Ordner mit Dateien wie `*_distcm_300_el_0_az_30.wav`. Nehmen Sie die anechoic-Version (schalltot). HRIR_EARS - Kanalnummern des linken und rechten Ohrs in der Datei (standardmäßig 0 und 1), HRIR_GAIN - Verstärkung, dB. Stereo wird als zwei Lautsprecher bei ±30° gespielt, Mehrkanalaufnahmen als 5.1. Nur für Kopfhörer.

Filter werden im Betrieb ohne Unterbrechung des Tons gewechselt: die Änderung ist nach etwa einer halben Sekunde zu hören. Beim nächsten Start setzt die Wiedergabe an der Stelle fort, an der das Programm geschlossen wurde (RESUME in `mplayer/settings.py`).

## 9. Fehlerprotokoll
Zeigt Fehler beim Lesen und bei der Wiedergabe. Das Leuchten der Taste ist rot, wenn Fehler im Protokoll stehen. **Protokoll speichern** schreibt es in eine Textdatei. **Protokoll leeren** löscht die Einträge, das Leuchten der Taste wird grün. Das Leeren der Musikliste leert das Protokoll nicht.

## 10. Listenansicht
- **Liste** (feste Ansicht): Nr., Titel, Interpret, Album, Dauer; das rechte Drittel des Fensters zeigt Disc-Scans und Poster des aktuellen Albums oder Interpreten. Sie werden im Albumordner und in den Unterordnern Scans, Covers, Artwork, Arts, Booklet, Posters, Сканы, Обложки, Афиши gesucht; bei CD1/CD2 auch eine Ebene höher; hat das Album keine Bilder, im Interpretenordner. Ein Bild steht still, mehrere wechseln alle 10 s (ein Klick blättert von Hand).
- Rechtsklick auf eine Zeile: „Abspielen“ und „Dateiinformationen“ (vollständiger MediaInfo-Bericht).

## 11. Tastenkürzel
Leertaste - Wiedergabe / Pause. *[* und *]* - Spulgeschwindigkeit. Doppelklick - das gewählte Stück spielen. Das Mausrad wirkt nur in der Musikliste, an den Filterreglern und am Lautstärkeregler.

## 12. Einschränkungen
- Kopiergeschützte Discs werden nicht unterstützt. MDS/MDF, CHD, CD+G und cdrdao-.toc werden nicht unterstützt.
- Die Ausgabe ist immer Stereo: Mehrkanalaufnahmen werden auf zwei Kanäle gemischt. SID-Dateien spielen 3 Minuten.
- Meldungen externer Programme und das Fenster „Dateiinformationen“ werden nicht übersetzt.
