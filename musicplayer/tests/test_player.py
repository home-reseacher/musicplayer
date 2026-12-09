import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from mplayer import (artwork, hrir, selftest, meter, spatial, compare, effects, filterstate, order, i18n, manual, playlists, theme, cue, engine, library, loader, mediainfo, pipe_output,
                     preview, settings, tags, tools, transport)


class FakeOutput:
    """Заменяет звуковую карту: «проигрывает» буфер по частям и всё запоминает."""
    def __init__(self):
        self.data, self.queue, self.opens, self.volume, self.paused = bytearray(), 0, 0, 0, False

    def open(self, rate):
        self.opens += 1
        self.queue = 0
        return rate, "s16le"

    def write(self, data):
        self.data += data
        self.queue += len(data)
        return len(data)

    def free(self):
        return 65536 - self.queue

    def buffered(self):
        return self.queue

    def play_some(self):
        if not self.paused:
            self.queue = max(0, self.queue - 32768)

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def set_volume(self, value):
        self.volume = value

    def close(self):
        self.queue = 0


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def sine(path, seconds=6):
    ffmpeg("-f", "lavfi", "-i", f"sine=duration={seconds}", "-ac", "2", "-ar", "48000" if str(path).endswith("opus") else "44100", str(path))


def syncsafe(n):
    return bytes((n >> s) & 127 for s in (21, 14, 7, 0))


def id3v2(version, frames):
    body = b""
    for name, data in frames:
        if version == 2:
            body += name + len(data).to_bytes(3, "big") + data
        else:
            size = syncsafe(len(data)) if version == 4 else len(data).to_bytes(4, "big")
            body += name + size + b"\0\0" + data
    return b"ID3" + bytes((version, 0, 0)) + syncsafe(len(body)) + body


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, text, encoding="utf-8"):
        (self.dir / name).write_bytes(text.encode(encoding))
        return self.dir / name

    def drive(self, player, until=lambda: False, limit=15):
        started, state = time.monotonic(), "playing"
        while state == "playing" and not until():
            state = player.poll()
            player.output.play_some()
            self.assertLess(time.monotonic() - started, limit)
            time.sleep(0.001)
        return state

    def make(self, next_of=lambda t: None):
        player = engine.Engine(FakeOutput(), next_of)
        self.addCleanup(player.stop)
        return player

    def play_through(self, track):
        """Играет дорожку до конца и возвращает число секунд выданного звука."""
        player = self.make()
        player.play(track)
        self.assertEqual(self.drive(player), "finished")
        return len(player.output.data) / (player.rate * 4)


class Tags(Base):
    def test_id3v2_all_versions(self):
        for version, name in ((2, b"TT2"), (3, b"TIT2"), (4, b"TIT2")):
            for data in (b"\x00" + "Привет мир".encode("cp1251"),
                         b"\x01" + "Привет мир".encode("utf-16")):
                got = tags.read_id3v2(io.BytesIO(id3v2(version, [(name, data)])))
                self.assertEqual(got["title"], "Привет мир", version)

    def test_latin1_kept(self):
        got = tags.read_id3v2(io.BytesIO(id3v2(3, [(b"TPE1", b"\0" + "Motörhead".encode("latin-1"))])))
        self.assertEqual(got["artist"], "Motörhead")

    def test_long_v24_frame(self):
        title = b"\x03" + b"a" * 300
        got = tags.read_id3v2(io.BytesIO(id3v2(4, [(b"TIT2", title), (b"TALB", b"\x03x")])))
        self.assertEqual((len(got["title"]), got["album"]), (300, "x"))

    def test_id3v1_in_real_mp3(self):
        mp3 = self.dir / "a.mp3"
        ffmpeg("-f", "lavfi", "-i", "sine=duration=1", "-write_id3v2", "0",
               "-id3v2_version", "0", str(mp3))
        block = (b"TAG" + "Песня".encode("cp1251").ljust(30, b"\0") + "Кино".encode("cp1251").ljust(30, b"\0")
                 + b"\0" * 30 + b"1988" + b"\0" * 29 + bytes((3, 17)))
        with open(mp3, "ab") as f:
            f.write(block)
        t = library.scan(mp3)[0]
        self.assertEqual((t.title, t.artist, t.number, t.genre), ("Песня", "Кино", "3", "Rock"))


