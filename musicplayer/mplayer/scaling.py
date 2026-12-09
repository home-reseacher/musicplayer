"""Масштаб интерфейса (UI_SCALE в settings.py), задаётся вручную.

Qt читает QT_SCALE_FACTOR только до создания приложения, поэтому при UI_SCALE не равном 1
программа один раз перезапускает сама себя с нужным масштабом (мгновенно, до появления окна).
Размеры в программе заданы в пикселях, так что уменьшается всё. Свой QT_SCALE_FACTOR в
окружении имеет приоритет.

Interface scale (UI_SCALE in settings.py), set manually. Qt reads QT_SCALE_FACTOR only before
the application is created, so when UI_SCALE is not 1 the program restarts itself once with the
right scale (instantly, before any window). Sizes in the program are in pixels, so everything
shrinks. Your own QT_SCALE_FACTOR in the environment takes priority."""
import os
import sys

from . import settings as tuning


def factor():
    """Заданный масштаб; нелепые значения заменяются на 1."""
    try:
        value = float(tuning.UI_SCALE)
    except (TypeError, ValueError):
        return 1.0
    return value if 0.3 <= value <= 3.0 else 1.0


def ensure(app=None):
    """При UI_SCALE не равном 1 перезапускает программу с QT_SCALE_FACTOR; иначе ничего."""
    if os.name != "posix" or os.environ.get("QT_SCALE_FACTOR") or os.environ.get("ALLPLAYER_SCALED"):
        return
    scale = factor()
    if abs(scale - 1.0) < 0.01:
        return
    os.environ["QT_SCALE_FACTOR"] = f"{scale:.3f}"
    os.environ["ALLPLAYER_SCALED"] = "1"
    try:
        os.execv(sys.executable, [sys.executable, *sys.orig_argv[1:]])
    except OSError:
        pass                      # не вышло - работаем без масштаба
