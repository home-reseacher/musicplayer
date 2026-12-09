"""Разбор CUE: один файл на альбом, файл на дорожку, "non-compliant" вариант EAC,
BIN/MOTOROLA образы, смешанные диски, встроенные CUE, разные кодировки."""
import re
from pathlib import Path

from . import formats, tags, tools
from .track import Track

SECTOR = {"AUDIO": 2352, "CDG": 2448, "MODE1/2048": 2048, "MODE1/2352": 2352,
          "MODE2/2048": 2048, "MODE2/2324": 2324, "MODE2/2336": 2336,
          "MODE2/2352": 2352, "CDI/2336": 2336, "CDI/2352": 2352}


def decode(raw):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    if b"\0" in raw[:200]:
        return raw.decode("utf-16-le" if raw[1:2] == b"\0" else "utf-16-be")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    try:  # японские диски: признак - кана
        text = raw.decode("cp932")
        if len(re.findall("[ぁ-ヿ]", text)) >= 3:
            return text
    except UnicodeDecodeError:
        pass
    words = re.findall(rb"[\xc0-\xff\xa8\xb8]{3,}", raw)
    # несколько "слов" целиком из верхней половины таблицы - кириллица
    return raw.decode("cp1251" if len(words) >= 2 else "cp1252", errors="replace")


def _value(rest):
    rest = rest.strip()
    if len(rest) > 1 and rest[0] == '"':
        end = rest.rfind('"')
        return rest[1:end] if end else rest[1:]
    return rest


def msf(text):
    m = re.fullmatch(r"(\d+):(\d+):(\d+)", text)
    if not m:
        raise tools.PlayerError(f"CUE: неверное время {text!r}")
    minutes, seconds, frames = map(int, m.groups())
    return (minutes * 60 + seconds) * 75 + frames


def parse(text):
    """(сведения о диске, список дорожек)."""
    disc, entries = {}, []
    current_file = current = None
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if not parts:
            continue
        cmd, rest = parts[0].upper(), parts[1] if len(parts) > 1 else ""
        target = current if current is not None else disc
        if cmd == "FILE":
            m = re.fullmatch(r'\s*(?:"(.*)"|(.*?))(?:\s+(BINARY|MOTOROLA|WAVE|MP3|AIFF|FLAC))?\s*',
                             rest, re.IGNORECASE)
            current_file = (m.group(1) if m.group(1) is not None else m.group(2),
                            (m.group(3) or "WAVE").upper())
        elif cmd == "TRACK":
            bits = rest.split()
            if not bits or not bits[0].isdigit():
                continue
            current = {"number": int(bits[0]), "indexes": {},
                       "mode": bits[1].upper() if len(bits) > 1 else "AUDIO"}
            entries.append(current)
        elif cmd == "INDEX" and current is not None:
            bits = rest.split()
            if len(bits) == 2 and current_file:
                # файл запоминается для каждого индекса: так работает вариант EAC
                current["indexes"][int(bits[0])] = (current_file, msf(bits[1]))
        elif cmd in ("TITLE", "PERFORMER", "SONGWRITER", "ISRC", "CATALOG"):
            target[cmd.lower()] = _value(rest)
        elif cmd == "REM":
            bits = rest.split(None, 1)
            if len(bits) == 2:
                target[bits[0].lower()] = _value(bits[1])
    return disc, entries


def resolve(folder, name):
    """Находит файл из CUE: другой регистр, чужой путь, перекодированный формат."""
    exact = folder / name
    if exact.is_file():
        return exact
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    try:
        files = [p for p in folder.iterdir() if p.is_file()]
    except OSError:
        files = []
    for p in files:
        if p.name.lower() == base.lower():
            return p
    stem = Path(base).stem.lower()
    for p in files:
        if p.stem.lower() in (stem, base.lower()) and p.suffix.lower()[1:] in formats.DIRECT:
            return p
    raise tools.PlayerError(f"CUE: не найден файл {name}")