class Cue(Base):
    def test_single_file_cp1251_and_playback(self):
        sine(self.dir / "album.flac")
        path = self.write("album.cue", 'PERFORMER "Группа Крови"\nTITLE "Лучшие песни"\n'
                          'FILE "album.wav" WAVE\n TRACK 01 AUDIO\n  TITLE "Первая песня"\n'
                          '  INDEX 01 00:00:00\n TRACK 02 AUDIO\n  TITLE "Вторая песня"\n'
                          '  INDEX 00 00:01:00\n  INDEX 01 00:02:00\n', "cp1251")
        found = library.scan(self.dir)  # в CUE указан wav, на диске flac
        self.assertEqual([t.title for t in found], ["Первая песня", "Вторая песня"])
        self.assertEqual([(t.start, round(t.length)) for t in found], [(0, 2), (2, 4)])
        self.assertEqual(cue.load(path)[0].artist, "Группа Крови")
        self.assertAlmostEqual(self.play_through(found[0]), 2, delta=0.01)
        self.play_through(found[1])

    def test_eac_noncompliant_utf16(self):
        sine(self.dir / "1.wav", 3)
        sine(self.dir / "2.wav", 3)
        path = self.write("a.cue", 'FILE "1.wav" WAVE\nTRACK 01 AUDIO\nINDEX 01 00:00:00\n'
                          'TRACK 02 AUDIO\nINDEX 00 00:02:00\nFILE "2.wav" WAVE\n'
                          'INDEX 01 00:00:00\n', "utf-16")
        a, b = cue.load(path)
        self.assertEqual((Path(a.path).name, Path(b.path).name), ("1.wav", "2.wav"))
        self.assertEqual((b.start, round(b.length)), (0, 3))

    def test_binary_mixed_mode(self):
        data = b"\0" * (150 * 2048)
        audio = b"\1\0" * (2352 // 2 * 150)
        (self.dir / "d.bin").write_bytes(data + audio)
        path = self.write("d.cue", 'FILE "d.bin" BINARY\nTRACK 01 MODE1/2048\nINDEX 01 00:00:00\n'
                          'TRACK 02 AUDIO\nINDEX 01 00:02:00\n')
        (t,) = cue.load(path)
        self.assertEqual(t.options["begin"], len(data))
        self.assertAlmostEqual(t.length, 2.0)
        self.play_through(t)

    def test_embedded(self):
        sheet = ('FILE "x.wav" WAVE\n TRACK 01 AUDIO\n  INDEX 01 00:00:00\n'
                 ' TRACK 02 AUDIO\n  INDEX 01 00:01:00\n')
        ffmpeg("-f", "lavfi", "-i", "sine=duration=3", "-metadata", f"CUESHEET={sheet}",
               str(self.dir / "e.flac"))
        self.assertEqual(len(library.scan(self.dir / "e.flac")), 2)


class Images(Base):
    def test_ccd(self):
        (self.dir / "c.img").write_bytes(b"\0" * 2352 * 150)
        path = self.write("c.ccd", "[Entry 0]\nPoint=0x01\nControl=0x00\nPLBA=0\n"
                          "[Entry 1]\nPoint=0x02\nControl=0x00\nPLBA=75\n")
        self.assertEqual([t.length for t in library.scan(path)], [1.0, 1.0])

    def test_nrg_synthetic(self):
        audio = b"\0" * 2352 * 75
        entry = b"\0" * 12 + struct.pack(">H", 2352) + b"\x07\0\0\0" + struct.pack(">QQQ", 0, 0, len(audio))
        chunk = b"\0" * 22 + entry
        nrg = (audio + b"DAOX" + struct.pack(">I", len(chunk)) + chunk + b"END!\0\0\0\0"
               + b"NER5" + struct.pack(">Q", len(audio)))
        (self.dir / "n.nrg").write_bytes(nrg)
        (t,) = library.scan(self.dir / "n.nrg")
        self.assertEqual(t.length, 1.0)
        self.play_through(t)


class Loading(Base):
    def test_names_first_then_tags_then_cache(self):
        for i in range(20):
            sine(self.dir / f"{i:02}.mp3", 1)
        (self.dir / "bad.cue").write_text('FILE "none.wav" WAVE\nTRACK 01 AUDIO\nINDEX 01 00:00:00')
        cache = self.dir / "cache.json"
        for attempt in (1, 2):
            source = loader.Loader(loader.Cache(cache))
            source.add([self.dir])
            rows, done, errors = [], [], []
            while len(done) < 20 or not errors:
                event = source.events.get(timeout=20)
                if event[0] == "rows":
                    rows += event[1]
                elif event[0] == "done":
                    done += event[2]
                else:
                    errors.append(event[1])
            source.close()
            self.assertEqual(len(rows), 20)
            self.assertTrue(all(t.length > 0.9 and t.rate == 44100 for t in done))
        self.assertEqual(len(loader.Cache(cache).data), 20)

    def test_modes_urgent_and_cancel(self):
        for i in range(30):
            sine(self.dir / f"{i:02}.wav", 1)
        source = loader.Loader(loader.Cache(self.dir / "c.json"), "quiet")
        self.addCleanup(source.close)
        source.add([self.dir])
        rows = source.events.get(timeout=20)[1]
        source.urgent(rows[-1])
        source.urgent(rows[-1])
        done = []
        while len(done) < 30:
            event = source.events.get(timeout=20)
            done.append(event[1])
            if len(done) == 3:
                source.set_mode("fast")
        self.assertEqual(set(done), set(rows))
        self.assertLess(done.index(rows[-1]), 10)
        time.sleep(0.3)
        self.assertTrue(source.events.empty())  # повторного чтения нет
        threads = list(source.threads)
        source.cancel()
        for thread in threads:
            thread.join(5)
            self.assertFalse(thread.is_alive())


class Settings(Base):
    def test_ffmpeg_folder(self):
        old = tools.configured()
        self.addCleanup(tools.configure, old["source"], old["folder"])
        (self.dir / "bin").mkdir()
        with self.assertRaises(tools.PlayerError):
            tools.check_ffmpeg("folder", str(self.dir))
        for name in tools.FFMPEG_PROGRAMS:
            (self.dir / "bin" / name).symlink_to(tools.locate(name, "path"))
        self.assertIn(f"{self.dir.name}", tools.check_ffmpeg("folder", str(self.dir)))
        tools.configure("folder", str(self.dir))
        self.assertTrue(tools.find("ffprobe").startswith("/"))
        tools.configure("folder", str(self.dir / "none"))
        self.assertIsNone(tools.find("ffmpeg"))  # без тихой замены на другой

    def test_config_is_remembered(self):
        old, path = tools.configured(), tools.CONFIG
        self.addCleanup(tools.configure, old["source"], old["folder"])
        self.addCleanup(setattr, tools, "CONFIG", path)
        tools.CONFIG = self.dir / "config.json"
        tools.configure("folder", "/x", save=True)
        tools.configure("auto")
        tools.load_config()
        self.assertEqual(tools.configured(), {"source": "folder", "folder": "/x"})

    def test_background_priority(self):
        self.addCleanup(setattr, tools.background, "low", False)
        tools.background.low = True
        self.assertEqual(tools.run(["nice"]).stdout.strip(), b"19")


# сокращённый настоящий вывод MediaInfo (прислан пользователем)
SAMPLE = {"@ref": "x", "track": [
    {"@type": "General", "Format": "MPEG Audio", "FileSize": "16622730",
     "Duration": "415.536", "Title": " Полёт на Меркурий", "Album": "Дорога в Багдад",
     "Track": " Полёт на Меркурий", "Performer": " Didyulya"},
    {"@type": "Audio", "Format": "MPEG Audio", "Duration": "415.536",
     "BitRate_Mode": "CBR", "BitRate": "320000", "Channels": "2",
     "SamplingRate": "48000", "Compression_Mode": "Lossy"}]}

FAKE = """#!{python}
import json, sys
if "--Version" in sys.argv:
    print("MediaInfo Command line, fake"); sys.exit()
open({log!r}, "a").write(str(len(sys.argv) - 2) + chr(10))
sample = {sample!r}
items = [dict(media=dict(sample, **{{"@ref": p}})) for p in sys.argv[2:] if "skip" not in p]
print(json.dumps(items[0] if len(items) == 1 else items, ensure_ascii=False))
"""


class MediaInfo(Base):
    def fake(self):
        log = self.dir / "calls.log"
        script = self.dir / "mediainfo"
        script.write_text(FAKE.format(python=sys.executable, log=str(log), sample=SAMPLE),
                          encoding="utf-8")
        script.chmod(0o755)
        old = os.environ["PATH"]
        self.addCleanup(os.environ.__setitem__, "PATH", old)
        os.environ["PATH"] = f"{self.dir}{os.pathsep}{old}"
        mediainfo._is_cli.cache_clear()
        self.addCleanup(mediainfo._is_cli.cache_clear)
        return log

    def test_real_sample(self):
        t = mediainfo.to_track("/none/a.mp3", mediainfo.parse(
            json.dumps({"media": SAMPLE}))["x"])
        self.assertEqual((t.title, t.artist, t.album, t.number),
                         ("Полёт на Меркурий", "Didyulya", "Дорога в Багдад", ""))
        self.assertEqual((t.rate, t.length, t.bitrate, t.mode),
                         (48000, 415.536, 320000, "CBR"))

    def test_batches_fallback_and_details(self):
        log = self.fake()
        music = self.dir / "music"
        music.mkdir()
        for i in range(120):
            (music / f"{i:03}.mp3").write_bytes(b"x")
        sine(music / "skip.wav", 1)       # MediaInfo о нём молчит: читает ffprobe
        source = loader.Loader(loader.Cache(self.dir / "c.json"), "normal")
        self.addCleanup(source.close)
        source.add([music])
        done = {}
        while len(done) < 121:
            event = source.events.get(timeout=30)
            if event[0] == "done":
                self.assertEqual(event[3], "")
                done[os.path.basename(event[1].path)] = event[2][0]
        calls = [int(x) for x in log.read_text().split()]
        self.assertLessEqual(len(calls), 6)
        self.assertEqual(done["007.mp3"].bitrate, 320000)
        self.assertEqual(done["skip.wav"].format, "pcm_s16le")
        sections = dict(mediainfo.details(str(music / "000.mp3")))
        self.assertIn(("Битрейт", "320 кбит/с"), sections["Звук"])

    def test_embedded_cue_not_lost(self):
        self.fake()
        sheet = ('FILE "x.wav" WAVE\n TRACK 01 AUDIO\n  INDEX 01 00:00:00\n'
                 ' TRACK 02 AUDIO\n  INDEX 01 00:01:00\n')
        for ext in ("flac", "wv"):
            path = self.dir / f"e.{ext}"
            ffmpeg("-f", "lavfi", "-i", "sine=duration=3", "-metadata",
                   f"CUESHEET={sheet}", str(path))
            self.assertTrue(tags.has_cuesheet(path), ext)
            self.assertEqual(library.load_batch([str(path)]), {})
        sine(self.dir / "plain.flac", 1)
        self.assertFalse(tags.has_cuesheet(self.dir / "plain.flac"))


class Preview(Base):
    def test_fragment_positions(self):
        parts = {"begin", "middle", "end"}
        self.assertEqual([x[:2] for x in preview.fragments(300, 30, parts)],
                         [(0, 30), (135, 30), (270, 30)])
        self.assertEqual([x[:2] for x in preview.fragments(300, 10, {"end"})], [(290, 10)])
        self.assertEqual(preview.fragments(20, 30, parts),
                         [(0, 20, "Начало + Середина + Конец")])
        (only,) = preview.fragments(40, 30, {"begin", "end"})
        self.assertEqual(only[:2], (0, 40))

    def test_plays_exact_samples_of_each_track(self):
        for name in ("a", "b"):
            ffmpeg("-f", "lavfi", "-i", "anoisesrc=duration=40:sample_rate=44100:seed=1",
                   "-ac", "2", str(self.dir / f"{name}.wav"))
        rows = library.scan(self.dir)
        order = preview.Sequence()
        order.configure(True, 10, {"begin", "middle", "end"})
        next_row = lambda r: rows[1] if r is rows[0] else None
        player = self.make(lambda item: order.following(item, next_row))
        player.play(order.items(rows[0])[0])
        self.assertEqual(self.drive(player, limit=30), "finished")
        whole = (self.dir / "a.wav").read_bytes()[-40 * 176400:]
        piece = b"".join(whole[s * 176400:(s + 10) * 176400] for s in (0, 15, 30))
        self.assertEqual(len(player.output.data), 2 * len(piece))
        self.assertTrue(bytes(player.output.data) == piece * 2)

    def test_cue_track_and_raw_fragments(self):
        ffmpeg("-f", "lavfi", "-i", "anoisesrc=duration=40:sample_rate=44100:seed=2",
               "-ac", "2", "-f", "s16le", str(self.dir / "d.bin"))
        data = (self.dir / "d.bin").read_bytes()
        ffmpeg("-f", "s16le", "-ar", "44100", "-ac", "2", "-i", str(self.dir / "d.bin"),
               str(self.dir / "d.wav"))
        for kind, name in (("BINARY", "d.bin"), ("WAVE", "d.wav")):
            with self.subTest(kind):
                sheet = self.write("x.cue", f'FILE "{name}" {kind}\nTRACK 01 AUDIO\n'
                                   'INDEX 01 00:00:00\nTRACK 02 AUDIO\nINDEX 01 00:20:00\n')
                second = cue.load(sheet)[1]
                order = preview.Sequence()
                order.configure(True, 10, {"end"})
                player = self.make()
                player.play(order.items(second)[0])
                self.assertEqual(self.drive(player), "finished")
                self.assertTrue(bytes(player.output.data) == data[30 * 176400:])


class Fidelity(Base):
    def test_mono_keeps_level(self):
        path = self.dir / "m.wav"
        ffmpeg("-f", "lavfi", "-i", "sine=duration=1", "-ac", "1", str(path))
        player = self.make()
        player.play(library.scan(path)[0])
        self.drive(player)
        source = path.read_bytes()[-88200:]
        out = bytes(player.output.data)
        self.assertEqual(len(out), 176400)
        self.assertEqual(out[0::4], source[0::2])
        self.assertEqual(out[1::4], source[1::2])
        self.assertEqual(out[2::4], source[0::2])

    def test_full_volume_is_unity(self):
        self.assertEqual(engine.Engine(FakeOutput()).volume, 100)
        self.assertEqual(engine.gain(100), 1.0)


class Compare(Base):
    def test_finds_equal_and_different(self):
        path = self.dir / "n.wav"
        ffmpeg("-f", "lavfi", "-i", "anoisesrc=duration=3:amplitude=0.3:seed=3",
               "-ar", "44100", "-ac", "2", str(path))
        data = compare.decode_as_player(path)[2]
        ours = compare.samples(data)
        shifted = compare.samples(b"\0" * 4 * 529 + data)
        self.assertEqual(compare.difference(ours, shifted), (529, 0))
        loud = compare.samples(b"")
        loud.extend(max(-32768, min(32767, x * 4)) for x in ours)
        self.assertGreater(compare.difference(ours, loud)[1], 1000)
        self.assertGreater(compare.stats(loud)[2], 0)
        self.assertIn("player.wav", compare.report(path, self.dir))

    def test_recordings(self):
        base = self.dir / "a.wav"
        ffmpeg("-f", "lavfi", "-i", "anoisesrc=duration=4:amplitude=0.4:seed=5",
               "-ar", "44100", "-ac", "2", str(base))
        for name, filters, level, same in (
                ("late", "adelay=700|700", 0.0, True),
                ("quiet", "adelay=300|300,volume=-8dB", -8.0, True),
                ("clipped", "volume=14dB", None, False)):
            with self.subTest(name):
                other = self.dir / f"{name}.wav"
                ffmpeg("-i", str(base), "-af", filters, str(other))
                lag, got, noise = compare.records(base, other, search=40000)
                self.assertEqual(noise < -50, same, noise)
                if level is not None:
                    self.assertAlmostEqual(got, level, delta=0.05)


class Pipe(Base):
    def test_bytes_unchanged_pause_and_timing(self):
        got = self.dir / "got.raw"
        script = self.dir / "aplay"
        script.write_text(f"#!/bin/sh\nexec cat > '{got}'\n")
        script.chmod(0o755)
        old = os.environ["PATH"]
        self.addCleanup(os.environ.__setitem__, "PATH", old)
        os.environ["PATH"] = f"{self.dir}{os.pathsep}{old}"
        path = self.dir / "a.wav"
        sine(path, 2)
        player = engine.Engine(pipe_output.PipeOutput("aplay"))
        self.addCleanup(player.stop)
        started = time.monotonic()
        player.play(library.scan(path)[0])
        paused = False
        while player.poll() != "finished":
            if not paused and player.position() > 0.4:
                player.toggle_pause()
                where = player.position()
                time.sleep(0.3)
                self.assertAlmostEqual(player.position(), where, delta=0.02)
                player.toggle_pause()
                paused = True
            time.sleep(0.02)
            self.assertLess(time.monotonic() - started, 8)
        self.assertGreater(time.monotonic() - started, 2.3)
        time.sleep(0.1)
        self.assertEqual(got.read_bytes(), path.read_bytes()[-2 * 176400:])

    def test_pacat_format_names(self):
        build = pipe_output.OUTPUTS["pacat"][1]
        for ours, theirs in (("s16le", "s16le"), ("s32le", "s32le"), ("f32le", "float32le")):
            self.assertIn(f"--format={theirs}", build("pacat", 44100, ours))

    def test_volume_scaling_and_failure(self):
        data = compare.array("h", [1000, -1000]).tobytes()
        self.assertEqual(pipe_output.scale(data, "s16le", 0.25),
                         compare.array("h", [250, -250]).tobytes())
        output = pipe_output.PipeOutput("false")
        pipe_output.OUTPUTS["false"] = ("x", lambda exe, rate, sample: [exe])
        self.addCleanup(pipe_output.OUTPUTS.pop, "false")
        self.addCleanup(output.close)
        output.open(44100)
        time.sleep(0.3)
        with self.assertRaises(tools.PlayerError):
            output.free()


class FakeDeck:
    """Окно для логики кнопок: список строк, настоящий движок, поддельные часы."""
    def __init__(self, tracks):
        self.tracks, self.row, self.now = tracks, 0, 0.0
        self.sequence = preview.Sequence()
        self.output = FakeOutput()
        self.player = engine.Engine(self.output, lambda item: self.sequence.following(
            item, self.next_row))
        self.played, self.selected = [], []
        self.keys = transport.Transport(self, clock=lambda: self.now)

    def next_row(self, track):
        row = self.tracks.index(track) + 1
        return self.tracks[row] if row < len(self.tracks) else None

    def count(self):
        return len(self.tracks)

    def current_row(self):
        if self.player.active:
            return self.tracks.index(self.sequence.source(self.player.track))
        return self.row

    def play(self, row, peek):
        self.played.append((row, peek))
        self.player.stop()
        self.sequence.end_peek()
        self.row = row
        if peek:
            self.sequence.peek(self.tracks[row])
        self.player.play(self.sequence.items(self.tracks[row])[0])

    def select(self, row):
        self.row = row
        self.selected.append(row)

    def run(self, action, *args):
        action(*args)

    def hold(self, name, seconds, inside=True):
        self.keys.press(name)
        start = self.now
        while self.now < start + seconds - 1e-9:
            self.now = min(start + seconds, self.now + 0.02)
            self.keys.tick()
        self.keys.release(name, inside)

    def lit(self):
        return {name for name, on in self.keys.lights().items() if on}


class Buttons(Base):
    def setUp(self):
        super().setUp()
        tracks = []
        for number in range(12):
            path = self.dir / f"{number:02}.wav"
            sine(path, 100 if number < 4 else 6)
            tracks += library.scan(path)
        self.deck = FakeDeck(tracks)
        self.addCleanup(self.deck.player.stop)

    def test_short_skip(self):
        deck = self.deck
        deck.play(1, False)
        deck.hold("next", 1.9)
        self.assertEqual(deck.played[-1], (2, False))
        self.assertIn("next", deck.lit())
        deck.now += settings.FLASH + 0.1
        self.assertEqual(deck.lit(), {"play"})
        deck.hold("prev", 0.1)
        self.assertEqual(deck.played[-1], (1, False))
        before = len(deck.played)
        deck.hold("prev", 0.5, inside=False)      # увели курсор - отмена
        self.assertEqual(len(deck.played), before)
        deck.play(0, False)
        deck.hold("prev", 0.1)                    # дальше начала списка некуда
        self.assertEqual(deck.played[-1], (0, False))

    def test_short_wind_button_shows_three_parts(self):
        deck = self.deck
        deck.sequence.configure(False, 10, {"begin"})
        deck.play(0, False)
        deck.hold("forward", 2.9)
        self.assertEqual(deck.played[-1], (1, True))
        items = deck.sequence.items(deck.tracks[1])
        self.assertEqual([i.label for i in items], ["Начало", "Середина", "Конец"])
        self.assertEqual([round(i.clip) for i in items], [0, 45, 90])
        self.assertEqual(deck.lit(), {"forward"})
        # после трёх отрывков - следующая строка в обычном режиме
        follow = deck.sequence.following
        self.assertIs(follow(items[0], deck.next_row), items[1])
        self.assertIs(follow(items[2], deck.next_row), deck.tracks[2])
        deck.hold("rewind", 0.2)
        self.assertEqual(deck.played[-1], (0, True))
        self.assertEqual(deck.lit(), {"rewind"})
        deck.play(0, False)
        self.assertEqual(deck.sequence.items(deck.tracks[0]), [deck.tracks[0]])

    def test_long_wind(self):
        deck = self.deck
        deck.keys.speed = 10
        deck.play(1, False)
        deck.keys.press("forward")
        deck.now = 2.9
        deck.keys.tick()
        self.assertIsNone(deck.keys.wind)
        deck.now = 5.0
        deck.keys.tick()
        self.assertTrue(deck.player.paused)
        self.assertEqual(deck.lit(), {"forward"})
        self.assertAlmostEqual(deck.keys.wind["position"], 20.0, places=3)
        deck.keys.release("forward")
        self.assertFalse(deck.player.paused)
        self.assertAlmostEqual(deck.player.position(), 20.0, places=2)
        self.assertEqual(len(deck.played), 1)      # на другую строку не перешли
        deck.hold("rewind", 20)                    # упирается в начало
        self.assertEqual(deck.player.position(), 0.0)
        deck.hold("forward", 60)                   # и в конец
        self.assertAlmostEqual(deck.player.position(), 99.8, places=1)

    def test_wind_from_fragment_and_pause(self):
        deck = self.deck
        deck.keys.speed = 5
        deck.play(0, False)
        deck.hold("forward", 0.1)                  # отрывки второй строки
        deck.player.play(deck.sequence.items(deck.tracks[1])[1])    # середина
        deck.player.toggle_pause()
        deck.hold("rewind", 5)                     # 2 с промотки по 5: 35 - 10
        self.assertIs(deck.player.track, deck.tracks[1])
        self.assertAlmostEqual(deck.player.position(), 25.0, places=1)
        self.assertTrue(deck.player.paused)
        self.assertEqual(deck.lit(), set())

    def test_hold_to_scroll(self):
        deck = self.deck
        deck.play(1, False)
        deck.keys.press("next")
        deck.now = 2.0
        deck.keys.tick()
        self.assertEqual(deck.selected, [2])
        self.assertIn("next", deck.lit())
        deck.now = 2.45
        deck.keys.tick()
        self.assertEqual(deck.selected, [2, 3])
        self.assertEqual(len(deck.played), 1)      # пока удерживают, играет прежняя
        deck.keys.release("next")
        self.assertEqual(deck.played[-1], (3, False))
        deck.hold("next", 30)
        self.assertEqual(deck.played[-1], (11, False))
        deck.hold("prev", 30)
        self.assertEqual(deck.played[-1], (0, False))

    def test_speed_steps(self):
        keys = self.deck.keys
        keys.speed = 10
        self.assertEqual(keys.change_speed(1), 15)
        self.assertEqual(keys.change_speed(-1), 10)


class Artwork(Base):
    def make(self, *names):
        for name in names:
            path = self.dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")

    def names(self, folder):
        return [os.path.relpath(p, self.dir) for p in artwork.find(str(self.dir / folder))]

    def test_album_scans_in_order(self):
        self.make("a/al/back.jpg", "a/al/Scans/page10.png", "a/al/Scans/page2.png",
                  "a/al/folder.jpg", "a/al/AlbumArtSmall.jpg", "a/al/notes.txt",
                  "a/al/other/x.jpg", "a/artist.jpg")
        self.assertEqual(self.names("a/al"), [
            "a/al/folder.jpg", "a/al/back.jpg",
            "a/al/Scans/page2.png", "a/al/Scans/page10.png"])

    def test_disc_folder_and_artist_fallback(self):
        self.make("band/al/CD1/01.mp3", "band/al/Covers/front.jpg", "band/poster.jpg",
                  "solo/empty/01.mp3", "solo/photo.jpg", "x/Disc 2/01.mp3", "x/cover.png")
        self.assertEqual(self.names("band/al/CD1"), ["band/al/Covers/front.jpg"])
        self.assertEqual(self.names("solo/empty"), ["solo/photo.jpg"])
        self.assertEqual(self.names("x/Disc 2"), ["x/cover.png"])
        self.assertEqual(artwork.folder_of("/нет/такого"), "")


class Localization(Base):
    def test_every_text_has_six_languages_and_same_placeholders(self):
        import string
        self.assertEqual(i18n.CODES, ["ru", "en", "es", "de", "fr", "zh"])
        for key, row in i18n.TEXT.items():
            self.assertEqual(len(row), 6, key)
            self.assertTrue(all(row), key)
            names = [{f for _, f, _, _ in string.Formatter().parse(t) if f} for t in row]
            self.assertTrue(all(n == names[0] for n in names), key)

    def test_load_labels_and_functions(self):
        i18n.set_language("ru")
        self.assertEqual([i18n.tr("load." + k) for k in ("quiet", "normal", "fast")],
                         ["Мин.", "Сред.", "Станд."])
        i18n.set_language("de")
        self.assertEqual(i18n.number(44.1), "44,1")
        self.assertEqual(i18n.tr("sec", n=15), "15 s")
        i18n.set_language("xx")
        self.assertEqual(i18n.language(), "ru")
        self.assertEqual(i18n.tr("нет такого ключа"), "нет такого ключа")

    def test_manual_in_all_languages(self):
        heads = {code: [ln for ln in text.splitlines() if ln.startswith("## ")]
                 for code, text in manual.MANUAL.items()}
        self.assertEqual(sorted(heads), sorted(i18n.CODES))
        self.assertEqual({len(v) for v in heads.values()}, {12})
        manual.write_files(self.dir / "docs")
        self.assertEqual(len(list((self.dir / "docs").glob("manual.*.md"))), 6)

    def test_durations(self):
        self.assertEqual(preview.DURATIONS, (10, 15, 25, 30, 50))
        self.assertEqual(preview.fragments(100, 25, {"begin"}), [(0.0, 25.0, "Начало")])


class Summary(Base):
    def test_summarize(self):
        sections = [{"@type": "General", "FileSize": "8800000", "Album": "Альбом",
                     "Recorded_Date": "2005-03-01", "Genre": "Rock",
                     "Track_Position": "3", "Encoded_Library": "LAME3.99"},
                    {"@type": "Audio", "Format": "MPEG Audio", "Format_Profile": "Layer 3",
                     "Compression_Mode": "Lossy", "SamplingRate": "44100", "Channels": "2",
                     "BitRate": "320000", "BitRate_Mode": "CBR"}]
        info = mediainfo.summarize(str(self.dir / "none.mp3"), sections)
        self.assertEqual(info["format"], "MPEG Audio Layer 3")
        self.assertEqual((info["rate"], info["channels"], info["bitrate"], info["mode"]),
                         (44100, 2, 320000, "CBR"))
        self.assertEqual((info["album"], info["year"], info["genre"], info["number"]),
                         ("Альбом", "2005", "Rock", "3"))
        self.assertEqual((info["size"], info["library"]), (8800000, "LAME3.99"))


class Effects(Base):
    def test_chains_are_valid_for_ffmpeg_at_any_rate(self):
        for rate in (8000, 22050, 44100, 96000):
            for code in effects.ORDER:
                chain = effects.build([code], rate=rate)
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                f"sine=duration=0.5:sample_rate={rate}", "-af", chain,
                                "-f", "null", "-"], check=True)
        everything = effects.build(list(effects.ORDER), rate=44100)
        self.assertTrue(everything.startswith("highpass=frequency=45:"))
        self.assertEqual(everything.count("afftdn="), 5)

    def test_parameters_are_clamped_and_replace_values(self):
        self.assertEqual(effects.clean("ORC", {"nr": 99, "lp": "x", "junk": 1})["nr"], 18)
        self.assertEqual(effects.clean("ORC", {"nr": 99, "lp": "x"})["lp"], 14500)
        self.assertEqual(effects.clean("NRS", {"nlm": 0})["nlm"], 1.5)
        chain = effects.build(["ORC"], {"ORC": {"nr": 6, "lp": 9000, "thr": -30}}, 44100)
        self.assertIn("noise_reduction=6:nr=6", chain)
        self.assertIn("lowpass=frequency=9000:", chain)
        self.assertIn("threshold=-30dB", chain)
        self.assertIn("frequency=3500:", chain)      # остальное без изменений
        for code in effects.ORDER:
            for p in effects.EFFECTS[code].params:    # диапазон +/-50% от обычного
                self.assertAlmostEqual(p.low, min(p.default * 0.5, p.default * 1.5), 6)
                self.assertAlmostEqual(p.high, max(p.default * 0.5, p.default * 1.5), 6)
        self.assertLessEqual(len(effects.EFFECTS[code].params), 3)

    def test_frequency_limit_below_nyquist(self):
        chain = effects.build(["ORC"], rate=22050)
        self.assertIn("lowpass=frequency=9922.5:", chain)
        self.assertNotIn("frequency=14500", chain)

    def test_engine_applies_filters_and_changes_on_the_fly(self):
        path = self.dir / "t.wav"
        sine(path, 3)
        track = library.scan(path)[0]
        plain = self.make()
        plain.play(track)
        self.drive(plain)
        filtered = self.make()
        filtered.set_filters(["NRS", "ORC"], {"ORC": {"lp": 7250}})
        self.assertEqual(filtered.filters[0], ("ORC", "NRS"))
        filtered.play(track)
        self.drive(filtered)
        self.assertNotEqual(bytes(plain.output.data), bytes(filtered.output.data))
        self.assertAlmostEqual(len(plain.output.data), len(filtered.output.data),
                               delta=44100 * 4 * 0.1)
        live = self.make()
        live.play(track)
        self.drive(live, until=lambda: len(live.output.data) > 20000)
        live.set_filters(["CR"])
        self.assertTrue(live.active)
        self.assertEqual(live.filters[0], ("CR",))
        live.set_filters([])
        self.assertIsNone(live.filters)

    def test_mono_and_multichannel_with_filters(self):
        cmd = engine.command(library.pending(self.dir / "a.wav"), 0, 44100, "s16le",
                             channels=1, filters=(("ORC",), {}))
        text = cmd[cmd.index("-af") + 1]
        self.assertTrue(text.startswith("pan=stereo|c0=c0|c1=c0,highpass"))
        cmd = engine.command(library.pending(self.dir / "a.wav"), 0, 44100, "s16le",
                             channels=6, filters=(("ORC",), {}))
        self.assertTrue(cmd[cmd.index("-af") + 1].startswith("aformat=channel_layouts=stereo,"))


