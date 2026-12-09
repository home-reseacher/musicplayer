"""Набор откликов головы (HRIR) для режима HEADPHONES = "hrir" (без Qt).

Каталог с WAV-файлами вида  <имя>_distcm_<расстояние>_el_<высота>_az_<азимут>.wav
(база с восемью каналами: ушные и заушные микрофоны). Из них собираются два
многоканальных WAV для фильтра headphone (hrir=multich): по два канала (левое и правое
ухо) на каждую виртуальную колонку. Отрицательный азимут - слева."""
import glob
import hashlib
import os
import struct
import tempfile


def read(path):
    """(частота, [каналы - списки float]) из WAV с отсчётами float32."""
    with open(path, "rb") as f:
        data = f.read()
    fmt = data.index(b"fmt ")
    tag, channels, rate = struct.unpack("<HHI", data[fmt + 8:fmt + 16])
    bits = struct.unpack("<H", data[fmt + 22:fmt + 24])[0]
    if bits != 32 or tag not in (3, 0xFFFE):
        raise ValueError(f"{path}: нужны отсчёты float32")
    start = data.index(b"data")
    size = struct.unpack("<I", data[start + 4:start + 8])[0]
    values = struct.unpack("<%df" % (size // 4), data[start + 8:start + 8 + size])
    return rate, [list(values[c::channels]) for c in range(channels)]


def write(path, rate, channels):
    """WAV float32 из списка каналов равной длины."""
    frames = len(channels[0])
    flat = [x for frame in zip(*channels) for x in frame]
    payload = struct.pack("<%df" % len(flat), *flat)
    n = len(channels)
    header = (b"RIFF" + struct.pack("<I", 36 + len(payload)) + b"WAVE"
              + b"fmt " + struct.pack("<IHHIIHH", 16, 3, n, rate, rate * n * 4, n * 4, 32)
              + b"data" + struct.pack("<I", len(payload)))
    assert frames == len(channels[-1])
    with open(path, "wb") as f:
        f.write(header + payload)


def find(folder, distance, elevation, azimuth):
    pattern = os.path.join(glob.escape(folder), "**",
                           f"*_distcm_{distance}_el_{elevation}_az_{azimuth}.wav")
    found = sorted(glob.glob(pattern, recursive=True))
    if not found:
        raise FileNotFoundError(f"нет отклика: distcm {distance}, el {elevation}, az {azimuth}")
    return found[0]


def ears(folder, distance, elevation, azimuth, pair):
    rate, channels = read(find(folder, distance, elevation, azimuth))
    return rate, [channels[pair[0]], channels[pair[1]]]


# виртуальные колонки: (канал ffmpeg, азимут относительно фронта; минус - слева)
def speakers(layout, front, rear):
    if layout == "stereo":
        return [("FL", -front), ("FR", front)]
    return [("FL", -front), ("FR", front), ("FC", 0), ("LFE", 0), ("SL", -rear), ("SR", rear)]


def build(folder, distance, elevation, pair, front, rear, layout):
    """Путь к WAV для фильтра headphone (кэш во временной папке) и порядок каналов (map)."""
    layout_speakers = speakers(layout, front, rear)
    key = hashlib.sha1(repr((os.path.abspath(folder), distance, elevation, tuple(pair),
                             front, rear, layout)).encode()).hexdigest()[:12]
    path = os.path.join(tempfile.gettempdir(), f"mplayer-hrir-{layout}-{key}.wav")
    order = "|".join(name for name, _ in layout_speakers)
    if os.path.exists(path):
        return path, order
    rate, out = 0, []
    for _, azimuth in layout_speakers:
        rate, pair_channels = ears(folder, distance, elevation, azimuth, pair)
        out += pair_channels
    write(path + ".tmp", rate, out)
    os.replace(path + ".tmp", path)
    return path, order
