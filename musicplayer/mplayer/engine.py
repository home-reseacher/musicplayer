"""Воспроизведение: ffmpeg декодирует в поток PCM, объект output выводит звук.

Выход остаётся открытым между дорожками, поэтому декодер следующей дорожки
запускается заранее и её звук идёт сразу за предыдущей. Пауза и громкость
управляются выходом, перемотка перезапускает только декодер.
Здесь нет зависимости от Qt (выход Qt - в audio.py)."""
import array
import subprocess
import sys
import tempfile
import threading
from collections import deque
from pathlib import Path

from . import effects, formats, meter, spatial, tags, tools

SAMPLE_BYTES = {"s16le": 2, "s32le": 4, "f32le": 4}
BUFFER_SECONDS = 8


def needs_conversion(track):
    ext = Path(track.path).suffix.lower()[1:]
    return track.kind == "cdparanoia" or (
        track.kind == "file" and ext in formats.SID | formats.VGMSTREAM)


def convert(track):
    """Возвращает (временная папка, путь к WAV). Долгая операция."""
    folder = tempfile.TemporaryDirectory(prefix="mplayer_")
    wav = str(Path(folder.name) / "out.wav")
    ext = Path(track.path).suffix.lower()[1:]
    try:
        if track.kind == "cdparanoia":
            cmd = [tools.need("cdparanoia"), "-d", track.path, track.number, wav]
        elif ext in formats.SID:
            cmd = [tools.need("sidplayfp"), "-t180", f"-w{wav}", track.path]
        else:
            cmd = [tools.need("vgmstream-cli"), "-o", wav, track.path]
        tools.run(cmd, timeout=900)
        if not Path(wav).is_file():
            raise tools.PlayerError("конвертер не создал звуковой файл")
    except BaseException:
        folder.cleanup()
        raise
    return folder, wav


def gain(level):
    """Ползунок 0..100 -> множитель. 100 - звук без изменений."""
    return (max(0, min(100, level)) / 100) ** 2


def command(track, position, rate, sample, wav=None, channels=0, filters=None):
    cmd = [tools.need("ffmpeg"), "-nostdin", "-hide_banner", "-loglevel", "error"]
    position_in_track = track.clip + position
    source, seek = track.path, track.start + position_in_track
    if wav:
        source, seek = wav, position_in_track
    elif track.kind == "raw":
        o = track.options
        cmd += ["-f", o["format"], "-ar", "44100", *tools.raw_channel_args()]
        source = f"subfile,,start,{o['begin']},end,{o['end']},,:{track.path}"
        seek = position_in_track
    elif track.kind == "cdda":
        cmd += ["-f", "libcdio"]
    elif track.kind == "bluray" and track.options.get("playlist") is not None:
        cmd += ["-playlist", str(track.options["playlist"])]
    if seek > 0:
        cmd += ["-ss", f"{seek:.6f}"]
    if track.bounded:
        cmd += ["-t", f"{max(0.001, track.length - position):.6f}"]
    # моно копируется в оба канала без изменения громкости
    # (обычное "-ac 2" сделало бы его тише на 3 дБ)
    chain = ""
    if filters:                  # (коды включённых фильтров, параметры[, выравнивание])
        chain = effects.build(filters[0], filters[1], rate,
                              loud=len(filters) > 2 and filters[2])
    tail = spatial.headphones(rate)
    voice = spatial.downmix(channels)
    graph = spatial.hrir_graph(channels, chain, rate)
    if graph:
        return cmd + ["-i", source, "-filter_complex", graph, "-map", "[out]",
                      "-ar", str(rate), "-f", sample, "pipe:1"]
    if channels == 1:
        first = "pan=stereo|c0=c0|c1=c0"
    else:
        first = voice or ("aformat=channel_layouts=stereo" if channels > 2 else "")
    if chain or tail or voice:
        stages = [x for x in [first, chain] + tail if x]
        mix = ["-af", ",".join(stages)] + ([] if channels == 1 else ["-ac", "2"])
    else:
        mix = ["-af", first] if channels == 1 else ["-ac", "2"]
    return cmd + ["-i", source, "-map", "0:a:0", *mix, "-ar", str(rate),
                  "-f", sample, "pipe:1"]