class Playlists(Base):
    def songs(self):
        folder = self.dir / "Музыка" / "Группа"
        folder.mkdir(parents=True)
        names = []
        for name in ("Один.wav", "Два.wav"):
            sine(folder / name, 1)
            names.append(str(folder / name))
        return names

    def test_all_formats(self):
        one, two = self.songs()
        rel = "Музыка/Группа/"
        texts = {
            "a.m3u": f"#EXTM3U\n#EXTINF:1,x\n{rel}Один.wav\n\n{two}\n",
            "b.m3u8": f"\ufeff#EXTM3U\n{rel}Один.wav\n",
            "c.pls": f"[playlist]\nFile2={two}\nFile1={rel}Один.wav\nNumberOfEntries=2\n",
            "d.xspf": ('<?xml version="1.0" encoding="UTF-8"?><playlist version="1" '
                       'xmlns="http://xspf.org/ns/0/"><trackList><track><location>'
                       "Музыка/Группа/%D0%9E%D0%B4%D0%B8%D0%BD.wav</location></track>"
                       f"<track><location>file://{two}</location></track></trackList></playlist>"),
            "e.wpl": ('<?wpl version="1.0"?><smil><body><seq><media src="'
                      f'{rel}Один.wav"/><media src="{two}"/></seq></body></smil>'),
            "f.asx": f'<ASX VERSION="3"><ENTRY><REF HREF="{rel}Один.wav"/></ENTRY></ASX>',
            "g.b4s": (f'<?xml version="1.0"?><WinampAbstractedFileList><playlist><entry '
                      f'Playstring="file:{rel}Один.wav"/></playlist></WinampAbstractedFileList>'),
            "h.mpcpl": f"MPCPLAYLIST\n1,type,0\n1,filename,{rel}Один.wav\n",
            "i.jspf": '{"playlist":{"track":[{"location":"' + two + '"}]}}',
        }
        for name, text in texts.items():
            path = self.write(name, text)
            errors = []
            found = playlists.read(str(path), errors)
            self.assertEqual(errors, [], name)
            self.assertTrue(found and all(os.path.isfile(f) for f in found), name)
            want = {"c.pls": [one, two], "a.m3u": [one, two], "e.wpl": [one, two],
                    "d.xspf": [one, two], "i.jspf": [two]}.get(name, [one])
            self.assertEqual(found, want, name)

    def test_windows_paths_other_drive_case_and_cp1251(self):
        one, two = self.songs()
        path = self.write("w.m3u", "C:\\Old\\Музыка\\ГРУППА\\один.WAV\n"
                          "..\\Музыка\\Группа\\Два.wav\n", "cp1251")
        errors = []
        self.assertEqual(playlists.read(str(path), errors), [one, two])
        self.assertEqual(errors, [])
        utf16 = self.write("u.m3u", "#EXTM3U\nМузыка/Группа/Один.wav\n", "utf-16")
        self.assertEqual(playlists.read(str(utf16)), [one])

    def test_problems_are_reported(self):
        self.songs()
        errors = []
        path = self.write("x.m3u", "http://example.com/radio\nнет такого.mp3\n")
        self.assertEqual(playlists.read(str(path), errors), [])
        self.assertEqual(len(errors), 2)
        with self.assertRaises(tools.PlayerError):
            playlists.read(str(self.write("bomb.xspf", '<!DOCTYPE x [<!ENTITY a "b">]><x/>')))
        with self.assertRaises(tools.PlayerError):
            playlists.read(str(self.write("v.fpl", "x")))
        empty = []
        playlists.read(str(self.write("e.m3u", "#EXTM3U\n")), empty)
        self.assertEqual(len(empty), 1)

    def test_library_expands_playlists_and_nested_ones(self):
        one, two = self.songs()
        self.write("inner.m3u", f"{one}\n")
        outer = self.write("outer.m3u", f"inner.m3u\n{two}\nouter.m3u\n{self.dir}/Музыка\n")
        errors = []
        rows = [r for batch in library.collect(str(outer), errors) for r in batch]
        paths = [r.path for r in rows]
        self.assertEqual(paths[:2], [one, two])
        self.assertEqual(len(paths), 4)         # папка в списке развёрнута, а сам список - нет
        tracks = library.scan(outer)
        self.assertEqual(len(tracks), 4)
        # списки из папок сами не подбираются
        library_rows = [r for batch in library.collect(str(self.dir), []) for r in batch]
        self.assertFalse(any(r.path.endswith(".m3u") for r in library_rows))


