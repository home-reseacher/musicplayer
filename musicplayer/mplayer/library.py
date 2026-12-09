"""Список дорожек. Сначала быстрый обход папок без запуска программ (collect),
затем разбор каждой строки: теги, длительность, CUE, образы (expand)."""
import os
import struct
from pathlib import Path

from . import cue, discs, formats, mediainfo, playlists, tags, tools
from .track import Track

ERRORS = (tools.PlayerError, OSError, ValueError, KeyError, IndexError, AttributeError,
          struct.error)


def pending(path):
    path = str(path)
    return Track(path=path, kind="pending", title=os.path.basename(path))


def collect(path, errors, _seen=None):
    """Порциями (по папке) отдаёт строки, ещё не прочитанные."""
    root = os.path.abspath(path)
    if os.path.splitext(root)[1].lower() in formats.PLAYLIST_FILES and os.path.isfile(root):
        seen = _seen if _seen is not None else set()
        if root in seen:                     # список ссылается сам на себя
            return
        seen.add(root)
        try:
            entries = playlists.read(root, errors)
        except (tools.PlayerError, OSError) as e:
            errors.append(f"{os.path.basename(root)}: {e}")
            return
        for start in range(0, len(entries), 200):
            batch = []
            for entry in entries[start:start + 200]:
                if os.path.isdir(entry) or os.path.splitext(entry)[1].lower() in (
                        formats.PLAYLIST_FILES):
                    if batch:
                        yield batch
                        batch = []
                    yield from collect(entry, errors, seen)
                else:
                    batch.append(pending(entry))
            if batch:
                yield batch
        return
    if not os.path.isdir(root):
        yield [pending(root)]
        return
    stack = [root]
    while stack:
        folder = stack.pop()
        name = os.path.basename(folder).upper()
        if name == "BDMV":
            yield [pending(os.path.dirname(folder))]
            continue
        try:
            with os.scandir(folder) as scan_:
                entries = sorted(scan_, key=lambda e: e.name.lower())
        except OSError as e:
            errors.append(f"{folder}: {e}")
            continue
        folders = [e.path for e in entries if e.is_dir(follow_symlinks=False)]
        if any(os.path.basename(f).upper() == "BDMV" for f in folders):
            yield [pending(folder)]
            continue
        files = [e.path for e in entries if e.is_file()]
        rows, covered = [], set()
        # сначала CUE: описанные ими файлы второй раз не добавляются
        sheets = {os.path.splitext(f)[0].lower() for f in files if f.lower().endswith(".cue")}
        for f in files:
            stem, ext = os.path.splitext(f)
            ext = ext.lower()
            try:
                if ext == ".cue":
                    used = cue.referenced(f)
                    if not used <= covered:
                        rows.append(pending(f))
                        covered |= used
                elif ext == ".ccd" and stem.lower() not in sheets:
                    rows.append(pending(f))
                    covered |= {x for x in files
                                if os.path.splitext(x)[0].lower() == stem.lower()}
            except ERRORS as e:
                errors.append(f"{os.path.basename(f)}: {e}")
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if (ext in formats.ALL_KNOWN and ext not in (".cue", ".ccd")
                    and ext not in formats.PLAYLIST_FILES and f not in covered):
                rows.append(pending(f))
        if rows:
            yield rows
        stack.extend(reversed(folders))


def load_file(path):
    path = os.path.abspath(path)
    if os.path.isdir(path):
        return discs.load_bluray(path)
    ext = os.path.splitext(path)[1].lower()
    if ext in formats.PLAYLIST_FILES:        # обычно разворачивается ещё в collect
        result, errors = [], []
        for rows in collect(path, errors):
            for row in rows:
                result += load_file(row.path)
        if not result:
            raise tools.PlayerError(errors[0] if errors else "в списке нет записей")
        return result
    if ext == ".cue":
        return cue.load(path)
    if ext == ".ccd":
        return discs.load_ccd(path)
    if ext == ".nrg":
        return discs.load_nrg(path)
    if ext == ".iso":
        return discs.load_iso(path, scan)
    if ext in (".pcm", ".raw"):
        return discs.load_headerless(path)
    if ext not in formats.PLAYABLE:
        raise tools.PlayerError(f"расширение {ext or '(нет)'} не из списка известных")
    os.stat(path)
    info, duration, rate = tags.read(path)
    if info.get("cuesheet"):
        try:
            result = cue.load_embedded(path, info["cuesheet"])
            for t in result:
                t.apply({k: v for k, v in info.items() if k != "title"})
            return result
        except tools.PlayerError:
            pass  # испорченный встроенный CUE: играем файл целиком
    bitrate = str(info.get("_bitrate", ""))
    track = Track(path=path, length=duration, rate=rate, format=info.get("_format", ""),
                  channels=int(info.get("_channels", 0)),
                  bitrate=int(bitrate) if bitrate.isdigit() else 0)
    track.apply(info)
    track.title = track.title or Path(path).stem
    return [track]


def batchable(path):
    """Можно ли читать этот файл через MediaInfo вместе с другими."""
    ext = os.path.splitext(path)[1].lower()[1:]
    # в mka встроенный CUE виден только ffprobe
    return ext in formats.DIRECT and ext != "mka"


def load_batch(paths):
    """{путь: [дорожки]} для тех файлов, которые удалось прочитать одним запуском.
    Остальные нужно читать по одному через load_file."""
    wanted = []
    for path in paths:
        try:
            ext = os.path.splitext(path)[1].lower()
            if ext in (".flac", ".ape", ".wv", ".tta", ".tak") and tags.has_cuesheet(path):
                continue
            wanted.append(path)
        except OSError:
            pass
    result = {}
    if wanted:
        try:
            for path, sections in mediainfo.query(wanted).items():
                track = mediainfo.to_track(path, sections)
                if track:
                    result[path] = [track]
        except ERRORS:
            pass  # все файлы пачки прочитает ffprobe
    return result


def scan(path, errors=None):
    """Всё сразу (для образов ISO и тестов). Интерфейс использует Loader."""
    errors = [] if errors is None else errors
    result = []
    for rows in collect(path, errors):
        for row in rows:
            try:
                result += load_file(row.path)
            except ERRORS as e:
                errors.append(f"{os.path.basename(row.path)}: {e}")
    return result
