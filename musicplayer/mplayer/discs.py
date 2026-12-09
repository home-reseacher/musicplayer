"""Аудио-CD, образы дисков (CCD, NRG, ISO) и Blu-ray. Защита не обходится."""
import json
import re
import struct
import tempfile
from pathlib import Path

from . import tools
from .track import Track

_extracted = []  # временные папки с распакованными ISO


def _raw(path, number, begin, end):
    return Track(path=str(path), kind="raw", number=str(number), rate=44100, channels=2,
                 title=f"Дорожка {number:02}", album=Path(path).stem,
                 length=(end - begin) / 176400,
                 options={"begin": begin, "end": end, "format": "s16le"})


def load_ccd(path):
    path = Path(path)
    image = next((p for p in path.parent.iterdir()
                  if p.stem.lower() == path.stem.lower() and p.suffix.lower() == ".img"), None)
    if not image:
        raise tools.PlayerError("CCD: рядом нет файла .img")
    entries, section = [], None
    for line in path.read_text(encoding="latin-1").splitlines():
        line = line.strip()
        if line.startswith("["):
            section = {} if line.lower().startswith("[entry") else None
            if section is not None:
                entries.append(section)
        elif "=" in line and section is not None:
            key, value = line.split("=", 1)
            section[key.strip().lower()] = int(value.strip(), 0)
    points = sorted((e for e in entries if 1 <= e.get("point", 0) <= 99),
                    key=lambda e: e["plba"])
    result = []
    for i, e in enumerate(points):
        if e.get("control", 0) & 4:
            continue
        end = points[i + 1]["plba"] * 2352 if i + 1 < len(points) else image.stat().st_size
        result.append(_raw(image, e["point"], e["plba"] * 2352, end))
    if not result:
        raise tools.PlayerError("CCD: нет аудиодорожек")
    return result


def load_nrg(path):
    size = Path(path).stat().st_size
    with open(path, "rb") as f:
        f.seek(max(0, size - 12))
        tail = f.read(12)
        if tail[:4] == b"NER5":
            offset = struct.unpack(">Q", tail[4:])[0]
        elif tail[4:8] == b"NERO":
            offset = struct.unpack(">I", tail[8:])[0]
        else:
            raise tools.PlayerError("NRG: неизвестный формат образа")
        result, number = [], 0
        f.seek(offset)
        while True:
            head = f.read(8)
            if len(head) < 8 or head[:4] == b"END!":
                break
            name, length = head[:4], struct.unpack(">I", head[4:])[0]
            data = f.read(min(length, 1 << 20))
            if name not in (b"DAOX", b"DAOI"):
                continue
            entry, fmt = (42, ">QQQ") if name == b"DAOX" else (30, ">III")
            for pos in range(22, len(data) - entry + 1, entry):
                number += 1
                sector = struct.unpack(">H", data[pos + 12:pos + 14])[0]
                mode = data[pos + 14]
                _, begin, end = struct.unpack(fmt, data[pos + 18:pos + entry])
                if mode == 7 and sector == 2352:
                    result.append(_raw(path, number, begin, end))
    if not result:
        raise tools.PlayerError("NRG: не найдены поддерживаемые аудиодорожки (режим DAO, 2352 байта)")
    return result


def _bluray_args(playlist=None):
    return [] if playlist is None else ["-playlist", str(playlist)]