class Light(Base):
    def test_cycle(self):
        names = [n for n, _ in theme.LIGHTS]
        self.assertEqual(names, ["default", "blue", "red", "violet", "white", "yellow"])
        theme.set_light(0)
        self.assertEqual((theme.GLOW, theme.SCREEN), ("#8cecdd", "#06100f"))
        seen = set()
        for i in range(1, 7):
            theme.set_light(i)
            seen.add(theme.GLOW)
            self.assertIn(theme.GLOW, [c for _, c in theme.LIGHTS])
            self.assertIn(theme.GLOW, theme.style())
        self.assertEqual(theme.light_index, 0)
        self.assertEqual(len(seen), 6)
        self.assertEqual([c for _, c in i18n.LANGS], ["RU", "EN", "ES", "DE", "FR", "ZH"])


class FilterButtons(unittest.TestCase):
    def state(self):
        return filterstate.FilterState()

    def test_standard_mode_cycle(self):
        f = self.state()
        f.press("ORC")
        self.assertEqual(f.look("ORC"), "green")
        f.press("ORC")                              # параметры не менялись: выключен
        self.assertEqual(f.look("ORC"), "off")
        f.params["ORC"]["nr"] = 6.0                 # параметры менялись раньше
        f.press("ORC"); self.assertEqual(f.look("ORC"), "green")
        self.assertEqual(f.applied()[1]["ORC"]["nr"], effects.clean("ORC")["nr"])
        f.press("ORC"); self.assertEqual(f.look("ORC"), "yellow")
        self.assertEqual(f.applied()[1]["ORC"]["nr"], 6.0)
        f.press("ORC"); self.assertEqual(f.look("ORC"), "off")

    def test_any_order_and_independent(self):
        f = self.state()
        for code in ("MP3AS", "ORC", "NRS"):
            f.press(code)
        self.assertEqual(f.applied()[0], ["MP3AS", "NRS", "ORC"])
        f.press("ORC")
        self.assertEqual(f.on, {"MP3AS", "NRS"})

    def test_expert_mode(self):
        f = self.state()
        f.set_expert(True)
        f.press("VCS"); self.assertEqual(f.look("VCS"), "green")   # первое нажатие
        f.press("VCS"); self.assertEqual(f.look("VCS"), "red")      # второе: ручки
        self.assertEqual(f.selected, "VCS")
        f.knob("VCS", "nr", 6.0)                                    # действует сразу
        self.assertEqual(f.applied()[1]["VCS"]["nr"], 6.0)
        f.press("CR"); f.press("CR")                                # другая кнопка
        self.assertEqual((f.look("VCS"), f.look("CR")), ("yellow", "red"))
        f.press("CR")                                               # не менялся: выключен
        self.assertEqual(f.look("CR"), "off")
        self.assertIsNone(f.selected)
        f.press("VCS")                                              # снова выбрать
        self.assertEqual(f.look("VCS"), "red")
        f.press("VCS")                                              # повторное нажатие
        self.assertEqual(f.look("VCS"), "yellow")
        f.press("ORC"); f.press("ORC"); f.knob("ORC", "nr", 12.0)   # вернули по умолчанию
        f.knob("ORC", "nr", effects.clean("ORC")["nr"])
        f.set_expert(False)                                         # выход из режима
        self.assertEqual((f.look("ORC"), f.look("VCS")), ("green", "yellow"))
        self.assertIsNone(f.selected)

    def test_selected_uses_stored_changes_and_default_otherwise(self):
        f = self.state()
        f.set_expert(True)
        f.params["CR"]["gain"] = 2.0 if "gain" in f.params["CR"] else None
        key = next(iter(f.params["CR"]))
        f.params["CR"][key] = effects.EFFECTS["CR"].params[0].high
        f.press("CR"); self.assertEqual(f.look("CR"), "green")
        self.assertEqual(f.applied()[1]["CR"], effects.clean("CR"))
        f.press("CR"); self.assertEqual(f.look("CR"), "red")
        self.assertEqual(f.applied()[1]["CR"][key], effects.EFFECTS["CR"].params[0].high)

    def test_loudness_button(self):
        f = self.state()
        self.assertFalse(f.press_loud())                    # без эксперта не переключается
        self.assertEqual(f.look_loud(), "off")
        f.set_expert(True)
        self.assertTrue(f.press_loud())
        self.assertEqual((f.look_loud(), f.selected), ("red", "RG"))
        self.assertEqual(f.applied()[2], effects.LOUD_DEFAULT)
        f.set_loud_mode(4)
        self.assertEqual(f.applied()[2], 4)
        f.press("CR")                                       # выбор другого фильтра снимает выбор RG
        self.assertEqual((f.look_loud(), f.selected, f.look("CR")), ("orange", None, "green"))
        f.set_expert(False)
        self.assertEqual(f.look_loud(), "orange")
        self.assertFalse(f.press_loud())
        g = self.state()
        g.load(json.loads(json.dumps(f.dump())))
        self.assertEqual(g.applied()[2], 4)
        g.set_expert(True)
        g.press_loud(); g.press_loud()                      # выбрать, затем выключить
        self.assertEqual((g.look_loud(), g.applied()[2]), ("off", 0))
        g.load({"loud": True, "loud_mode": 99, "expert": True, "selected": "RG"})
        self.assertEqual((g.selected, g.loud_mode), ("RG", effects.LOUD_DEFAULT))

    def test_save_and_restore(self):
        f = self.state()
        f.set_expert(True)
        f.press("NRS"); f.press("NRS"); f.knob("NRS", "nr", 9.0)
        f.press("ORC")
        g = self.state()
        g.load(json.loads(json.dumps(f.dump())))
        self.assertEqual(g.dump(), f.dump())
        bad = self.state()
        bad.load({"on": ["XX", "ORC"], "custom": ["ORC", "CR"], "selected": "CR", "expert": True,
                  "params": {"ORC": {"nr": "abc"}}})
        self.assertEqual((bad.on, bad.custom, bad.selected), ({"ORC"}, set(), None))
        bad.load("мусор")
        self.assertEqual(bad.on, set())


