"""Чтение тегов: ID3v1, ID3v2.2/2.3/2.4 своими силами, остальное через ffprobe.

Старые русские теги часто записаны в cp1251, хотя помечены как Latin-1 -
это распознаётся и исправляется."""
import json
import re
import struct
import zlib

from . import tools

FRAMES = {
    "TIT2": "title", "TT2": "title", "TPE1": "artist", "TP1": "artist",
    "TALB": "album", "TAL": "album", "TRCK": "track", "TRK": "track",
    "TDRC": "date", "TYER": "date", "TYE": "date", "TCON": "genre", "TCO": "genre",
    "TPE2": "albumartist", "TP2": "albumartist", "TPOS": "disc", "TPA": "disc",
    "TCOM": "composer", "TCM": "composer",
}
GENRES = ("Blues|Classic Rock|Country|Dance|Disco|Funk|Grunge|Hip-Hop|Jazz|Metal|New Age|"
          "Oldies|Other|Pop|R&B|Rap|Reggae|Rock|Techno|Industrial|Alternative|Ska|"
          "Death Metal|Pranks|Soundtrack|Euro-Techno|Ambient|Trip-Hop|Vocal|Jazz+Funk|"
          "Fusion|Trance|Classical|Instrumental|Acid|House|Game|Sound Clip|Gospel|Noise|"
          "AlternRock|Bass|Soul|Punk|Space|Meditative|Instrumental Pop|Instrumental Rock|"
          "Ethnic|Gothic|Darkwave|Techno-Industrial|Electronic|Pop-Folk|Eurodance|Dream|"
          "Southern Rock|Comedy|Cult|Gangsta|Top 40|Christian Rap|Pop/Funk|Jungle|"
          "Native American|Cabaret|New Wave|Psychadelic|Rave|Showtunes|Trailer|Lo-Fi|"
          "Tribal|Acid Punk|Acid Jazz|Polka|Retro|Musical|Rock & Roll|Hard Rock").split("|")