def load_bluray(path):
    """path - папка с BDMV или образ ISO. Дорожки - главы плейлистов."""
    if "bluray" not in tools.ffmpeg_list("-protocols"):
        raise tools.PlayerError("этот ffmpeg собран без libbluray - нужна полная сборка")
    probe = tools.need("ffprobe")
    url = f"bluray:{path}"
    log = tools.run([probe, "-v", "info", "-i", url], check=False,
                    timeout=120).stderr.decode(errors="replace")
    playlists = [int(n) for n in re.findall(r"playlist (\d+)\.mpls", log)] or [None]
    result = []
    for playlist in playlists:
        r = tools.run([probe, "-v", "error", "-of", "json", "-show_format", "-show_chapters",
                       "-show_streams", *_bluray_args(playlist), "-i", url],
                      check=False, timeout=120)
        try:
            info = json.loads(r.stdout or b"{}")
        except ValueError:
            continue
        if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
            continue
        total = float(info.get("format", {}).get("duration", 0))
        rate = next((int(s.get("sample_rate", 0)) for s in info["streams"]
                     if s.get("codec_type") == "audio"), 0)
        channels = next((int(s.get("channels", 0)) for s in info["streams"]
                         if s.get("codec_type") == "audio"), 0)
        chapters = info.get("chapters") or [{"start_time": 0, "end_time": total}]
        for i, ch in enumerate(chapters, 1):
            start, end = float(ch["start_time"]), float(ch["end_time"])
            label = "" if playlist is None else f"{playlist:05}.mpls, "
            result.append(Track(path=url, kind="bluray", number=str(i),
                                title=f"{label}глава {i:02}", album=Path(path).stem,
                                start=start, length=max(0.0, end - start), rate=rate,
                                channels=channels,
                                bounded=i < len(chapters),
                                options={"playlist": playlist}))
    if not result:
        raise tools.PlayerError("Blu-ray не читается (диск защищён или повреждён)")
    return result


def load_iso(path, scan):
    """ISO бывает образом Blu-ray или диском с данными, на котором лежит музыка."""
    try:
        return load_bluray(path)
    except tools.PlayerError as bluray_error:
        seven = tools.find("7z")
        if not seven:
            raise tools.PlayerError(f"ISO: {bluray_error}. Для ISO с файлами нужен 7z")
        folder = tempfile.TemporaryDirectory(prefix="mplayer_iso_")
        _extracted.append(folder)
        tools.run([seven, "x", "-y", f"-o{folder.name}", str(Path(path).resolve())], timeout=900)
        result = scan(folder.name)
        if not result:
            raise tools.PlayerError("ISO: на образе нет известных аудиофайлов")
        return result


def load_headerless(path):
    size = Path(path).stat().st_size // 4 * 4
    if not size:
        raise tools.PlayerError("пустой файл")
    track = _raw(path, 1, 0, size)
    track.title, track.album, track.number = Path(path).stem, "", ""
    return [track]


def load_cd(device):
    """Физический аудио-CD. device: D: (Windows) или /dev/sr0 (Linux)."""
    if "libcdio" in tools.ffmpeg_list("-devices"):
        r = tools.run([tools.need("ffprobe"), "-v", "error", "-of", "json", "-show_chapters",
                       "-f", "libcdio", "-i", device], check=False, timeout=60)
        try:
            chapters = json.loads(r.stdout or b"{}").get("chapters", [])
        except ValueError:
            chapters = []
        if chapters:
            return [Track(path=device, kind="cdda", number=str(i), title=f"Дорожка {i:02}",
                          album="Audio CD", rate=44100, channels=2, start=float(c["start_time"]),
                          length=float(c["end_time"]) - float(c["start_time"]),
                          bounded=True)
                    for i, c in enumerate(chapters, 1)]
    paranoia = tools.find("cdparanoia")
    if paranoia:
        out = tools.run([paranoia, "-d", device, "-Q"], check=False)
        rows = re.findall(r"^\s*(\d+)\.\s+(\d+)\s", out.stderr.decode(errors="replace"), re.M)
        if rows:
            return [Track(path=device, kind="cdparanoia", number=n, title=f"Дорожка {int(n):02}",
                          album="Audio CD", rate=44100, channels=2, length=int(sectors) / 75) for n, sectors in rows]
    raise tools.PlayerError("не удалось прочитать CD: проверьте диск, имя привода и "
                            "поддержку libcdio в ffmpeg")