class Swap(Base):
    def track(self, seconds=4):
        path = self.dir / "s.wav"
        sine(path, seconds)
        return library.scan(path)[0]

    def test_loudness_chain_is_valid(self):
        for rate in (22050, 44100, 96000):
            for mode in (1, 2, 3, 4):
                chain = effects.build(["ORC"], rate=rate, loud=mode)
                self.assertIn(effects.LOUD_MODES[mode - 1][1], chain)
                self.assertEqual(chain.endswith(f"aresample={rate}"), mode == 1)
                done = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                       f"sine=duration=1:sample_rate={rate}", "-af", chain,
                                       "-f", "null", "-"], capture_output=True, text=True)
                self.assertEqual((done.returncode, done.stderr.strip()), (0, ""), chain)
        self.assertEqual(effects.build([], loud=0), "")
        self.assertTrue(effects.build([], rate=48000, loud=True).startswith("loudnorm"))
        self.assertTrue(effects.build([], loud=2).startswith("dynaudnorm"))

    def test_loudness_only_spec(self):
        player = self.make()
        player.set_filters([], None, 2)
        self.assertEqual(player.filters, ((), {}, 2))
        player.set_filters([], None, 0)
        self.assertIsNone(player.filters)

    def test_swap_is_seamless(self):
        track = self.track(4)
        plain = self.make()
        plain.play(track)
        self.drive(plain)
        swapped = self.make()
        swapped.play(track)
        self.drive(swapped, until=lambda: len(swapped.output.data) > 150000)
        before = len(swapped.output.data)
        swapped.set_filters(["NRS", "ORC"])
        self.assertTrue(swapped.active)
        self.assertEqual(self.drive(swapped), "finished")
        a, b = bytes(plain.output.data), bytes(swapped.output.data)
        # звук не пропал и не повторился: длина та же (допуск - границы декодера)
        self.assertAlmostEqual(len(a), len(b), delta=44100 * 4 * 0.1)
        self.assertEqual(a[:before - 8], b[:before - 8])         # до смены - то же самое
        self.assertNotEqual(a[before + 100000:], b[before + 100000:])   # после - другое
        self.assertEqual(swapped.opens if hasattr(swapped, "opens") else 1, 1)
        self.assertEqual(swapped.output.opens, 1)                # устройство не открывалось заново

    def test_swap_fades_in_without_click(self):
        track = self.track(3)
        player = self.make()
        player.play(track)
        self.drive(player, until=lambda: len(player.output.data) > 100000)
        before = len(player.output.data)
        player.set_filters(["CR"])
        self.drive(player, until=lambda: len(player.output.data) > before + 20000)
        data = bytes(player.output.data)
        first = struct.unpack("<4h", data[before:before + 8])
        self.assertLess(max(abs(x) for x in first), 2000)        # начало почти с нуля

    def test_upcoming_decoder_is_restarted_with_new_filters(self):
        track = self.track(2)
        second = library.scan(self.dir / "s.wav")[0]
        player = self.make(lambda t: second if t is track else None)
        player.play(track)
        self.drive(player, until=lambda: player.upcoming is not None)
        old = player.upcoming
        player.set_filters(["VCS"])
        self.assertTrue(old.closed)
        self.assertIsNone(player.upcoming)


