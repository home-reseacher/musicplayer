"""Самопроверка интерфейса:  allplayer --selftest [папка_для_отчёта]

Запускает настоящее окно на временных настройках (ваши не трогаются), на коротких
тестовых файлах прогоняет сценарий (загрузка, воспроизведение, фильтры, режим эксперта,
шесть языков, подсветка, размеры окна), проверяет раскладку и сохраняет скриншоты.
Результат - архив selftest.zip: отчёт report.txt и картинки. Пришлите его целиком.

Self-test:  allplayer --selftest [report_folder]
Runs the real window on temporary settings (yours are untouched), plays a scenario on
short generated files, checks the layout and saves screenshots. The result is selftest.zip
(report.txt and pictures): please send it as a whole."""
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

TOLERANCE = 1            # допуск геометрии, пиксели
GAP_TOLERANCE = 1        # допуск равенства зазоров, пиксели


# ---------------- чистая геометрия (проверяется тестами без Qt) ----------------
def inside(box, outer, tolerance=TOLERANCE):
    x, y, w, h = box
    ox, oy, ow, oh = outer
    return (x >= ox - tolerance and y >= oy - tolerance
            and x + w <= ox + ow + tolerance and y + h <= oy + oh + tolerance)


def overlap(a, b):
    """Размеры пересечения двух прямоугольников (x, y, w, h): (по ширине, по высоте)."""
    width = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    height = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0, width), max(0, height)


def equal(values, tolerance=GAP_TOLERANCE):
    return max(values) - min(values) <= tolerance


class Report:
    def __init__(self):
        self.lines, self.problems = [], 0

    def info(self, text):
        self.lines.append(text)

    def problem(self, text):
        self.problems += 1
        self.lines.append("ПРОБЛЕМА / PROBLEM: " + text)

    def check(self, ok, text):
        if not ok:
            self.problem(text)
        return ok


# ---------------- проверки окна ----------------
def box(widget, root):
    point = widget.mapTo(root, widget.rect().topLeft())
    return point.x(), point.y(), widget.width(), widget.height()


def check_layout(window, report, state):
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QWidget
    root = window.centralWidget()
    frame = (0, 0, root.width(), root.height())
    shown = [w for w in root.findChildren(QWidget)
             if w.isVisible() and w.width() > 0 and w.height() > 0 and w.objectName() not in ("shutter", "drum")]
    for widget in shown:
        name = f"{type(widget).__name__}({widget.objectName() or getattr(widget, 'text', lambda: '')()})"
        where = box(widget, root)
        report.check(inside(where, frame), f"[{state}] {name} выходит за окно: {where}, окно {frame[2:]}")
        if isinstance(widget, (QLabel, QComboBox, QAbstractButton)):
            hint = widget.minimumSizeHint()
            if hint.isValid() and (widget.width() + 1 < hint.width()
                                   or widget.height() + 1 < hint.height()):
                report.problem(f"[{state}] {name} сжат: {widget.width()}x{widget.height()}, "
                               f"нужно не меньше {hint.width()}x{hint.height()}")
        if isinstance(widget, QLabel) and widget.text() and not widget.wordWrap() \
                and "<" not in widget.text():
            width = widget.fontMetrics().horizontalAdvance(widget.text())
            if width > widget.width() + 1:
                report.problem(f"[{state}] текст обрезан в {name}: нужно {width}, есть {widget.width()}")
    for widget in shown:
        if isinstance(widget, QLabel) and widget.text() and "<" not in widget.text() \
                and widget.height() < widget.fontMetrics().height() - 1:
            report.problem(f"[{state}] подпись обрезана по высоте: {type(widget).__name__} "
                           f"{widget.height()} px при шрифте {widget.fontMetrics().height()} px")
    by_parent = {}
    for widget in shown:
        by_parent.setdefault(widget.parentWidget(), []).append(widget)
    for siblings in by_parent.values():
        for i, first in enumerate(siblings):
            for second in siblings[i + 1:]:
                across, down = overlap(box(first, root), box(second, root))
                if across > 3 and down > 3:
                    report.problem(f"[{state}] перекрываются {type(first).__name__} и "
                                   f"{type(second).__name__}: {across}x{down}")


