"""Сведения о файлах через консольный MediaInfo: пачкой за один запуск."""
import json
import os
from functools import lru_cache

from . import tags, tools
from .track import Track

TAGS = {"Title": "title", "Performer": "artist", "Album": "album",
        "Album_Performer": "albumartist", "Track_Position": "track",
        "Recorded_Date": "date", "Genre": "genre"}
MAX_FILES = 50
MAX_COMMAND = 28000          # ограничение длины командной строки Windows


@lru_cache(maxsize=None)
def _is_cli(path):
    """Оконная версия MediaInfo не подходит: она не печатает результат."""
    try:
        out = tools.run([path, "--Version"], timeout=10, check=False).stdout
    except tools.PlayerError:
        return False
    return b"MediaInfo" in out


def executable():
    path = tools.find("mediainfo")
    return path if path and _is_cli(path) else None


def parse(text):
    """{путь: [разделы]} из вывода --Output=JSON (один объект или список)."""
    data = json.loads(text)
    result = {}
    for item in data if isinstance(data, list) else [data]:
        media = item.get("media") if isinstance(item, dict) else None
        if media:
            result[media.get("@ref", "")] = media.get("track", [])
    return result


def query(paths):
    exe = executable()
    if not exe:
        raise tools.PlayerError("не найден консольный MediaInfo")
    out = tools.run([exe, "--Output=JSON", *paths], timeout=30 + 5 * len(paths),
                    check=False).stdout.decode("utf-8", errors="replace")
    try:
        found = parse(out)
    except (ValueError, AttributeError) as e:
        raise tools.PlayerError("MediaInfo вернул непонятный ответ") from e
    keys = {os.path.normcase(os.path.normpath(k)): v for k, v in found.items()}
    return {p: keys[k] for p in paths
            if (k := os.path.normcase(os.path.normpath(p))) in keys}


def number(value):
    """Первое число из значения вида "48000" или "48000 / 24000"."""
    try:
        return float(str(value).split("/")[0])
    except ValueError:
        return 0.0


def to_track(path, sections):
    """Строка плейлиста или None, если сведений недостаточно."""
    general = next((s for s in sections if s.get("@type") == "General"), {})
    audio = next((s for s in sections if s.get("@type") == "Audio"), None)
    if not audio:
        return None
    rate = int(number(audio.get("SamplingRate", 0)))
    duration = number(audio.get("Duration") or general.get("Duration") or 0)
    if not rate or not duration:
        return None
    found = {ours: str(general[key]).strip() for key, ours in TAGS.items()
             if general.get(key)}
    track = Track(
        path=path, length=duration, rate=rate,
        channels=int(number(audio.get("Channels", 0))),
        format=str(audio.get("Format", "")),
        bitrate=int(number(audio.get("BitRate") or general.get("OverallBitRate") or 0)),
        mode=str(audio.get("BitRate_Mode") or general.get("OverallBitRate_Mode") or ""))
    track.apply(tags.merge_own(path, found))
    track.title = track.title or os.path.splitext(os.path.basename(path))[0]
    return track


def summarize(path, sections):
    """Главное о файле для панели проигрывателя (числа и исходные строки)."""
    general = next((s for s in sections if s.get("@type") == "General"), {})
    audio = next((s for s in sections if s.get("@type") == "Audio"), {})
    found = {ours: str(general[key]).strip() for key, ours in TAGS.items() if general.get(key)}
    own = tags.merge_own(path, found)
    name = " ".join(x for x in (str(audio.get("Format", "")),
                                str(audio.get("Format_Profile", ""))) if x)
    return {
        "format": name,
        "compression": str(audio.get("Compression_Mode", "")),
        "rate": int(number(audio.get("SamplingRate", 0))),
        "depth": int(number(audio.get("BitDepth", 0))),
        "channels": int(number(audio.get("Channels", 0))),
        "bitrate": int(number(audio.get("BitRate") or general.get("OverallBitRate") or 0)),
        "mode": str(audio.get("BitRate_Mode") or general.get("OverallBitRate_Mode") or ""),
        "size": int(number(general.get("FileSize", 0))),
        "library": str(general.get("Encoded_Library") or audio.get("Encoded_Library") or ""),
        "album": own.get("album", ""), "number": own.get("track", ""),
        "year": str(own.get("date", ""))[:4], "genre": own.get("genre", ""),
    }


def summary(path):
    sections = query([path]).get(path)
    if not sections:
        raise tools.PlayerError("MediaInfo не смог прочитать файл")
    return summarize(path, sections)


LABELS = {
    "Format": "Формат", "Format_Version": "Версия формата",
    "Format_Profile": "Профиль", "Format_Settings_Mode": "Режим стерео",
    "FileSize": "Размер файла", "Duration": "Длительность",
    "OverallBitRate": "Общий битрейт", "OverallBitRate_Mode": "Режим общего битрейта",
    "BitRate": "Битрейт", "BitRate_Mode": "Режим битрейта", "Channels": "Каналы",
    "SamplingRate": "Частота дискретизации", "BitDepth": "Разрядность, бит",
    "FrameRate": "Кадров в секунду", "SamplesPerFrame": "Отсчётов в кадре",
    "Compression_Mode": "Сжатие", "StreamSize": "Размер потока",
    "Encoded_Library": "Кодировщик", "Encoded_Library_Settings": "Настройки кодирования",
    "Title": "Название", "Album": "Альбом", "Performer": "Исполнитель",
    "Album_Performer": "Исполнитель альбома", "Track_Position": "Номер дорожки",
    "Recorded_Date": "Дата записи", "Genre": "Жанр", "Composer": "Композитор",
    "File_Modified_Date_Local": "Изменён",
}
HIDDEN = {"@type", "@typeorder", "extra", "Track", "File_Modified_Date", "AudioCount",
          "StreamSize_Proportion", "SamplingCount", "FrameCount"}
VALUES = {"VBR": "переменный (VBR)", "CBR": "постоянный (CBR)", "Lossy": "с потерями",
          "Lossless": "без потерь"}


def show(key, value):
    if key in ("FileSize", "StreamSize"):
        size = number(value)
        return f"{size / 1048576:.2f} МиБ" if size >= 1048576 else f"{size / 1024:.1f} КиБ"
    if key == "Duration":
        seconds = int(round(number(value)))
        return f"{seconds // 60}:{seconds % 60:02}"
    if key in ("BitRate", "OverallBitRate"):
        return f"{number(value) / 1000:.0f} кбит/с"
    if key == "SamplingRate":
        return f"{number(value) / 1000:g} кГц"
    return VALUES.get(str(value), str(value).strip())


def details(path):
    """[(раздел, [(название, значение)])] для окна сведений о файле."""
    sections = query([path]).get(path)
    if not sections:
        raise tools.PlayerError("MediaInfo не смог прочитать файл")
    names = {"General": "Общее", "Audio": "Звук", "Image": "Обложка", "Video": "Видео",
             "Menu": "Главы"}
    result = []
    for section in sections:
        rows = dict(section)
        if section.get("@type") == "General":
            own = tags.merge_own(path, {})   # русские теги в верной кодировке
            for key, ours in TAGS.items():
                if own.get(ours):
                    rows[key] = own[ours]
        result.append((names.get(section.get("@type"), section.get("@type", "")),
                       [(LABELS.get(k, k), show(k, v)) for k, v in rows.items()
                        if k not in HIDDEN and isinstance(v, (str, int, float))]))
    return result