class Shuffle(unittest.TestCase):
    def tracks(self, n=6):
        from mplayer.track import Track
        return [Track(f"/x/{i}.mp3") for i in range(n)]

    def make(self, repeat=None, shuffle=False, seed=5):
        import random
        o = order.Order(random.Random(seed))
        o.set_modes(repeat, shuffle)
        return o

    def test_plain_and_repeat_list(self):
        t = self.tracks(3)
        o = self.make()
        self.assertEqual([o.following(t, r) for r in range(3)], [1, 2, None])
        o = self.make("list")
        self.assertEqual([o.following(t, r) for r in range(3)], [1, 2, 0])
        self.assertIsNone(o.following([], 0))

    def test_repeat_one_beats_shuffle(self):
        t = self.tracks(3)
        for shuffle in (False, True):
            o = self.make("one", shuffle)
            self.assertEqual([o.following(t, r) for r in range(3)], [0, 1, 2])

    def test_repeat_button_cycle(self):
        o = order.Order()
        self.assertEqual([o.cycle_repeat() for _ in range(4)], ["one", "list", None, "one"])

    def test_buttons_are_independent(self):
        o = order.Order()
        o.cycle_repeat(); o.cycle_repeat()
        self.assertTrue(o.toggle_shuffle())
        self.assertEqual((o.repeat, o.shuffle), ("list", True))
        self.assertFalse(o.toggle_shuffle())
        self.assertEqual(o.repeat, "list")
        o.set_modes("мусор", 1)
        self.assertEqual((o.repeat, o.shuffle), (None, True))

    def test_shuffle_one_round_then_stop(self):
        t = self.tracks(6)
        o = self.make(None, True)
        row, seen = 0, [0]
        for _ in range(5):
            row = o.following(t, row)
            seen.append(row)
        self.assertEqual(sorted(seen), list(range(6)))      # каждая по разу
        self.assertIsNone(o.following(t, row))              # круг кончился: стоп

    def test_shuffle_with_repeat_list_is_endless(self):
        t = self.tracks(4)
        o = self.make("list", True)
        row, seen = 0, []
        for _ in range(40):
            nxt = o.following(t, row)
            self.assertIsNotNone(nxt)
            self.assertNotEqual(nxt, row)
            self.assertEqual(o.following(t, row), nxt)     # ответ стабилен
            seen.append(nxt)
            o.visit(t[nxt])                                 # дорожка заиграла
            row = nxt
        self.assertEqual(set(seen), {0, 1, 2, 3})

    def test_shuffle_skips_unread_and_single(self):
        from mplayer.track import Track
        t = [Track("/a.mp3"), Track("/b.mp3", kind="pending"), Track("/c.mp3")]
        for _ in range(5):
            o = self.make("list", True, seed=_)
            self.assertEqual(o.following(t, 0), 2)
        self.assertIsNone(self.make(None, True).following(t[:1], 0))

    def test_next_and_previous_buttons(self):
        t = self.tracks(4)
        o = self.make()
        self.assertEqual([o.step(t, 1, 1), o.step(t, 1, -1)], [2, 0])
        self.assertIsNone(o.step(t, 3, 1))
        self.assertIsNone(o.step(t, 0, -1))
        o = self.make("list")
        self.assertEqual((o.step(t, 3, 1), o.step(t, 0, -1)), (0, 3))     # по кругу
        o = self.make("one")
        self.assertEqual(o.step(t, 1, 1), 2)                 # кнопка листает и при повторе одной
        self.assertEqual(o.step(t, -1, 1), 0)

    def test_previous_in_shuffle_follows_history(self):
        t = self.tracks(6)
        o = self.make(None, True)
        row = 0
        o.visit(t[row])
        path = [row]
        for _ in range(3):
            row = o.step(t, row, 1)
            o.visit(t[row])
            path.append(row)
        back = []
        for _ in range(3):
            row = o.step(t, row, -1)
            back.append(row)
        self.assertEqual(back, path[-2::-1][:3])
        self.assertIsNone(o.step(t, row, -1)) if row == path[0] else None