MIN_FILL = 0.02       # наименьшая порция, подаваемая на выход, секунд
MAX_STEPS = 64        # предел шагов подачи за один вызов poll


class Decoder:
    """Один процесс ffmpeg и поток, читающий из него в ограниченный буфер."""

    def __init__(self, track, rate, sample, position=0.0, filters=None, fade=0):
        self.track, self.rate, self.sample, self.position = track, rate, sample, position
        self.filters = filters
        self.fade_left = self.fade_left_total = fade     # плавное нарастание, отсчётов
        self.frame = 2 * SAMPLE_BYTES[sample]
        self.limit = rate * self.frame * BUFFER_SECONDS
        self.buffer, self.error, self.done = bytearray(), "", False
        self.proc, self.closed = None, False
        self.cond = threading.Condition()
        threading.Thread(target=self._work, daemon=True, name="decoder").start()

    def _work(self):
        folder = None
        try:
            wav, channels = None, self.track.channels
            if needs_conversion(self.track):
                folder, wav = convert(self.track)
                channels = int(tags.read(wav)[0].get("_channels", 0))
            elif not channels and self.track.kind == "file":
                channels = int(tags.read(self.track.path)[0].get("_channels", 0))
            cmd = command(self.track, self.position, self.rate, self.sample, wav, channels,
                          self.filters)
            with tempfile.TemporaryFile() as log:
                with self.cond:
                    if self.closed:
                        return
                    self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stderr=log,
                                                 stdout=subprocess.PIPE, **tools.NO_WINDOW)
                total = 0
                with self.proc.stdout as pipe:
                    while chunk := pipe.read(65536):
                        total += len(chunk)
                        with self.cond:
                            while len(self.buffer) >= self.limit and not self.closed:
                                self.cond.wait()
                            if self.closed:
                                break
                            self.buffer += chunk
                code = self.proc.wait()
                if not self.closed and (code or not total):
                    log.seek(0)
                    lines = log.read().decode(errors="replace").strip().splitlines()
                    # перемотка в самый конец без звука - не ошибка
                    if code or lines or not self.position:
                        self.error = lines[-1] if lines else "в файле не найден звук"
        except (tools.PlayerError, OSError) as e:
            self.error = str(e)
        finally:
            if folder:
                folder.cleanup()
            self.done = True

    def read(self, size):
        """До size байт целыми отсчётами; b"" - данных пока нет или они кончились."""
        with self.cond:
            size = min(size, len(self.buffer)) // self.frame * self.frame
            data = bytes(self.buffer[:size])
            del self.buffer[:size]
            self.cond.notify()
        if data and self.fade_left > 0:
            data = self._fade_in(data)
        return data

    def _fade_in(self, data):
        """Короткое нарастание в начале после смены фильтров: без щелчка."""
        code = {"s16le": "h", "s32le": "i", "f32le": "f"}[self.sample]
        if sys.byteorder != "little":
            self.fade_left = 0
            return data
        samples = array.array(code)
        samples.frombytes(data)
        total = self.fade_left_total
        for i in range(0, min(len(samples) // 2, self.fade_left)):
            k = (total - self.fade_left + i) / total
            samples[2 * i] = type(samples[0])(samples[2 * i] * k)
            samples[2 * i + 1] = type(samples[0])(samples[2 * i + 1] * k)
        self.fade_left = max(0, self.fade_left - len(samples) // 2)
        return samples.tobytes()

    @property
    def exhausted(self):
        done = self.done          # порядок важен: сначала флаг, затем буфер
        return done and len(self.buffer) < self.frame

    def close(self):
        with self.cond:
            self.closed = True
            self.buffer.clear()
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
            self.cond.notify_all()


class Engine:
    """output: open(rate) -> (rate, формат), write(bytes) -> int, free(), buffered(),
    pause(), resume(), set_volume(0..100), close()."""

    def __init__(self, output, next_of=lambda track: None):
        self.output, self.next_of = output, next_of
        self.fixed_rate = 0          # 0 - исходная частота
        self.volume = 100
        self.filters = None          # (коды включённых фильтров, параметры) или None
        self.rate = 0
        self.sample = "s16le"
        self.current = self.upcoming = None
        self.paused = False
        self._reset()

    def _reset(self):
        self.segments = []           # (байт начала в выходном потоке, декодер)
        self.written, self.rest = 0, b""
        self.levels = deque()        # (байт конца блока, секунд, уровни) - для индикаторов

    def wanted_rate(self, track):
        if self.fixed_rate:
            return self.fixed_rate
        if not track.rate:
            track.rate = (tags.read(track.path)[2] if track.kind == "file" else 0) or 44100
        rate = track.rate
        while rate > 192000:         # DSD
            rate //= 2
        return rate

    def play(self, track, position=0.0):
        self.stop()
        self._open(track, position)

    def _open(self, track, position):
        wanted = self.wanted_rate(track)
        self.rate, self.sample = self.output.open(wanted)
        self.requested = wanted
        self.output.set_volume(self.volume)
        self._reset()
        self.current = Decoder(track, self.rate, self.sample, position, self.filters)
        self.segments = [(0, self.current)]

    def stop(self):
        for decoder in (self.current, self.upcoming):
            if decoder:
                decoder.close()
        self.current = self.upcoming = None
        self.paused = False
        self.output.close()
        self._reset()

    @property
    def active(self):
        return self.current is not None

    def _audible(self):
        """(декодер звучащей сейчас дорожки, сыграно байт с её начала)."""
        played = max(0, self.written - self.output.buffered())
        while len(self.segments) > 1 and self.segments[1][0] <= played:
            self.segments.pop(0)
        begin, decoder = self.segments[0]
        return decoder, played - begin

    @property
    def track(self):
        return self._audible()[0].track if self.segments else None

    def position(self):
        if not self.segments:
            return 0.0
        decoder, done = self._audible()
        value = decoder.position + done / (self.rate * decoder.frame)
        length = decoder.track.length
        return min(value, length) if length else value

    def toggle_pause(self):
        if not self.active:
            return
        self.paused = not self.paused
        if self.paused:
            self.output.pause()
        else:
            self.output.resume()

    def seek(self, position):
        if not self.active:
            return
        track, paused = self.track, self.paused
        if track.length:
            position = min(position, track.length - 0.2)
        self.play(track, max(0.0, position))
        if paused:
            self.toggle_pause()

    def set_volume(self, value):
        self.volume = int(value)
        if self.active:
            self.output.set_volume(self.volume)

    def set_filters(self, active, params=None, loud=0):
        """Смена фильтров на ходу. То, что уже ушло на выход (до полусекунды), доигрывает
        по-старому; новый декодер продолжает точно с того места, где кончились
        записанные данные: без разрыва, повтора и щелчка (короткое нарастание)."""
        spec = (tuple(c for c in effects.ORDER if c in active),
                {c: dict(v) for c, v in (params or {}).items()}, int(loud)
                ) if (active or loud) else None
        if spec == self.filters:
            return
        self.filters = spec
        if self.active:
            self._swap_decoder()

    def _swap_decoder(self):
        current = self.current
        if self.upcoming:                # следующая дорожка запускается заново
            self.upcoming.close()
            self.upcoming = None
        begin = self.segments[-1][0]
        position = current.position + (self.written - begin) / (self.rate * current.frame)
        track = current.track
        if current.exhausted and (current.error or not self.rest):
            return                       # дорожка уже целиком на выходе
        if track.length and position >= track.length - 0.05:
            return
        self.rest = b""
        while self.levels and self.levels[-1][0] > self.written:
            self.levels.pop()        # блоки того, что так и не ушло на выход
        current.close()
        fade = int(self.rate * 0.015)
        self.current = Decoder(track, self.rate, self.sample, position, self.filters, fade)
        self.segments[-1] = (self.written, self.current)

    def set_rate(self, rate):
        """Смена режима на ходу: выход открывается заново с того же места."""
        if rate != self.fixed_rate:
            self.fixed_rate = rate
            if self.active:
                self.seek(self.position())

    def poll(self):
        """Подаёт звук на выход. 'playing', 'paused', 'stopped' или 'finished'."""
        if not self.active:
            return "stopped"
        if self.paused:
            return "paused"
        self._prepare_next()
        # Звук подаётся порциями не меньше MIN_FILL секунд: иначе цикл идёт "в ногу с часами",
        # докладывая по 1-2 отсчёта, и один тик занимает секунды процессорного времени.
        # Audio is fed in pieces of at least MIN_FILL seconds; otherwise the loop follows the
        # clock one or two samples at a time and a single tick burns seconds of CPU time.
        smallest = self.current.frame * max(1, int(self.rate * MIN_FILL))
        for _ in range(MAX_STEPS):
            # на выход идут только целые отсчёты
            free = self.output.free() // self.current.frame * self.current.frame
            if free < smallest:
                break
            if self.rest:
                count = self.output.write(self.rest[:free]) if free else 0
                self.written += count
                self.rest = self.rest[count:]
                if self.rest:
                    break
                continue
            data = self.current.read(min(free, 65536))
            if data:
                self._measure(data)
                self.rest = data
                continue
            if not self.current.exhausted:
                break
            if self.current.error:
                # сначала доигрывается то, что уже отправлено на выход
                if self.output.buffered():
                    break
                message = f"{self.current.track.title}: {self.current.error}"
                self.stop()
                raise tools.PlayerError(message)
            self._prepare_next()
            nxt = self.upcoming
            if nxt and nxt.rate == self.rate and self.wanted_rate(nxt.track) == self.requested:
                self.current, self.upcoming = nxt, None      # без разрыва
                self.segments.append((self.written, nxt))
                continue
            if self.output.buffered():
                break
            if nxt:                  # другая частота: выход открывается заново
                track = nxt.track
                self.play(track)
                return "playing"
            self.stop()
            return "finished"
        return "playing"

    def _measure(self, data):
        """Уровни блоков до регулятора громкости; конец блока - в байтах выходного потока."""
        end = self.written
        frame = self.current.frame
        for frames, levels in meter.analyse(data, self.sample, self.rate):
            end += frames * frame
            self.levels.append((end, frames / self.rate, levels))
        while len(self.levels) > 2000:
            self.levels.popleft()

    def take_levels(self):
        """Блоки, которые успели прозвучать с прошлого вызова: [(секунд, уровни)]."""
        if not self.segments:
            return []
        played = max(0, self.written - self.output.buffered())
        result = []
        while self.levels and self.levels[0][0] <= played:
            _, seconds, levels = self.levels.popleft()
            result.append((seconds, levels))
        return result

    def _prepare_next(self):
        """Когда текущая дорожка декодирована целиком, запускается следующая."""
        if not self.current.done or self.current.error:
            return
        track = self.next_of(self.current.track)
        if self.upcoming and self.upcoming.track is not track:
            self.upcoming.close()    # список изменился
            self.upcoming = None
        if track and not self.upcoming:
            wanted = self.wanted_rate(track)
            rate = self.rate if wanted == self.requested else wanted
            self.upcoming = Decoder(track, rate, self.sample, 0.0, self.filters)