def build(disc, entries, locate, source):
    """Превращает разобранный CUE в дорожки. locate(имя) -> путь к файлу."""
    if not entries:
        raise tools.PlayerError(f"CUE без дорожек: {source}")
    # байтовые смещения в двоичных образах: секторы дорожек бывают разного размера
    offsets, last = {}, {}
    for e in entries:
        for number in sorted(e["indexes"]):
            (name, ftype), frame = e["indexes"][number]
            if ftype in ("BINARY", "MOTOROLA"):
                prev_frame, prev_byte, prev_size = last.get(name, (0, 0, SECTOR.get(e["mode"], 2352)))
                byte = prev_byte + (frame - prev_frame) * prev_size
                offsets[id(e), number] = byte
                last[name] = (frame, byte, SECTOR.get(e["mode"], 2352))
    result, infos = [], {}
    for i, e in enumerate(entries):
        if e["mode"] not in ("AUDIO", "CDG") or not e["indexes"]:
            continue  # дорожки с данными не играем
        number = 1 if 1 in e["indexes"] else max(e["indexes"])
        file_ref, frame = e["indexes"][number]
        path = str(locate(file_ref[0]))
        # конец: начало следующей дорожки в том же файле
        end_frame = end_entry = None
        for nxt in entries[i + 1:]:
            same = [(n, v) for n, v in sorted(nxt["indexes"].items()) if v[0] == file_ref]
            if same:
                chosen = dict(same)
                # перед дорожкой данных останавливаемся на её первом индексе
                n = 1 if 1 in chosen and nxt["mode"] == "AUDIO" else min(chosen)
                end_frame, end_entry = chosen[n][1], (nxt, n)
            break
        t = Track(path=path, title=e.get("title", ""),
                  artist=e.get("performer") or disc.get("performer", ""),
                  album=disc.get("title", ""), number=str(e["number"]),
                  date=disc.get("date", ""), genre=disc.get("genre", ""))
        if file_ref[1] in ("BINARY", "MOTOROLA"):
            if e["mode"] == "CDG":
                raise tools.PlayerError("CUE: образы CD+G (сектор 2448) не поддерживаются")
            begin = offsets[id(e), number]
            if end_entry:
                end = offsets[id(end_entry[0]), end_entry[1]]
            else:
                size = Path(path).stat().st_size
                end = begin + (size - begin) // 2352 * 2352
            t.kind, t.rate, t.channels = "raw", 44100, 2
            t.length = (end - begin) / 176400
            t.options = {"begin": begin, "end": end,
                         "format": "s16be" if file_ref[1] == "MOTOROLA" else "s16le"}
        else:
            t.start = frame / 75
            if path not in infos:
                infos[path] = tags.read(path)
            t.rate = infos[path][2]
            t.channels = int(infos[path][0].get("_channels", 0))
            if end_frame is not None:
                t.length, t.bounded = end_frame / 75 - t.start, True
            else:
                t.length = max(0.0, infos[path][1] - t.start)
        t.title = t.title or f"Дорожка {e['number']:02}"
        result.append(t)
    if not result:
        raise tools.PlayerError("CUE: на диске нет аудиодорожек")
    return result


def _locator(path, entries):
    found = {}

    def locate(name):
        if name not in found:
            try:
                found[name] = resolve(path.parent, name)
            except tools.PlayerError:
                # один FILE и неверное имя: пробуем имя самого CUE
                names = {v[0][0] for e in entries for v in e["indexes"].values()}
                if len(names) != 1:
                    raise
                found[name] = resolve(path.parent, path.stem + Path(name).suffix)
        return found[name]

    return locate


def referenced(path):
    """Аудиофайлы, на которые ссылается CUE. Быстро: звук не читается."""
    path = Path(path)
    entries = parse(decode(path.read_bytes()))[1]
    locate = _locator(path, entries)
    names = {v[0][0] for e in entries for v in e["indexes"].values()}
    if not names:
        raise tools.PlayerError(f"CUE без дорожек: {path.name}")
    return {str(locate(name)) for name in names}


def load(path):
    path = Path(path)
    disc, entries = parse(decode(path.read_bytes()))
    locate = _locator(path, entries)
    return build(disc, entries, locate, path.name)


def load_embedded(audio_path, text):
    """CUE, записанный в тег CUESHEET внутри FLAC/APE/WV."""
    disc, entries = parse(text)
    return build(disc, entries, lambda _: audio_path, audio_path)