class Playback(Base):
    def test_formats(self):
        for ext in "mp3 flac wav ogg opus m4a aac wma aiff wv ac3 mka tta caf".split():
            with self.subTest(ext):
                path = self.dir / f"тест {ext}.{ext}"
                sine(path, 1)
                self.play_through(library.scan(path)[0])

    def test_headerless_and_alac(self):
        (self.dir / "a.pcm").write_bytes(b"\0" * 176400)
        ffmpeg("-f", "lavfi", "-i", "sine=duration=1", "-c:a", "alac", "-f", "ipod",
               str(self.dir / "b.alac"))
        for track in library.scan(self.dir):
            self.play_through(track)

    def test_removed_extensions(self):
        for name in ("a.mid", "b.midi", "c.cda"):
            (self.dir / name).write_bytes(b"junk")
        self.assertEqual(library.scan(self.dir), [])

    def test_pause_seek_volume(self):
        sine(self.dir / "a.wav", 5)
        player = self.make()
        player.play(library.scan(self.dir / "a.wav")[0])
        self.drive(player, lambda: player.position() > 0.5)
        player.toggle_pause()
        where, size = player.position(), len(player.output.data)
        self.assertEqual(player.poll(), "paused")
        self.assertEqual((player.position(), len(player.output.data)), (where, size))
        player.toggle_pause()
        opens = player.output.opens
        player.set_volume(20)
        self.assertEqual((player.output.volume, player.output.opens), (20, opens))
        player.seek(3)
        self.assertGreaterEqual(player.position(), 3)
        player.output.data.clear()
        self.assertEqual(self.drive(player), "finished")
        self.assertAlmostEqual(len(player.output.data) / 176400, 2.0, delta=0.01)

    def test_gapless_cue_is_bit_exact(self):
        """Две дорожки CUE дают на выходе ровно те же отсчёты, что и целый файл."""
        sine(self.dir / "a.flac", 12)
        self.write("a.cue", 'FILE "a.flac" WAVE\nTRACK 01 AUDIO\nINDEX 01 00:00:00\n'
                   'TRACK 02 AUDIO\nINDEX 01 00:05:37\n')
        tracks = library.scan(self.dir)
        player = self.make(lambda t: tracks[1] if t is tracks[0] else None)
        player.play(tracks[0])
        seen = []
        while self.drive(player, lambda: player.track not in seen) == "playing":
            seen.append(player.track)
        self.assertEqual(seen, tracks)
        self.assertEqual(player.output.opens, 1)
        whole = subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.dir / "a.flac"),
                                "-f", "s16le", "pipe:1"], capture_output=True, check=True).stdout
        self.assertEqual(len(player.output.data), len(whole))
        self.assertTrue(bytes(player.output.data) == whole)

    def test_rate_modes(self):
        sine(self.dir / "a.wav", 1)
        ffmpeg("-f", "lavfi", "-i", "sine=duration=1:sample_rate=96000", "-ac", "2",
               str(self.dir / "b.wav"))
        tracks = library.scan(self.dir)
        for fixed, opens, size in ((0, 2, 176400 + 384000), (48000, 1, 2 * 192000)):
            with self.subTest(fixed):
                player = self.make(lambda t: tracks[1] if t is tracks[0] else None)
                player.fixed_rate = fixed
                player.play(tracks[0])
                self.assertEqual(self.drive(player), "finished")
                self.assertEqual(player.output.opens, opens)
                self.assertAlmostEqual(len(player.output.data), size, delta=400)

    def test_broken_file_reports_error(self):
        (self.dir / "bad.mp3").write_bytes(b"junk")
        with self.assertRaises(Exception):
            self.play_through(library.scan(self.dir / "bad.mp3")[0])