def check_bottom_row(window, report, state):
    """Нижний ряд: средний ряд фильтров на уровне кнопок управления и кнопки эксперта,
    окно ручек по высоте как индикаторы, равные зазоры вокруг индикаторов."""
    root = window.centralWidget()
    b = {name: box(w, root) for name, w in (
        ("play", window.buttons["play"]), ("next", window.buttons["next"]), ("loud", window.loud_button),
        ("vcs", window.filters["VCS"]), ("cr", window.filters["CR"]),
        ("orc", window.filters["ORC"]), ("nrs", window.filters["NRS"]),
        ("mp3", window.filters["MP3AS"]), ("expert", window.expert_button),
        ("panel", window.panel), ("left", window.meters[0]), ("right", window.meters[1]),
        ("volume", window.volume), ("seek", window.seek))}

    def middle(item):
        return item[1] + item[3] / 2

    report.check(abs(middle(b["play"]) - middle(b["vcs"])) <= 1,
                 f"[{state}] кнопка Играть ({middle(b['play'])}) не на уровне среднего ряда фильтров ({middle(b['vcs'])})")
    report.check(abs(middle(b["expert"]) - middle(b["nrs"])) <= 1,
                 f"[{state}] кнопка эксперта ({middle(b['expert'])}) не на уровне нижнего ряда фильтров ({middle(b['nrs'])})")
    centre_x = lambda item: item[0] + item[2] / 2          # noqa: E731
    report.check(abs(centre_x(b["expert"]) - centre_x(b["next"])) <= 1,
                 f"[{state}] кнопка эксперта (центр {centre_x(b['expert'])}) не под кнопкой Вперёд "
                 f"(центр {centre_x(b['next'])})")
    label = box(window.expert_label, root)
    report.check(label[0] + label[2] <= b["expert"][0] and abs(middle(label) - middle(b["expert"])) <= 1,
                 f"[{state}] подпись эксперта {label} не стоит перед кнопкой {b['expert']} на её уровне")
    horizontal = b["orc"][0] - (b["loud"][0] + b["loud"][2])
    vertical = [b["vcs"][1] - (b["loud"][1] + b["loud"][3]), b["nrs"][1] - (b["vcs"][1] + b["vcs"][3])]
    report.check(equal([horizontal] + vertical), f"[{state}] зазоры между кнопками фильтров: "
                 f"по горизонтали {horizontal}, по вертикали {vertical}")
    block = (b["loud"][1], b["nrs"][1] + b["nrs"][3])
    report.check(abs(b["panel"][3] - (block[1] - block[0])) <= 1,
                 f"[{state}] окно ручек {b['panel'][3]} px, блок индикаторов/фильтров {block[1] - block[0]} px")
    left, right = b["left"], b["right"]
    meters_height = right[1] + right[3] - left[1]
    report.check(abs(meters_height - (block[1] - block[0])) <= 1,
                 f"[{state}] блок индикаторов {meters_height} px, блок фильтров {block[1] - block[0]} px")
    gaps = [left[0] - (b["panel"][0] + b["panel"][2]), right[1] - (left[1] + left[3])]
    report.check(equal(gaps), f"[{state}] зазоры вокруг индикаторов: слева {gaps[0]}, между ними {gaps[1]}")
    report.info(f"[{state}] зазоры: фильтры {horizontal}, вокруг индикаторов {gaps}")
    below = root.height() - (b["nrs"][1] + b["nrs"][3])
    groove_bottom = b["seek"][1] + b["seek"][3] // 2 - 2 + 7       # желобок: 14 px, центр на h/2-2
    above = b["loud"][1] - groove_bottom
    report.check(abs(above - below) <= 2,
                 f"[{state}] от желобка времени до ряда кнопок {above} px, от ряда до низа окна {below} px")


