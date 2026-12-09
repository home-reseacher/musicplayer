"""Вывод звука через системную программу (aplay или pacat) в обход QtMultimedia.
Только Linux. Интерфейс тот же, что у audio.QtOutput."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from array import array

from .engine import SAMPLE_BYTES, gain
from .tools import PlayerError

ALSA_FORMATS = {"s16le": "S16_LE", "s32le": "S32_LE", "f32le": "FLOAT_LE"}
# pacat называет вещественный формат иначе, чем ffmpeg
PULSE_FORMATS = {"s16le": "s16le", "s32le": "s32le", "f32le": "float32le"}
TYPES = {"s16le": "h", "s32le": "i", "f32le": "f"}
LATENCY = 0.2                 # секунд в буфере самой программы вывода
CAPACITY = 0.5                # сколько секунд держать отправленными вперёд

OUTPUTS = {
    "aplay": ("ALSA (aplay)", lambda exe, rate, sample: [
        exe, "-q", "-t", "raw", "-f", ALSA_FORMATS[sample], "-r", str(rate), "-c", "2",
        f"--buffer-time={int(LATENCY * 1e6)}"]),
    "pacat": ("PulseAudio (pacat)", lambda exe, rate, sample: [
        exe, "--raw", f"--format={PULSE_FORMATS[sample]}", f"--rate={rate}", "--channels=2",
        f"--latency-msec={int(LATENCY * 1000)}", "--client-name=mplayer"]),
}


def available():
    if sys.platform == "win32":
        return {}
    return {name: label for name, (label, _) in OUTPUTS.items() if shutil.which(name)}


def scale(data, sample, factor):
    values = array(TYPES[sample], data)
    if sys.byteorder == "big":
        values.byteswap()
    convert = float if sample == "f32le" else int
    values = array(values.typecode, (convert(v * factor) for v in values))
    if sys.byteorder == "big":
        values.byteswap()
    return values.tobytes()


class PipeOutput:
    def __init__(self, name):
        self.name, self.preferred = name, "s16le"
        self.proc = self.log = None
        self.level = 100

    def open(self, rate):
        self.close()
        exe = shutil.which(self.name)
        if not exe:
            raise PlayerError(f"не найдена программа {self.name}")
        self.sample = self.preferred
        self.frame = 2 * SAMPLE_BYTES[self.sample]
        self.speed = rate * self.frame           # байт в секунду
        self.log = tempfile.TemporaryFile()
        try:
            self.proc = subprocess.Popen(
                OUTPUTS[self.name][1](exe, rate, self.sample), stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL, stderr=self.log, bufsize=0)
        except OSError as e:
            raise PlayerError(str(e)) from e
        os.set_blocking(self.proc.stdin.fileno(), False)
        self.written, self.started, self.paused_at = 0, None, None
        self.rest = b""                          # уже принято, но ещё не в канале
        return rate, self.sample

    def _fail(self):
        self.log.seek(0)
        lines = self.log.read().decode(errors="replace").strip().splitlines()
        raise PlayerError(f"{self.name}: {lines[-1] if lines else 'программа завершилась'}")

    def _flush(self):
        if self.rest:
            try:
                count = os.write(self.proc.stdin.fileno(), self.rest)
            except BlockingIOError:
                return
            except OSError:
                self._fail()
            self.rest = self.rest[count:]

    def write(self, data):
        if self.proc.poll() is not None:
            self._fail()
        self._flush()
        data = data[: len(data) // self.frame * self.frame]
        if self.rest or not data:
            return 0
        self.rest = (data if self.level >= 100
                     else scale(data, self.sample, gain(self.level)))
        if self.started is None:
            self.started = time.monotonic()
        self.written += len(data)
        self._flush()
        return len(data)

    def buffered(self):
        """Сколько байт отправлено, но ещё не прозвучало (оценка по часам)."""
        if not self.proc or self.started is None:
            return 0
        if self.proc.poll() is not None:
            self._fail()
        self._flush()
        now = self.paused_at or time.monotonic()
        played = (now - self.started - LATENCY) * self.speed
        if played > self.written:    # данные кончались: часы не должны убегать вперёд
            self.started = now - LATENCY - self.written / self.speed
            played = self.written
        return int(self.written - max(0, played)) // self.frame * self.frame

    def free(self):
        if not self.proc or self.paused_at:
            return 0
        if self.proc.poll() is not None:
            self._fail()
        self._flush()
        if self.rest:
            return 0
        return max(0, int(CAPACITY * self.speed) - self.buffered())

    def pause(self):
        if self.proc and not self.paused_at:
            self.paused_at = time.monotonic()
            self.proc.send_signal(signal.SIGSTOP)

    def resume(self):
        if self.proc and self.paused_at:
            if self.started is not None:
                self.started += time.monotonic() - self.paused_at
            self.paused_at = None
            self.proc.send_signal(signal.SIGCONT)

    def set_volume(self, value):
        self.level = value       # при 100 звук передаётся без изменений

    def close(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        if self.log:
            self.log.close()
        self.proc = self.log = None