class Meters(unittest.TestCase):
    def test_levels_and_ballistics(self):
        import array
        import math
        rate = 8000
        data = array.array("h")
        for i in range(rate):
            x = int(16384 * math.sin(i * 0.3))
            data.extend((x, x // 2))
        blocks = meter.analyse(data.tobytes(), "s16le", rate)
        self.assertEqual(sum(n for n, _ in blocks), rate)
        left_rms, right_rms, left_peak, right_peak = blocks[3][1]
        self.assertAlmostEqual(left_peak, 0.5, delta=0.01)
        self.assertAlmostEqual(left_rms, 0.5 / math.sqrt(2), delta=0.03)
        self.assertAlmostEqual(right_rms * 2, left_rms, delta=0.03)
        self.assertEqual(meter.analyse(b"", "s16le", rate), [])
        # VU: 0 VU = -18 dBFS, примерно 99% за 300 мс
        vu = meter.Ballistics("vu")
        for _ in range(30):
            position = vu.step(10 ** (meter.VU_REF / 20), 0, 0.01)
        self.assertAlmostEqual(position, meter.vu_fraction(meter.VU_REF), delta=0.03)
        self.assertAlmostEqual(meter.vu_fraction(meter.VU_REF), 10 ** (-3 / 20), places=3)
        # PPM: быстрая атака, медленный спад
        ppm = meter.Ballistics("ppm")
        self.assertEqual(ppm.step(0, 1.0, 0.01), 1.0)
        after = ppm.step(0, 0, 1.0)
        self.assertAlmostEqual(after, meter.ppm_fraction(-meter.PPM_FALL), places=3)

    def test_engine_levels_follow_audible_position(self):
        e = engine.Engine(object())
        e.sample, e.rate = "s16le", 1000
        e.output = type("O", (), {"buffered": lambda self: 0})()
        e.segments = [(0, None)]
        e.current = type("D", (), {"frame": 4})()
        data = struct.pack("<hh", 1000, 1000) * 100          # 100 мс
        e._measure(data)
        self.assertEqual(e.take_levels(), [])                # ещё ничего не записано на выход
        e.written = 200
        got = e.take_levels()
        self.assertEqual(sum(s for s, _ in got), 0.05)       # 200 байт = 50 кадров = 5 блоков по 10 мс

    def test_art_folders_ignore_case(self):
        for name in ("Arts", "ARTS", "artwork", "ARTWORK", "Scans", "covers", "POSTERS", "Booklet"):
            self.assertTrue(artwork.FOLDERS.match(name), name)
        self.assertFalse(artwork.FOLDERS.match("music"))


class Spatial(unittest.TestCase):
    def setUp(self):
        self.saved = settings.DOWNMIX, settings.HEADPHONES
        self.addCleanup(lambda: (setattr(settings, "DOWNMIX", self.saved[0]),
                                 setattr(settings, "HEADPHONES", self.saved[1])))

    def af(self, channels, rate=44100):
        track = type("T", (), {"clip": 0, "path": "x.flac", "start": 0, "kind": "file",
                               "bounded": False})()
        cmd = engine.command(track, 0, rate, "s16le", channels=channels)
        return cmd[cmd.index("-af") + 1] if "-af" in cmd else ""

    def test_default_unchanged(self):
        self.assertEqual(self.af(2), "")
        self.assertEqual(self.af(6), "")
        self.assertEqual(self.af(1), "pan=stereo|c0=c0|c1=c0")

    def test_voice_and_headphones_chains(self):
        settings.DOWNMIX = "voice"
        self.assertTrue(self.af(6).startswith("aresample=ocl=stereo:center_mix_level=1.0"))
        self.assertEqual(self.af(2), "")
        settings.HEADPHONES = "crossfeed"
        self.assertEqual(self.af(2), "crossfeed")
        self.assertEqual(self.af(1), "pan=stereo|c0=c0|c1=c0,crossfeed")
        settings.HEADPHONES = "earwax"
        self.assertEqual(self.af(2, 96000), "aresample=44100,earwax,aresample=96000")
        settings.DOWNMIX = "standard"
        self.assertTrue(self.af(6).startswith("aformat=channel_layouts=stereo,aresample=44100"))
        self.assertEqual(spatial.downmix(2), "")


class Hrir(Spatial):
    def make_set(self, folder):
        for azimuth in (-110, -30, 0, 30, 110):
            channels = [[0.0] * 200 for _ in range(8)]
            channels[0][10 + abs(azimuth) // 10] = 0.5       # левое ухо
            channels[1][30 + abs(azimuth) // 10] = 0.25      # правое ухо
            hrir.write(str(folder / f"x_distcm_300_el_0_az_{azimuth}.wav"), 48000, channels)

    def test_build_and_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make_set(folder)
            saved = settings.HRIR_DIR
            self.addCleanup(lambda: setattr(settings, "HRIR_DIR", saved))
            settings.HRIR_DIR, settings.HEADPHONES = str(folder), "hrir"
            for channels in (1, 2, 6):
                graph = spatial.hrir_graph(channels, "volume=1", 44100)
                self.assertIn("headphone=map=", graph)
                self.assertIn("[out]", graph)
                layout = {1: "mono", 2: "stereo", 6: "5.1"}[channels]
                done = subprocess.run(
                    ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                     f"sine=duration=1:sample_rate=44100,aformat=channel_layouts={layout}",
                     "-filter_complex", graph, "-map", "[out]", "-ar", "44100", "-f", "null", "-"],
                    capture_output=True, text=True)
                self.assertEqual((done.returncode, done.stderr.strip()), (0, ""), graph)
            settings.HRIR_DIR = str(folder / "нет")
            self.assertIsNone(spatial.hrir_graph(2, "", 44100))
            self.assertEqual(self.af(2), "")                  # без набора - обычный путь


class SelfTestHelpers(unittest.TestCase):
    def test_geometry(self):
        self.assertTrue(selftest.inside((0, 0, 10, 10), (0, 0, 10, 10)))
        self.assertTrue(selftest.inside((-1, 0, 10, 10), (0, 0, 10, 10)))
        self.assertFalse(selftest.inside((5, 0, 10, 10), (0, 0, 10, 10)))
        self.assertEqual(selftest.overlap((0, 0, 10, 10), (5, 5, 10, 10)), (5, 5))
        self.assertEqual(selftest.overlap((0, 0, 10, 10), (10, 0, 10, 10)), (0, 10))
        self.assertEqual(selftest.overlap((0, 0, 5, 5), (20, 20, 5, 5)), (0, 0))
        self.assertTrue(selftest.equal([6, 6, 7]))
        self.assertFalse(selftest.equal([6, 9]))
        report = selftest.Report()
        self.assertTrue(report.check(True, "x"))
        self.assertFalse(report.check(False, "y"))
        self.assertEqual(report.problems, 1)
        self.assertIn("y", report.lines[0])


class PreviewNoParts(unittest.TestCase):
    def test_no_parts_means_whole_track(self):
        from mplayer.preview import Sequence
        sequence = Sequence()
        track = type("T", (), {"length": 100.0})()
        sequence.configure(True, 10, [])
        self.assertEqual(sequence.items(track), [track])      # нет частей: целая дорожка

    def test_whole_track_plays_at_once_switch_off_later(self):
        # режим выключается в последовательности сразу, а в окне - через NOPARTS_SECONDS
        from mplayer import settings
        self.assertGreater(settings.NOPARTS_SECONDS, 0)
        self.assertGreater(settings.METER_FPS, 0)

    def test_timer_created_in_class_that_uses_it(self):
        # noparts_timer должен создаваться в том же классе, где есть switch_preview_off
        import ast
        with open("mplayer/gui.py", encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
            names = {f.name for f in cls.body if isinstance(f, ast.FunctionDef)}
            source = ast.unparse(cls)
            if "switch_preview_off" in names:
                self.assertIn("self.noparts_timer = QTimer", source)
            else:
                self.assertNotIn("noparts_timer", source)


class FeedLoop(unittest.TestCase):
    """Подача звука не должна идти "в ногу с часами" (зависание на секунды)."""

    @unittest.skipUnless(shutil.which("ffmpeg"), "нужен ffmpeg")
    def test_few_calls_per_tick(self):
        import time
        from mplayer import engine, pipe_output
        from mplayer.track import Track
        with tempfile.TemporaryDirectory() as folder:
            wav = os.path.join(folder, "t.wav")
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=20:sample_rate=44100", "-ac", "2", wav],
                           check=True)
            saved = dict(pipe_output.OUTPUTS)
            pipe_output.OUTPUTS["pacat"] = ("fake", lambda exe, rate, sample:
                                            ["sh", "-c", "cat >/dev/null"])
            real = shutil.which
            shutil.which = lambda n, *a, **k: "/bin/sh" if n == "pacat" else real(n, *a, **k)
            out = pipe_output.PipeOutput("pacat")
            eng = engine.Engine(out)
            calls = [0]
            free = out.free
            out.free = lambda: (calls.__setitem__(0, calls[0] + 1), free())[1]
            try:
                eng.play(Track(path=wav, rate=44100, channels=2, length=20.0, bounded=True))
                ticks, end = 0, time.monotonic() + 3
                while time.monotonic() < end:
                    eng.poll()
                    ticks += 1
                    time.sleep(0.02)
            finally:
                eng.stop()
                shutil.which = real
                pipe_output.OUTPUTS.clear()
                pipe_output.OUTPUTS.update(saved)
        self.assertLess(calls[0] / ticks, 12)


class Scaling(unittest.TestCase):
    def test_factor(self):
        from mplayer import scaling, settings
        saved = settings.UI_SCALE
        try:
            self.assertEqual(saved, 1.0)              # автоматики нет: по умолчанию 100%
            settings.UI_SCALE = 0.85
            self.assertEqual(scaling.factor(), 0.85)
            settings.UI_SCALE = 0
            self.assertEqual(scaling.factor(), 1.0)
            settings.UI_SCALE = "abc"
            self.assertEqual(scaling.factor(), 1.0)
        finally:
            settings.UI_SCALE = saved


class Watchdog(unittest.TestCase):
    def test_reports_stuck_main_thread(self):
        import tempfile
        import time
        from mplayer import watchdog
        with tempfile.TemporaryDirectory() as d:
            watchdog.PATH = d + "/hang.log"
            watchdog.LIMIT, watchdog.REPEAT = 0.2, 0.2
            watchdog.beat()
            watchdog.start()
            time.sleep(1.6)           # главный поток "завис": отметок нет
            with open(watchdog.PATH, encoding="utf-8") as f:
                text = f.read()
        self.assertIn("test_reports_stuck_main_thread", text)


if __name__ == "__main__":
    unittest.main()
