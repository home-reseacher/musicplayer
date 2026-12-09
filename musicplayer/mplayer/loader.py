"""Фоновая загрузка: имена файлов появляются сразу, теги читаются постепенно
и запоминаются, чтобы в следующий раз не запускать ffprobe."""
import json
import os
import queue
import threading
import time
from collections import deque
from dataclasses import asdict
from pathlib import Path

from . import library, mediainfo, tools
from .track import Track

VERSION = 3
# строки этих типов зависят от других файлов и не кешируются
NO_CACHE = {".cue", ".ccd", ".iso", ".nrg"}
# режим: (потоков, низкий приоритет, отдых как доля времени работы)
# файлов за один запуск MediaInfo
BATCH = {"quiet": 20, "normal": mediainfo.MAX_FILES, "fast": mediainfo.MAX_FILES}
MODES = {"quiet": (1, True, 1.0), "normal": (2, True, 0.0),
         "fast": (min(8, (os.cpu_count() or 2) * 2), False, 0.0)}


class Cache:
    def __init__(self, path=None):
        self.path = Path(path) if path else Path.home() / ".mplayer_cache.json"
        self.lock, self.changed = threading.Lock(), False
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.data = data["files"] if data["version"] == VERSION else {}
        except (OSError, ValueError, KeyError, TypeError):
            self.data = {}

    @staticmethod
    def stamp(path):
        s = os.stat(path)
        return [s.st_mtime_ns, s.st_size]

    def get(self, path):
        with self.lock:
            item = self.data.get(path)
        try:
            if item and item[0] == self.stamp(path):
                return [Track(**t) for t in item[1]]
        except (OSError, TypeError):
            pass
        return None

    def put(self, path, stamp, tracks):
        if os.path.splitext(path)[1].lower() in NO_CACHE or os.path.isdir(path):
            return
        if not all(t.rate for t in tracks):
            return  # ffprobe ничего не прочитал: в следующий раз пробуем снова
        with self.lock:
            self.data[path] = [stamp, [asdict(t) for t in tracks]]
            self.changed = True

    def save(self):
        with self.lock:
            if not self.changed:
                return
            temp = self.path.with_suffix(".tmp")
            try:
                temp.write_text(json.dumps({"version": VERSION, "files": self.data}),
                                encoding="utf-8")
                os.replace(temp, self.path)
                self.changed = False
            except OSError:
                pass  # без кеша всё работает, только медленнее


class Loader:
    """События складываются в self.events:
    ("rows", [строки]), ("done", строка, [дорожки], ошибка), ("error", текст)."""

    def __init__(self, cache=None, mode="quiet"):
        self.cache = cache or Cache()
        self.mode = mode if mode in MODES else "quiet"
        self.cond = threading.Condition()
        self._start()

    def _start(self):
        self.events = queue.Queue()
        self.cancelled = threading.Event()
        self.jobs, self.claimed, self.hurried = deque(), set(), set()
        self.threads = []

    def _spawn(self):
        """Вызывается под self.cond: создаёт недостающие рабочие потоки."""
        while len(self.threads) < MODES[self.mode][0]:
            thread = threading.Thread(
                target=self._worker, daemon=True, name=f"loader-{len(self.threads)}",
                args=(len(self.threads), self.jobs, self.events, self.cancelled,
                      self.claimed))
            self.threads.append(thread)
            thread.start()

    def set_mode(self, mode):
        with self.cond:
            self.mode = mode
            if self.threads:
                self._spawn()
            self.cond.notify_all()

    def submit(self, rows):
        with self.cond:
            self.claimed.difference_update(rows)
            self.hurried.difference_update(rows)
            self.jobs.extend(rows)
            self._spawn()
            self.cond.notify_all()

    def _worker(self, number, jobs, events, cancelled, claimed):
        while True:
            with self.cond:
                while not cancelled.is_set() and (
                        not jobs or number >= MODES[self.mode][0]):
                    self.cond.wait()
                if cancelled.is_set():
                    return
                row = jobs.popleft()
                if row in claimed:   # уже прочитана вне очереди
                    continue
                claimed.add(row)
                mode = self.mode
            _, low, rest = MODES[mode]
            tools.background.low = low
            started = time.monotonic()
            if library.batchable(row.path) and mediainfo.executable():
                batch = [row, *self._take(jobs, claimed, row, BATCH[mode])]
                self._expand_batch(batch, events, cancelled)
            else:
                self._expand(row, events, cancelled)
            if rest:                 # передышка, чтобы не занимать процессор и диск
                cancelled.wait((time.monotonic() - started) * rest)

    def _take(self, jobs, claimed, first, limit):
        """Следующие из очереди файлы, которые можно добавить в ту же пачку."""
        taken, length = [], len(first.path)
        with self.cond:
            while jobs and len(taken) + 1 < limit:
                row = jobs[0]
                if row not in claimed:
                    length += len(row.path) + 3
                    if length > mediainfo.MAX_COMMAND or not library.batchable(row.path):
                        break
                    claimed.add(row)
                    taken.append(row)
                jobs.popleft()
        return taken

    def _expand_batch(self, rows, events, cancelled):
        stamps, unread = {}, []
        for row in rows:
            try:
                if self.cache.get(row.path) is None:
                    stamps[row.path] = Cache.stamp(row.path)
            except OSError:
                pass
        found = {} if cancelled.is_set() else library.load_batch(list(stamps))
        for row in rows:
            tracks = found.get(row.path)
            if tracks is None:
                unread.append(row)
            elif not cancelled.is_set():
                self.cache.put(row.path, stamps[row.path], tracks)
                events.put(("done", row, tracks, ""))
        for row in unread:           # запасной путь: по одному через ffprobe
            self._expand(row, events, cancelled)

    def add(self, paths):
        threading.Thread(target=self._collect, daemon=True,
                         args=(list(paths), self.events, self.cancelled)).start()

    def _collect(self, paths, events, cancelled):
        for path in paths:
            errors = []
            for rows in library.collect(path, errors):
                if cancelled.is_set():
                    return
                ready = [(row, self.cache.get(row.path)) for row in rows]
                events.put(("rows", [row for row, _ in ready]))
                for row, cached in ready:
                    if cached is not None:
                        events.put(("done", row, cached, ""))
                with self.cond:
                    if cancelled.is_set():
                        return
                    self.jobs.extend(row for row, cached in ready if cached is None)
                    self._spawn()
                    self.cond.notify_all()
            for e in errors:
                events.put(("error", e))

    def _expand(self, row, events, cancelled):
        if cancelled.is_set():
            return
        try:
            tracks = self.cache.get(row.path)
            if tracks is None:
                stamp = Cache.stamp(row.path)
                tracks = library.load_file(row.path)
                self.cache.put(row.path, stamp, tracks)
            events.put(("done", row, tracks, ""))
        except Exception as e:  # ошибка одного файла не должна теряться
            events.put(("done", row, [], f"{os.path.basename(row.path)}: {e}"))

    def urgent(self, row):
        """Прочитать строку вне очереди и с обычным приоритетом (нужна для игры)."""
        with self.cond:
            if row in self.hurried:
                return
            self.hurried.add(row)
            self.claimed.add(row)    # из общей очереди её больше не берут
        threading.Thread(target=self._expand, daemon=True,
                         args=(row, self.events, self.cancelled)).start()

    def cancel(self):
        with self.cond:
            self.cancelled.set()
            self.cond.notify_all()
            self._start()

    def close(self):
        self.cancel()
        self.cache.save()
