"""Чтение списков воспроизведения: M3U/M3U8, PLS, XSPF, JSPF, WPL/ZPL, ASX/WAX/WVX,
B4S, MPCPL. Возвращает пути файлов (потоки по сети и двоичные FPL не поддерживаются)."""
import html
import json
import os
import re
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlparse

from . import cue, formats, tools

EXTENSIONS = formats.PLAYLIST_FILES
STREAM = re.compile(r"^[a-z][a-z0-9+.-]{1,}://", re.IGNORECASE)
DRIVE = re.compile(r"^[a-z]:[\\/]", re.IGNORECASE)
MAX_ENTRIES = 200000


def _text(raw):
    return cue.decode(raw)


def _m3u(raw):
    return [ln.strip() for ln in _text(raw).splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")], False


def _pls(raw):
    found = re.findall(r"^\s*file(\d+)\s*=\s*(.*?)\s*$", _text(raw), re.IGNORECASE | re.MULTILINE)
    return [value for _, value in sorted(found, key=lambda x: int(x[0]))], False


def _tags(pattern):
    def read(raw):
        found = re.findall(pattern, _text(raw), re.IGNORECASE | re.MULTILINE)
        return [html.unescape(x.strip()) for x in found if x.strip()], False
    return read


def _xspf(raw):
    # внешние сущности и DOCTYPE не нужны; их отсутствие закрывает атаки на разбор XML
    if re.search(rb"<!(ENTITY|DOCTYPE)", raw, re.IGNORECASE):
        raise tools.PlayerError("XML со своими сущностями не разбирается")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise tools.PlayerError(f"XML: {e}") from e
    return [(e.text or "").strip() for e in root.iter()
            if isinstance(e.tag, str) and e.tag.rsplit("}", 1)[-1].lower() == "location"
            and (e.text or "").strip()], True


def _jspf(raw):
    try:
        tracks = json.loads(_text(raw)).get("playlist", {}).get("track", [])
    except (ValueError, AttributeError) as e:
        raise tools.PlayerError(f"JSPF: {e}") from e
    found = []
    for item in tracks if isinstance(tracks, list) else []:
        location = item.get("location") if isinstance(item, dict) else None
        found += [location] if isinstance(location, str) else list(location or [])
    return [x for x in found if isinstance(x, str) and x.strip()], True


PARSERS = {
    ".m3u": _m3u, ".m3u8": _m3u, ".pls": _pls, ".xspf": _xspf, ".jspf": _jspf,
    ".wpl": _tags(r"<media\b[^>]*?\bsrc\s*=\s*\"([^\"]*)\""),
    ".zpl": _tags(r"<media\b[^>]*?\bsrc\s*=\s*\"([^\"]*)\""),
    ".asx": _tags(r"<ref\b[^>]*?\bhref\s*=\s*[\"']([^\"']*)[\"']"),
    ".wax": _tags(r"<ref\b[^>]*?\bhref\s*=\s*[\"']([^\"']*)[\"']"),
    ".wvx": _tags(r"<ref\b[^>]*?\bhref\s*=\s*[\"']([^\"']*)[\"']"),
    ".b4s": _tags(r"\bPlaystring\s*=\s*\"([^\"]*)\""),
    ".mpcpl": _tags(r"^[ \t]*\d+[ \t]*,[ \t]*filename[ \t]*,[ \t]*(.*?)[ \t\r]*$"),
}


def find_ignoring_case(path):
    """Существующий путь, отличающийся от path только регистром (списки из Windows)."""
    if os.path.exists(path):
        return path
    head = os.path.abspath(path)
    parts = []
    while True:
        up, name = os.path.split(head)
        if up == head:
            break
        parts.insert(0, name)
        head = up
    current = head
    for name in parts:
        try:
            options = os.listdir(current)
        except OSError:
            return None
        match = name if name in options else next(
            (o for o in options if o.casefold() == name.casefold()), None)
        if match is None:
            return None
        current = os.path.join(current, match)
    return current


def resolve(entry, base, uri=False):
    """Путь записи списка или None для сетевого потока. Не найденный файл тоже
    возвращается (с лучшим предположением), проверку делает вызывающий."""
    entry = entry.strip().strip('"')
    if entry.lower().startswith("file:") and not entry.lower().startswith("file://"):
        entry = entry[5:]                           # "file:C:\\Музыка\\a.mp3" (Winamp)
    elif entry.lower().startswith("file://"):
        entry = unquote(urlparse(entry).path)
        if re.match(r"^/[a-z]:/", entry, re.IGNORECASE):
            entry = entry[1:]
    elif STREAM.match(entry):
        return None
    elif uri:
        entry = unquote(entry)
    if os.sep == "/" and "\\" in entry:
        entry = entry.replace("\\", "/")           # путь Windows
    entry = os.path.expanduser(entry)
    candidates = []
    if os.path.isabs(entry) and not DRIVE.match(entry):
        candidates.append(entry)
    elif not DRIVE.match(entry):
        candidates.append(os.path.join(base, entry))
    for candidate in candidates:
        found = find_ignoring_case(os.path.normpath(candidate))
        if found:
            return found
    # чужой диск или чужой каталог (D:/Music/Band/a.mp3): ищем хвост пути рядом со списком
    parts = [p for p in re.split(r"[\\/]+", entry) if p and not re.match(r"^[a-z]:$", p, re.I)]
    for i in range(len(parts)):
        found = find_ignoring_case(os.path.join(base, *parts[i:]))
        if found:
            return found
    return os.path.normpath(candidates[0]) if candidates else entry


def read(path, errors=None):
    """Пути из файла списка. Ошибки разбора и пропущенные записи идут в errors."""
    errors = [] if errors is None else errors
    name = os.path.basename(path)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".fpl":
        raise tools.PlayerError("двоичный список foobar2000 (.fpl) не поддерживается: "
                                "сохраните его как M3U8")
    if ext not in PARSERS:
        raise tools.PlayerError(f"неизвестный тип списка {ext}")
    with open(path, "rb") as f:
        raw = f.read(64 * 1024 * 1024)
    entries, uri = PARSERS[ext](raw)
    base = os.path.dirname(os.path.abspath(path))
    result = []
    for entry in entries[:MAX_ENTRIES]:
        found = resolve(entry, base, uri)
        if found is None:
            errors.append(f"{name}: поток не поддерживается: {entry}")
        elif not os.path.exists(found):
            errors.append(f"{name}: не найден файл: {entry}")
        else:
            result.append(found)
    if not entries:
        errors.append(f"{name}: в списке нет записей")
    return result
