"""Вывод звука через QtMultimedia."""
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices

from .engine import gain
from .tools import PlayerError

FORMATS = (("s16le", QAudioFormat.SampleFormat.Int16),
           ("s32le", QAudioFormat.SampleFormat.Int32),
           ("f32le", QAudioFormat.SampleFormat.Float))


class QtOutput:
    def __init__(self):
        self.sink = self.io = None
        self.preferred = "s16le"     # формат, который пробуется первым

    def open(self, rate):
        """Открывает устройство. Если частота не поддерживается, берётся другая."""
        self.close()
        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            raise PlayerError("не найдено устройство вывода звука")
        for candidate in (rate, 48000, 44100, 96000):
            for name, sample in sorted(FORMATS, key=lambda f: f[0] != self.preferred):
                fmt = QAudioFormat()
                fmt.setSampleRate(candidate)
                fmt.setChannelCount(2)
                fmt.setSampleFormat(sample)
                if not device.isFormatSupported(fmt):
                    continue
                self.sink = QAudioSink(device, fmt)
                self.sink.setBufferSize(fmt.bytesForDuration(500_000))
                self.io = self.sink.start()
                if self.io is None or self.sink.error() == QAudio.Error.OpenError:
                    self.close()
                    continue
                return candidate, name
        raise PlayerError("устройство вывода не принимает ни один формат")

    def write(self, data):
        return max(0, self.io.write(data))

    def free(self):
        return self.sink.bytesFree() if self.sink else 0

    def buffered(self):
        if not self.sink:
            return 0
        return max(0, self.sink.bufferSize() - self.sink.bytesFree())

    def pause(self):
        self.sink.suspend()

    def resume(self):
        self.sink.resume()

    def set_volume(self, value):
        # при 100% громкость потока не трогается совсем
        if value < 100 or self.sink.volume() < 0.999:
            self.sink.setVolume(gain(value))

    def close(self):
        if self.sink:
            self.sink.stop()
            self.sink.deleteLater()
        self.sink = self.io = None
