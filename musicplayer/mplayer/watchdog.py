"""Поиск зависаний интерфейса:  allplayer --watchdog

Пока окно живёт, таймер плеера отмечается в beat(). Если отметки нет дольше LIMIT секунд,
сторожевая нить записывает в ~/allplayer-hang.log, что в этот момент выполняют ВСЕ потоки
(стеки вызовов): так видно, какой поток занимает процессор. Присылайте этот файл целиком.

Hang finder:  allplayer --watchdog
While the window is alive the player timer calls beat(). If there is no beat for LIMIT seconds,
a watcher thread writes the main thread's call stack to ~/allplayer-hang.log. Send that file."""
import os
import sys
import threading
import time
import traceback

LIMIT = 1.5          # секунд без отметки = зависание / seconds without a beat = a hang
REPEAT = 5.0         # как часто повторять запись, пока зависание длится / repeat interval
PATH = os.path.join(os.path.expanduser("~"), "allplayer-hang.log")

_last = time.monotonic()
_main = threading.main_thread().ident
_on = False


def beat():
    global _last
    _last = time.monotonic()


def start():
    global _on
    if _on:
        return
    _on = True
    threading.Thread(target=_watch, daemon=True, name="watchdog").start()


def _watch():
    reported = 0.0
    while True:
        time.sleep(0.5)
        now = time.monotonic()
        late = now - _last
        if late < LIMIT:
            reported = 0.0
            continue
        if now - reported < REPEAT:
            continue
        reported = now
        names = {t.ident: t.name for t in threading.enumerate()}
        stack = ""
        for ident, frame in sys._current_frames().items():
            if ident == threading.get_ident():
                continue                   # сам сторож не показываем / skip the watcher itself
            title = "ГЛАВНЫЙ ПОТОК / MAIN THREAD" if ident == _main else names.get(ident, "?")
            stack += "[{}]\n{}\n".format(title, "".join(traceback.format_stack(frame)))
        try:
            with open(PATH, "a", encoding="utf-8") as f:
                f.write("--- {}: интерфейс не отвечает {:.1f} с / UI not responding for {:.1f} s\n{}\n"
                        .format(time.strftime("%Y-%m-%d %H:%M:%S"), late, late, stack))
        except OSError:
            return