# ---------------- сценарий ----------------
def pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def make_media(folder, ffmpeg):
    os.makedirs(os.path.join(folder, "Album"), exist_ok=True)
    made = []
    for number, (frequency, title) in enumerate(((220, "Первая"), (330, "Second"), (440, "Tercera"),
                                                 (550, "Vierte")), 1):
        path = os.path.join(folder, "Album", f"{number:02d}.flac")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"sine=frequency={frequency}:duration=8:sample_rate=44100,volume=0.5",
                        "-metadata", f"title={title}", "-metadata", "artist=Self Test",
                        "-metadata", "album=Selftest Album", "-metadata", f"track={number}", path],
                       check=True)
        made.append(path)
    return made


def make_cover(folder):
    from PySide6.QtGui import QColor, QImage
    os.makedirs(os.path.join(folder, "Album", "ARTS"), exist_ok=True)   # регистр и имя Arts
    image = QImage(400, 400, QImage.Format.Format_RGB32)
    image.fill(QColor("#3a6ea5"))
    image.save(os.path.join(folder, "Album", "ARTS", "front.png"))


def run(out_parent=None):
    errors = []
    sys.excepthook = lambda kind, value, tb: errors.append("".join(traceback.format_exception(kind, value, tb)))
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv[:1])
    from . import scaling
    scaling.ensure(app)            # как при обычном запуске: на малом экране - с масштабом
    work = tempfile.mkdtemp(prefix="mplayer-selftest-")
    out = os.path.join(out_parent or os.getcwd(), "selftest")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)        # временные настройки
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      os.path.join(work, "settings"))
    from . import gui, i18n, theme, tools
    report = Report()
    report.info(f"Python {sys.version.split()[0]}, {platform.platform()}")
    try:
        import PySide6
        report.info(f"PySide6 {PySide6.__version__}")
    except Exception:                                    # noqa: BLE001
        pass
    app.setStyle("Fusion")
    app.setPalette(gui.dark_palette())
    app.setStyleSheet(theme.style())
    screen = app.primaryScreen()
    report.info(f"экран {screen.size().width()}x{screen.size().height()}, доступно "
                f"{screen.availableGeometry().width()}x{screen.availableGeometry().height()}, "
                f"масштаб {screen.devicePixelRatio()}, dpi {screen.logicalDotsPerInch():.0f}, "
                f"платформа {app.platformName()}")
    report.info(tools.report())
    steps = []

    def step(name, action):
        before = len(errors)
        try:
            action()
        except Exception:                                # noqa: BLE001
            errors.append(f"[{name}]\n" + traceback.format_exc())
        if len(errors) > before:
            report.problem(f"исключение на шаге «{name}» (подробности ниже)")
        steps.append(name)

    QSettings("mplayer", "mplayer").setValue("compact", "0")     # проверка начинается с полного вида
    window = gui.Window(None)
    window.show()
    pump(app, 0.5)
    shots = [0]

    def shot(name):
        shots[0] += 1
        window.grab().save(os.path.join(out, f"{shots[0]:02d}_{name}.png"))

    def look(name):
        pump(app, 0.6)               # шторка успевает открыться
        step("раскладка " + name, lambda: (check_layout(window, report, name),
                                           check_bottom_row(window, report, name)))
        shot(name)

    report.info(f"окно {window.width()}x{window.height()}, минимальная ширина {window.minimumWidth()}")
    report.check(window.minimumWidth() <= screen.availableGeometry().width(),
                 f"минимальная ширина окна {window.minimumWidth()} больше ширины экрана "
                 f"{screen.availableGeometry().width()}")
    look("старт")

    def compact_view():
        full = window.minimumWidth()
        window.toggle_compact()
        pump(app, 0.3)
        report.info(f"минимальная ширина окна: полный вид {full}, свёрнутый {window.minimumWidth()}")
        check_layout(window, report, "свёрнуто")
        shot("свёрнуто")
        window.toggle_compact()
        pump(app, 0.3)
    step("свёрнутый вид", compact_view)
    ffmpeg = tools.need("ffmpeg")
    media = []

    def load_music():
        media.extend(make_media(work, ffmpeg))
        make_cover(work)
        window.load([os.path.join(work, "Album")])
        end = time.monotonic() + 20
        while len(window.model.tracks) < 4 and time.monotonic() < end:
            pump(app, 0.1)
        pump(app, 1.0)

    step("загрузка папки", load_music)
    report.check(len(window.model.tracks) == 4, f"загружено строк {len(window.model.tracks)} вместо 4")
    look("после загрузки")

    def play():
        window.play(0)
        pump(app, 2.0)
    step("воспроизведение", play)
    top = max(m.fraction for m in window.meters)
    report.check(top > 0.01, f"стрелки/столбики индикаторов не двигаются при воспроизведении ({top})")
    report.info(f"уровень индикаторов при тоне: {[round(m.fraction, 2) for m in window.meters]}")
    if window.errors:
        report.info("журнал ошибок плеера: " + "; ".join(str(e) for e in window.errors[:5]))
    look("играет")
    step("промотка позиции", lambda: (window.seek_to(3.0), pump(app, 0.5)))
    step("пауза", lambda: (window.play_pause(), pump(app, 0.5)))
    step("продолжить", lambda: (window.play_pause(), pump(app, 0.5)))
    step("следующая строка", lambda: (window.play(1), pump(app, 1.0)))

    def filters():
        for code in ("ORC", "VCS", "CR"):
            window.filter_pressed(code)
            pump(app, 0.2)
    step("фильтры (обычный режим)", filters)
    look("фильтры включены")
    step("экспертный режим", lambda: (window.expert_button.set_on(True), window.expert_toggled(True)))
    for code in ("ORC", "MP3AS"):
        step(f"эксперт {code}", lambda code=code: (window.filter_pressed(code), pump(app, 0.3)))
        look(f"эксперт {code}")
    step("RG (эксперт)", lambda: (window.loud_pressed(), pump(app, 0.4)))
    look("эксперт RG")
    for mode in (1, 3, 4, 2):
        step(f"RG позиция {mode}", lambda mode=mode: (window.panel.switch.chosen.emit(mode), pump(app, 0.5)))
    shot("RG_позиция")
    switch = window.panel.switch
    names = [n for n in getattr(switch, "names", ())]
    report.info(f"RG: подписи положений {names}")
    step("выход из эксперта", lambda: (window.expert_button.set_on(False), window.expert_toggled(False)))
    look("эксперт выключен")
    for code, _ in i18n.LANGS:
        def language(code=code):
            window.languages.setCurrentIndex(window.languages.findData(code))
            pump(app, 0.4)
        step("язык " + code, language)
        look("язык_" + code)
    step("язык ru", lambda: window.languages.setCurrentIndex(window.languages.findData("ru")))
    for number in range(1, 4):
        step(f"подсветка {number}", window.next_light)
        look(f"подсветка_{number}")
    for name, width in (("минимум", window.minimumWidth()), ("шире", int(window.minimumWidth() * 1.3))):
        step("размер " + name, lambda width=width: (window.resize(width, window.height()), pump(app, 0.5)))
        look("размер_" + name)
    step("стоп", lambda: (window.stop(), pump(app, 0.5)))
    pump(app, 0.5)
    window.player.stop() if hasattr(window.player, "stop") else None

    report.info("")
    report.info(f"шагов выполнено: {len(steps)}, скриншотов: {shots[0]}")
    if errors:
        report.info("")
        report.info("ИСКЛЮЧЕНИЯ / EXCEPTIONS:")
        report.info("\n".join(errors))
    report.info("")
    report.info(f"Итого проблем: {report.problems}, исключений: {len(errors)}")
    with open(os.path.join(out, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(report.lines) + "\n")
    archive = shutil.make_archive(os.path.join(os.path.dirname(out), "selftest"), "zip", out)
    shutil.rmtree(work, ignore_errors=True)
    print(f"Проблем: {report.problems}, исключений: {len(errors)}")
    print(f"Отчёт: {archive}  (пришлите этот файл)")
    window.hide()
    os._exit(0 if not errors else 1)
