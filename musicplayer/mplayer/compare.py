"""Проверка звука: что именно плеер отдаёт на выход, в сравнении с mpg123.

allplayer --compare файл.mp3
"""
import math
import platform
import subprocess
import sys
import tempfile
import wave
from array import array
from pathlib import Path

from . import engine, library, tools


def samples(data):
    a = array("h", data[: len(data) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    return a


def stats(a):
    """(пик в дБ, средний уровень в дБ, число отсчётов на пределе)."""
    db = lambda x: 20 * math.log10(x / 32768) if x else float("-inf")
    peak = max(max(a), -min(a)) if a else 0
    rms = math.sqrt(sum(x * x for x in a) / len(a)) if a else 0
    full = a.count(32767) + a.count(-32768)
    return db(peak), db(rms), full


def difference(ours, theirs, search=3000):
    """(сдвиг в отсчётах, наибольшее расхождение) для стерео 16 бит.
    Декодеры могут отрезать разное число отсчётов в начале, поэтому ищется сдвиг."""
    a, b = ours[::2], theirs[::2]
    window = 2000
    # самое громкое место из нескольких: по тишине сдвиг не определить
    places = range(search, max(search + 1, len(a) - window - search), max(1, len(a) // 40))
    start = max(places, key=lambda s: sum(map(abs, a[s:s + window])))
    part = a[start:start + window]
    lags = [k for k in range(-search, search + 1)
            if 0 <= start + k and start + k + len(part) <= len(b)]
    if not lags:
        raise tools.PlayerError("файл слишком короткий для сравнения")
    lag = min(lags, key=lambda k: sum(abs(x - y) for x, y in
                                      zip(part, b[start + k:start + k + len(part)])))
    shift = lag * 2
    x = ours[max(0, -shift):]
    y = theirs[max(0, shift):]
    return lag, max((abs(p - q) for p, q in zip(x, y)), default=0)


def decode_as_player(path):
    """Те же команда и параметры, что при воспроизведении, вывод 16 бит."""
    track = library.load_file(path)[0]
    cmd = engine.command(track, 0.0, track.rate, "s16le", channels=track.channels)
    return track, cmd, tools.run(cmd, timeout=600).stdout


def read_wav(path):
    with wave.open(str(path), "rb") as f:
        if f.getsampwidth() != 2 or f.getnchannels() != 2:
            raise tools.PlayerError(f"{path}: нужен WAV 16 бит стерео")
        return samples(f.readframes(f.getnframes()))


def records(first, second, search=3 * 44100):
    """Сравнивает две записи с устройства вывода: сдвиг, усиление и остаток."""
    a, b = read_wav(first)[::2], read_wav(second)[::2]     # левый канал
    loud = [i for i in range(0, len(a), 64) if abs(a[i]) > 500]
    if not loud or len(b) < 8000:
        raise tools.PlayerError("в записи тишина или она слишком короткая")
    # окно после начала звука; запись должна содержать и это место, и сдвиг
    start = min(loud[0] + 44100, max(0, min(len(a), len(b)) - 8000))
    part = a[start:start + 4000]

    def error(lag, count, step):
        other = b[start + lag:start + lag + count]
        if len(other) < count:
            return float("inf")
        # поправка на громкость, чтобы сдвиг находился и при разном уровне
        x, y = part[:count:step], other[::step]
        energy = sum(v * v for v in x)
        gain = sum(p * q for p, q in zip(x, y)) / energy if energy else 0
        # остаток в долях сигнала, иначе тишина выглядела бы лучшим совпадением
        total = sum(q * q for q in y)
        if not total:
            return float("inf")
        return sum((q - gain * p) ** 2 for p, q in zip(x, y)) / total

    lags = range(max(-search, -start), search + 1)
    rough = sorted(lags, key=lambda k: error(k, 300, 1))[:20]
    lag = min(rough, key=lambda k: error(k, len(part), 1))
    x = a[max(0, -lag):]
    y = b[max(0, lag):]
    count = min(len(x), len(y), start + 5 * 44100)
    x, y = x[start:count], y[start:count]
    energy = sum(v * v for v in x)
    signal = sum(v * v for v in y)
    if not energy or not signal:
        raise tools.PlayerError("не удалось совместить записи")
    gain = sum(p * q for p, q in zip(x, y)) / energy
    rest = sum((q - gain * p) ** 2 for p, q in zip(x, y)) / signal
    level = 20 * math.log10(abs(gain)) if gain else float("-inf")
    noise = 10 * math.log10(rest) if rest else float("-inf")
    return lag, level, noise


def records_report(first, second):
    result = []
    for path in (first, second):
        peak, rms, full = stats(read_wav(path))
        result.append(f"{path}: пик {peak:.2f} дБ, средний {rms:.2f} дБ, на пределе {full}")
    lag, level, noise = records(first, second)
    result.append(f"Сдвиг {lag}; вторая громче первой на {level:.2f} дБ; "
                  f"остаток после поправки {noise:.1f} дБ")
    if noise > -50:
        result.append("ВЫВОД: форма сигнала различается")
    elif abs(level) > 0.2:
        result.append("ВЫВОД: форма совпадает, различается только уровень")
    else:
        result.append("ВЫВОД: на устройство идёт одинаковый сигнал")
    return "\n".join(result)


def output_report():
    try:
        from PySide6 import __version__
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtMultimedia import QMediaDevices
    except ImportError:
        return "Qt: PySide6 не установлен"
    app = QCoreApplication.instance() or QCoreApplication([])
    device = QMediaDevices.defaultAudioOutput()
    preferred = device.preferredFormat()
    app.processEvents()
    return (f"Qt {__version__}, устройство: {device.description()}\n"
            f"родной формат: {preferred.sampleRate()} Гц, "
            f"{preferred.channelCount()} кан., {preferred.sampleFormat()}")


def report(path, out_dir="."):
    track, cmd, data = decode_as_player(path)
    target = Path(out_dir) / "player.wav"
    with wave.open(str(target), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(track.rate)
        f.writeframes(data)
    ours = samples(data)
    line = "пик {:.2f} дБ, средний {:.2f} дБ, отсчётов на пределе {}"
    result = [f"Система: {platform.platform()}", output_report(),
              "Команда: " + subprocess.list2cmdline(cmd),
              f"Плеер:  {line.format(*stats(ours))}", f"Записано: {target}"]
    mpg123 = tools.find("mpg123")
    if not mpg123:
        result.append("mpg123 не найден: сравнение пропущено")
        return "\n".join(result)
    with tempfile.TemporaryDirectory() as folder:
        reference = str(Path(folder) / "mpg123.wav")
        tools.run([mpg123, "-q", "-e", "s16", "--stereo", "-w", reference, track.path],
                  timeout=600)
        with wave.open(reference, "rb") as f:
            rate = f.getframerate()
            theirs = samples(f.readframes(f.getnframes()))
    result.append(f"mpg123: {line.format(*stats(theirs))}")
    if rate != track.rate:
        result.append(f"Разная частота: плеер {track.rate}, mpg123 {rate}")
    else:
        lag, biggest = difference(ours, theirs)
        result.append(f"Сдвиг {lag} отсчётов, наибольшее расхождение {biggest} из 32768")
        result.append("ВЫВОД: декодирование совпадает, искать нужно в выводе звука"
                      if biggest <= 8 else "ВЫВОД: декодированный звук различается")
    return "\n".join(result)