def legacy_text(raw):
    """Байты без достоверной кодировки: UTF-8, cp1251 или Latin-1."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    letters = sum(1 for b in raw if b >= 0xC0 or b in (0xA8, 0xB8))
    ascii_letters = sum(1 for b in raw if chr(b).isascii() and chr(b).isalpha())
    # в русском тексте почти все буквы из верхней половины таблицы
    if letters >= 2 and letters > ascii_letters:
        return raw.decode("cp1251", errors="replace")
    return raw.decode("latin-1")


def _text(data):
    if not data:
        return ""
    enc, body = data[0], data[1:]
    if enc == 1:
        value = body.decode("utf-16", errors="replace")
    elif enc == 2:
        value = body.decode("utf-16-be", errors="replace")
    elif enc == 3:
        value = body.decode("utf-8", errors="replace")
    else:
        value = legacy_text(body)
    parts = [p.lstrip("﻿").strip() for p in value.split("\0")]
    return "; ".join(p for p in parts if p)


def _syncsafe(b):
    return (b[0] & 127) << 21 | (b[1] & 127) << 14 | (b[2] & 127) << 7 | (b[3] & 127)


def _genre(value):
    m = re.fullmatch(r"\((\d+)\)(.*)|(\d+)", value)
    if not m:
        return value
    if m.group(2):
        return m.group(2)
    n = int(m.group(1) or m.group(3))
    return GENRES[n] if n < len(GENRES) else value


def read_id3v2(f):
    f.seek(0)
    head = f.read(10)
    if len(head) < 10 or head[:3] != b"ID3" or head[3] not in (2, 3, 4):
        return {}
    version, flags = head[3], head[5]
    data = f.read(min(_syncsafe(head[6:]), 32 * 1024 * 1024))
    if flags & 0x80 and version < 4:
        data = data.replace(b"\xff\x00", b"\xff")
    pos = 0
    if flags & 0x40 and version > 2 and len(data) >= 4:  # расширенный заголовок
        pos = _syncsafe(data) if version == 4 else struct.unpack(">I", data[:4])[0] + 4
    tags = {}
    id_len, head_len = (3, 6) if version == 2 else (4, 10)
    while pos + head_len <= len(data):
        name = data[pos:pos + id_len]
        if not re.fullmatch(rb"[A-Z0-9]+", name):
            break
        if version == 2:
            size = int.from_bytes(data[pos + 3:pos + 6], "big")
            fflags = 0
        else:
            raw = data[pos + 4:pos + 8]
            size = int.from_bytes(raw, "big")
            if version == 4 and all(b < 128 for b in raw):
                safe = _syncsafe(raw)
                # некоторые программы пишут в v2.4 обычные числа вместо syncsafe
                nxt = data[pos + 10 + safe:pos + 14 + safe]
                if safe == size or not nxt.strip(b"\0") or re.fullmatch(rb"[A-Z0-9]{4}", nxt):
                    size = safe
            fflags = data[pos + 9]
        body = data[pos + head_len:pos + head_len + size]
        pos += head_len + size
        key = FRAMES.get(name.decode())
        if not key:
            continue
        try:
            if version == 4:
                if fflags & 0x40:
                    body = body[1:]
                if fflags & 0x01:
                    body = body[4:]
                if fflags & 0x02 or flags & 0x80:
                    body = body.replace(b"\xff\x00", b"\xff")
                if fflags & 0x08:
                    body = zlib.decompress(body)
            elif version == 3:
                compressed = fflags & 0x80
                if compressed:
                    body = body[4:]
                if fflags & 0x20:
                    body = body[1:]
                if compressed:
                    body = zlib.decompress(body)
        except zlib.error:
            continue
        value = _text(body)
        if value:
            tags[key] = _genre(value) if key == "genre" else value
    return tags


def read_id3v1(f):
    f.seek(0, 2)
    if f.tell() < 128:
        return {}
    f.seek(-128, 2)
    block = f.read(128)
    if block[:3] != b"TAG":
        return {}
    field = lambda a, b: legacy_text(block[a:b].split(b"\0")[0].rstrip())
    tags = {"title": field(3, 33), "artist": field(33, 63),
            "album": field(63, 93), "date": field(93, 97)}
    if block[125] == 0 and block[126]:
        tags["track"] = str(block[126])
    if block[127] < len(GENRES):
        tags["genre"] = GENRES[block[127]]
    return {k: v for k, v in tags.items() if v}


def probe(path):
    """Данные ffprobe: format, chapters. Пустой словарь, если файл не распознан."""
    exe = tools.find("ffprobe")
    if not exe:
        return {}
    r = tools.run([exe, "-v", "error", "-of", "json", "-show_format", "-show_streams",
                   "-i", str(path)], check=False, timeout=30)
    try:
        return json.loads(r.stdout.decode("utf-8", errors="replace") or "{}")
    except json.JSONDecodeError:
        return {}


def merge_own(path, tags):
    """Дополняет теги своим разбором ID3: он правильно читает cp1251."""
    try:
        with open(path, "rb") as f:
            v1 = read_id3v1(f)
            v2 = read_id3v2(f)
    except OSError:
        v1, v2 = {}, {}
    if v1 and not v2 and str(path).lower().endswith(".mp3"):
        tags = {**tags, **v1}  # другие программы портят не-UTF-8 строки из ID3v1
    else:
        tags = {**v1, **tags}
    return {**tags, **v2}


def has_cuesheet(path):
    """Есть ли в файле тег CUESHEET (FLAC - в начале, APE/WavPack/TTA/TAK - в конце)."""
    with open(path, "rb") as f:
        head = f.read(10)
        if str(path).lower().endswith(".flac"):
            start = 0
            if head[:3] == b"ID3" and len(head) == 10:
                start = 10 + _syncsafe(head[6:])
            f.seek(start)
            if f.read(4) != b"fLaC":
                return True                 # непонятный файл: пусть проверит ffprobe
            while len(block := f.read(4)) == 4:
                kind, size = block[0] & 127, int.from_bytes(block[1:], "big")
                if kind == 4:
                    return b"cuesheet=" in f.read(size).lower()
                if block[0] & 128:
                    break
                f.seek(size, 1)
            return False
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 262144))
        return b"cuesheet\0" in f.read().lower()


def read(path):
    """(теги, длительность, частота). Приоритет: ID3v2, затем ffprobe, затем ID3v1."""
    info = probe(path)
    fmt = info.get("format", {})
    tags = {}
    for stream in info.get("streams", []):
        tags.update({k.lower(): v for k, v in stream.get("tags", {}).items()})
    tags.update({k.lower(): v for k, v in fmt.get("tags", {}).items()})
    if "album_artist" in tags:
        tags["albumartist"] = tags["album_artist"]
    tags = merge_own(path, tags)
    try:
        duration = float(fmt.get("duration", 0))
    except ValueError:
        duration = 0.0
    audio = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), {})
    rate = int(audio.get("sample_rate") or 0)
    if audio:
        tags["_format"] = audio.get("codec_name", "")
        tags["_channels"] = audio.get("channels") or 0
        tags["_bitrate"] = audio.get("bit_rate") or fmt.get("bit_rate") or 0
    return tags, duration, rate
