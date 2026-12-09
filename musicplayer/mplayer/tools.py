"""Поиск внешних программ и их запуск."""
import json
import os
import shutil
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# не показывать чёрные консольные окна в Windows
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


class PlayerError(RuntimeError):
    pass


CONFIG = Path.home() / ".mplayer_config.json"
FFMPEG_PROGRAMS = ("ffmpeg", "ffprobe")
# auto: папка tools, затем PATH; tools: только tools; path: только PATH; folder: своя
SOURCES = ("auto", "tools", "path", "folder")
_ffmpeg = {"source": "auto", "folder": ""}
background = threading.local()     # .low = True: запускать с низким приоритетом


def find_in(folder, name):
    """Программа строго в указанной папке или в её подпапке bin."""
    if sys.platform == "win32":
        name += ".exe"
    for base in (Path(folder), Path(folder) / "bin"):
        path = base / name
        if path.is_file() and os.access(path, os.X_OK):
            return os.path.abspath(path)
    return None


def locate(name, source, folder=""):
    if source == "folder":
        return find_in(folder, name) if folder else None
    if source == "tools":
        return find_in(ROOT / "tools", name)
    if source == "path":
        return shutil.which(name)
    return find_in(ROOT / "tools", name) or shutil.which(name)


def find(name):
    if name in FFMPEG_PROGRAMS:
        return locate(name, _ffmpeg["source"], _ffmpeg["folder"])
    return locate(name, "auto")


def configure(source, folder="", save=False):
    """Откуда брать ffmpeg и ffprobe. save - запомнить выбор."""
    _ffmpeg.update(source=source if source in SOURCES else "auto", folder=folder)
    ffmpeg_list.cache_clear()
    raw_channel_args.cache_clear()
    if save:
        try:
            CONFIG.write_text(json.dumps({"ffmpeg": _ffmpeg}), encoding="utf-8")
        except OSError as e:
            raise PlayerError(f"не удалось сохранить настройку: {e}") from e


def load_config():
    try:
        saved = json.loads(CONFIG.read_text(encoding="utf-8"))["ffmpeg"]
        configure(saved["source"], saved.get("folder", ""))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass


def configured():
    return dict(_ffmpeg)


def check_ffmpeg(source, folder=""):
    """Проверяет выбранный вариант, не меняя настройку. Возвращает описание."""
    lines = []
    for name in FFMPEG_PROGRAMS:
        path = locate(name, source, folder)
        if not path:
            raise PlayerError(f"не найдена программа {name}")
        out = run([path, "-version"], timeout=20).stdout.decode(errors="replace")
        if not out.startswith(f"{name} version"):
            raise PlayerError(f"{path} - это не {name}")
        lines.append(f"{path}\n    {out.split(' Copyright')[0]}")
    return "\n".join(lines)


def need(name):
    path = find(name)
    if not path:
        raise PlayerError(f"не найдена программа {name}: проверьте настройку FFmpeg, "
                          "папку tools или PATH")
    return path


def quiet(cmd):
    """(команда, параметры запуска) с учётом фонового режима этого потока."""
    options = dict(NO_WINDOW)
    if getattr(background, "low", False):
        if sys.platform == "win32":
            options["creationflags"] = (options.get("creationflags", 0)
                                        | subprocess.IDLE_PRIORITY_CLASS)
        elif shutil.which("nice"):
            cmd = [shutil.which("nice"), "-n", "19", *cmd]
    return cmd, options


def run(cmd, timeout=60, check=True):
    name = Path(cmd[0]).stem
    cmd, options = quiet(cmd)
    try:
        result = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                                timeout=timeout, check=False, **options)
    except subprocess.TimeoutExpired as e:
        raise PlayerError(f"{name}: превышено время ожидания") from e
    except OSError as e:
        raise PlayerError(str(e)) from e
    if check and result.returncode:
        lines = result.stderr.decode(errors="replace").strip().splitlines()
        raise PlayerError(f"{name}: {lines[-1] if lines else result.returncode}")
    return result


@lru_cache(maxsize=None)
def ffmpeg_list(option):
    exe = find("ffmpeg")
    if not exe:
        return ""
    return run([exe, "-hide_banner", option], check=False).stdout.decode(errors="replace")


@lru_cache(maxsize=None)
def raw_channel_args():
    """Новые версии ffmpeg принимают -ch_layout, старые только -ac."""
    out = run([need("ffmpeg"), "-hide_banner", "-h", "demuxer=s16le"],
              check=False).stdout.decode(errors="replace")
    return ("-ch_layout", "stereo") if "ch_layout" in out else ("-ac", "2")


def report():
    lines = [f"{n}: {find(n) or 'НЕ НАЙДЕН'}" for n in
             ("ffmpeg", "ffprobe", "mediainfo", "sidplayfp", "vgmstream-cli", "7z", "cdparanoia")]
    yes = lambda flag: "есть" if flag else "нет"
    lines.append(f"Аудио-CD (libcdio в ffmpeg): {yes('libcdio' in ffmpeg_list('-devices'))}")
    lines.append(f"Blu-ray (libbluray в ffmpeg): {yes('bluray' in ffmpeg_list('-protocols'))}")
    demuxers = ffmpeg_list("-demuxers")
    lines.append(f"Трекерные модули (libopenmpt): {yes('libopenmpt' in demuxers)}")
    lines.append(f"Чиптюны (libgme): {yes('libgme' in demuxers)}")
    return "\n".join(lines)
