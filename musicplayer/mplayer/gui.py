"""Интерфейс на PySide6."""
import json
import math
import os
import queue
import sys
import threading
import time

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSettings, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog,
                               QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow,
                               QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollBar,
                               QSizePolicy,
                               QTableView, QTextBrowser, QToolTip, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import (audio, discs, effects, engine, formats, i18n, library, loader, manual,
               mediainfo, meter, pipe_output, preview, theme, tools, transport)
from . import settings as tuning
from . import scaling, watchdog
from .gallery import ArtPanel
from .i18n import tr
from .filterstate import FilterState
from .order import Order
from .widgets import (lcd_digit_width, ExpertButton, ExpertPanel, Fader, Lcd, LedMeter, NeedleMeter, SelectorBox, Switch,
                      TransportButton, add_glow, refresh_glow)

QComboBox = SelectorBox

RATE_VALUES = (0, 44100, 48000, 96000, 192000)
LOADS = ("quiet", "normal", "fast")           # подписи: load.<имя> (Мин. / Сред. / Станд.)
SAMPLES = (("s16le", "bit.16"), ("s32le", "bit.32"), ("f32le", "bit.float"))
SOURCES = (("ffd.auto", "auto"), ("ffd.tools", "tools"), ("ffd.path", "path"),
           ("ffd.folder", "folder"))
PART_KEYS = {label: key for key, label in preview.PARTS}


def fmt(seconds):
    seconds = int(seconds)
    return f"{seconds // 60}:{seconds % 60:02}"


def khz(rate):
    return f"{i18n.number(rate / 1000)} {tr('rate.unit')}"


def fragment_label(label):
    """Подпись отрывка ("Начало + Конец") на языке интерфейса."""
    return " + ".join(tr("part." + PART_KEYS[part]) if part in PART_KEYS else part
                      for part in label.split(" + "))


def language_width(box):
    """Окошко селектора вмещает любое двухбуквенное название (RU, ZH, DE широкие)."""
    widest = max(box.fontMetrics().horizontalAdvance(name) for _, name in i18n.LANGS)
    return widest + 62


class PathTable(QTableView):
    """Список: полный путь файла показывается подсказкой, только когда курсор
    неподвижно стоит на строке HOVER_SECONDS (settings.py)."""

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.hover_timer = QTimer(self, singleShot=True)
        self.hover_timer.timeout.connect(self.show_path)
        self.spot = None
        # Полоса прокрутки лежит поверх правого края списка, ниже заголовка столбцов:
        # ползунок ходит только по строкам, а выделенная строка доходит до самого края.
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.bar = QScrollBar(Qt.Orientation.Vertical, self)
        self.bar.setStyleSheet("QScrollBar:vertical { background: transparent; width: 16px; }")
        inner = self.verticalScrollBar()
        inner.rangeChanged.connect(self.sync_bar)
        inner.valueChanged.connect(self.bar.setValue)
        self.bar.valueChanged.connect(inner.setValue)
        self.bar.hide()

    def sync_bar(self, low=0, high=0):
        inner = self.verticalScrollBar()
        self.bar.setRange(inner.minimum(), inner.maximum())
        self.bar.setPageStep(inner.pageStep())
        self.bar.setSingleStep(inner.singleStep())
        self.bar.setValue(inner.value())
        self.bar.setVisible(inner.maximum() > inner.minimum())
        self.place_bar()

    def place_bar(self):
        top = self.horizontalHeader().height() + self.frameWidth()
        width = self.bar.sizeHint().width()
        height = self.viewport().height()
        self.bar.setGeometry(self.width() - width - self.frameWidth(), top, width, height)
        self.bar.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.sync_bar()

    def showEvent(self, event):
        super().showEvent(event)
        self.sync_bar()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        point = event.position().toPoint()
        if point != self.spot:
            QToolTip.hideText()
            self.spot = point
            self.hover_timer.start(int(tuning.HOVER_SECONDS * 1000))

    def leaveEvent(self, event):
        self.hover_timer.stop()
        self.spot = None
        QToolTip.hideText()
        super().leaveEvent(event)

    def show_path(self):
        if self.spot is None:
            return
        index = self.indexAt(self.spot)
        if index.isValid():
            track = self.model().tracks[index.row()]
            QToolTip.showText(self.viewport().mapToGlobal(self.spot), track.path, self.viewport())


class Playlist(QAbstractTableModel):
    """Модель списка: рисуются только видимые строки, поэтому длина не мешает."""
    COLUMNS = ("col.number", "col.title", "col.artist", "col.album", "col.time",
               "col.format", "col.bitrate")

    def __init__(self):
        super().__init__()
        self.tracks, self._rows = [], {}
        self.playing = None          # подсвеченная играющая строка

    def set_playing(self, track):
        if track is self.playing:
            return
        old, self.playing = self.playing, track
        for item in (old, track):
            row = -1 if item is None else self.row_of(item)
            if row >= 0:
                self.dataChanged.emit(self.index(row, 0),
                                      self.index(row, len(self.COLUMNS) - 1))

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.tracks)

    def columnCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(self.COLUMNS[section])
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        t = self.tracks[index.row()]
        if t is self.playing:
            if role == Qt.ItemDataRole.BackgroundRole:
                return QColor(theme.PLAYING)
            if role == Qt.ItemDataRole.ForegroundRole:
                return QColor(theme.PLAYING_TEXT)
            if role == Qt.ItemDataRole.FontRole:
                font = QFont()
                font.setBold(True)
                return font
        if role == Qt.ItemDataRole.DisplayRole:
            bitrate = f"{t.bitrate / 1000:.0f} {t.mode}".strip() if t.bitrate else ""
            return (t.number, t.title, t.artist, t.album,
                    fmt(t.length) if t.length else "", t.format, bitrate)[index.column()]
        return None

    def row_of(self, track):
        if self._rows is None:
            self._rows = {t: i for i, t in enumerate(self.tracks)}
        return self._rows.get(track, -1)

    def extend(self, new):
        if not new:
            return
        first = len(self.tracks)
        self.beginInsertRows(QModelIndex(), first, first + len(new) - 1)
        self.tracks += new
        if self._rows is not None:
            self._rows.update({t: first + i for i, t in enumerate(new)})
        self.endInsertRows()

    def replace(self, old, new):
        """Заменяет строку на прочитанные дорожки (0, 1 или много)."""
        row = self.row_of(old)
        if row < 0:
            return
        if len(new) == 1:
            self.tracks[row] = new[0]
            if self._rows is not None:
                del self._rows[old]
                self._rows[new[0]] = row
            self.dataChanged.emit(self.index(row, 0), self.index(row, len(self.COLUMNS) - 1))
            return
        self.beginRemoveRows(QModelIndex(), row, row)
        del self.tracks[row]
        self._rows = None
        self.endRemoveRows()
        if new:
            self.beginInsertRows(QModelIndex(), row, row + len(new) - 1)
            self.tracks[row:row] = new
            self.endInsertRows()

    def clear(self):
        self.beginResetModel()
        self.tracks, self._rows = [], {}
        self.endResetModel()


def set_buttons(box, **names):
    """Подписи кнопок QDialogButtonBox на языке интерфейса."""
    for role, key in names.items():
        button = box.button(getattr(QDialogButtonBox.StandardButton, role))
        if button:
            button.setText(tr(key))


class FFmpegDialog(QDialog):
    """Выбор, откуда брать ffmpeg и ffprobe. Принимается только рабочий вариант."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("ffd.title"))
        self.resize(560, 200)
        current = tools.configured()
        layout = QVBoxLayout(self)
        self.source = QComboBox()
        for key, value in SOURCES:
            self.source.addItem(tr(key), value)
        self.source.setCurrentIndex(max(0, self.source.findData(current["source"])))
        layout.addWidget(self.source)

        row = QHBoxLayout()
        self.folder = QLineEdit(current["folder"])
        self.folder.setPlaceholderText(tr("ffd.placeholder"))
        self.browse = QPushButton(tr("ffd.browse"))
        self.browse.clicked.connect(self.choose)
        row.addWidget(self.folder)
        row.addWidget(self.browse)
        layout.addLayout(row)

        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.result)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        set_buttons(buttons, Ok="btn.ok", Cancel="btn.cancel")
        check = buttons.addButton(tr("ffd.check"), QDialogButtonBox.ButtonRole.ActionRole)
        check.clicked.connect(self.check)
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.source.currentIndexChanged.connect(self.update_state)
        self.update_state()

    def update_state(self):
        own = self.source.currentData() == "folder"
        self.folder.setEnabled(own)
        self.browse.setEnabled(own)
        self.result.clear()

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, tr("ffd.dir"), self.folder.text())
        if path:
            self.folder.setText(path)
            self.check()

    def check(self):
        try:
            text = tools.check_ffmpeg(self.source.currentData(), self.folder.text().strip())
        except (tools.PlayerError, OSError) as e:
            self.result.setText(tr("ffd.bad", e=e))
            return False
        self.result.setText(text)
        return True

    def apply(self):
        if not self.check():
            return
        try:
            tools.configure(self.source.currentData(), self.folder.text().strip(), save=True)
        except tools.PlayerError as e:
            self.result.setText(str(e))
            return
        self.accept()


class InfoDialog(QDialog):
    """Все сведения MediaInfo о файле; значения можно выделить и скопировать."""

    def __init__(self, parent, path, sections):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(tr("info.title", name=os.path.basename(path)))
        self.resize(620, 560)
        layout = QVBoxLayout(self)
        tree = QTreeWidget()
        tree.setHeaderLabels((tr("info.param"), tr("info.value")))
        for name, rows in sections:
            group = QTreeWidgetItem(tree, [name])
            for label, value in rows:
                QTreeWidgetItem(group, [label, value]).setToolTip(1, value)
            group.setExpanded(True)
        tree.setColumnWidth(0, 230)
        layout.addWidget(tree)

        def copy():
            text = "\n".join([path] + [f"\n{name}\n" + "\n".join(
                f"{label}: {value}" for label, value in rows) for name, rows in sections])
            QApplication.clipboard().setText(text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        set_buttons(buttons, Close="btn.close")
        button = buttons.addButton(tr("info.copy"), QDialogButtonBox.ButtonRole.ActionRole)
        button.clicked.connect(copy)
        buttons.rejected.connect(self.close)
        layout.addWidget(buttons)


class ErrorLogDialog(QDialog):
    """Журнал ошибок: сохранить в файл или очистить (очищается только журнал)."""

    def __init__(self, parent, errors):
        super().__init__(parent)
        self.errors = errors             # тот же список, что у окна
        self.setWindowTitle(tr("log.title"))
        self.resize(720, 420)
        layout = QVBoxLayout(self)
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.view)
        row = QHBoxLayout()
        self.save_button = QPushButton(tr("log.save"))
        self.save_button.clicked.connect(self.save)
        self.clear_button = QPushButton(tr("log.clear"))
        self.clear_button.clicked.connect(self.clear)
        close = QPushButton(tr("btn.close"))
        close.clicked.connect(self.accept)
        for button in (self.save_button, self.clear_button):
            row.addWidget(button)
        row.addStretch()
        row.addWidget(close)
        layout.addLayout(row)
        self.refresh()

    def refresh(self):
        self.view.setPlainText("\n".join(self.errors) if self.errors else tr("log.empty"))
        self.save_button.setEnabled(bool(self.errors))
        self.clear_button.setEnabled(bool(self.errors))

    def clear(self):
        self.errors.clear()
        self.refresh()

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("log.save"), "mplayer_errors.log",
                                              "Log (*.log *.txt);;*")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(self.errors) + "\n")
        except OSError as e:
            QMessageBox.warning(self, tr("log.title"), tr("log.fail", e=e))


class HelpDialog(QDialog):
    """Руководство на выбранном языке (по умолчанию - на языке интерфейса)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("help.title"))
        self.resize(780, 660)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("help.lang")))
        self.languages = QComboBox()
        for code, name in i18n.LANGS:
            self.languages.addItem(name, code)
        self.languages.setCurrentIndex(self.languages.findData(i18n.language()))
        self.languages.setFixedWidth(language_width(self.languages))
        row.addWidget(self.languages)
        row.addStretch()
        layout.addLayout(row)
        self.view = QTextBrowser()
        layout.addWidget(self.view)
        self.languages.currentIndexChanged.connect(self.show_text)
        self.show_text()

    def show_text(self):
        self.view.setMarkdown(manual.text(self.languages.currentData()))
        self.view.moveCursor(self.view.textCursor().MoveOperation.Start)


class Window(QMainWindow):
    BOTTOM_SPACING = 4    # промежуток между элементами нижнего ряда (selftest: 16 px при отступе 12)
    GAP = 14      # одинаковый просвет между рядами значков, настроек и выборочного проигрывания

    def __init__(self, wind_speed=None):
        super().__init__()
        self.settings = QSettings("mplayer", "mplayer")
        i18n.set_language(str(self.settings.value("language", "ru")))
        self.resize(1000, 880)            # шире минимума не нужно: окно само встанет на минимум
        geometry = self.settings.value("geometry2")
        if geometry:
            self.restoreGeometry(geometry)
        self.setAcceptDrops(True)
        self.model = Playlist()
        self.sequence = preview.Sequence()
        self.order = Order()
        old = str(self.settings.value("order/mode", ""))        # прежняя версия
        self.order.set_modes(str(self.settings.value("order/repeat", "list" if old == "repeat" else ""))
                             or None,
                             str(self.settings.value("order/shuffle", "1" if old == "shuffle"
                                                     else "0")) == "1")
        self.loader = loader.Loader(mode=str(self.settings.value("load", "quiet")))
        self.player = engine.Engine(audio.QtOutput(), self.next_of)
        self.shown = None            # дорожка, показанная как играющая
        self.wanted = None           # строка, которую ждём, чтобы сыграть
        self.wanted_peek = False
        self.transport = transport.Transport(self)
        self.transport.speed = float(wind_speed or self.settings.value("wind", tuning.WIND_SPEED))
        self.errors, self.unread = [], 0     # журнал ошибок живёт, пока его не очистят
        self.sources = []            # что добавлено в список (для следующего запуска)
        self.last_dir = str(self.settings.value("lastdir", ""))
        self.fstate = FilterState()
        self.load_filter_state()
        self.resume_shown = False    # строка продолжения уже выделена после чтения списка
        self.point_time = 0.0
        self.load_resume()
        theme.set_light(int(self.settings.value("light", 0)))
        self.compact = False         # свёрнутый вид (см. init_compact)
        self.note = ""               # временное сообщение под числом строк
        self.now_message = ""        # сообщение вместо названия (ошибка, чтение)
        self.current = None          # дорожка или отрывок, показанные на экране
        self.summaries = {}          # путь -> сведения MediaInfo ({} - не получилось)
        self.cd_results = queue.Queue()
        self.info_results = queue.Queue()
        self.summary_results = queue.Queue()

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(0)             # промежутки между рядами задаются явно (GAP)

        # --- верхний ряд: значки ---
        top = QHBoxLayout()
        top.setSpacing(4)
        self.top_buttons = {}
        for name, icon, slot in (
                ("files", "files", self.add_files), ("folder", "folder", self.add_folder),
                ("playlist", "playlist", self.add_playlist),
                ("cd", "cd", self.add_cd), ("clear", "clear", self.clear),
                ("ffmpeg", "gear", self.choose_ffmpeg), ("check", "check", self.show_report),
                ("light", "light", self.next_light),
                ("errors", "warning", self.show_errors),
                ("compact", "fold", self.toggle_compact), ("help", "help", self.show_help)):
            button = TransportButton(icon, width=60, height=48)
            button.up.connect(lambda inside, slot=slot: inside and slot())
            self.top_buttons[name] = button
            top.addWidget(button)
        self.top_buttons["errors"].set_rim(theme.PLAY_RIM)
        self.top_buttons["light"].set_rim(theme.GLOW)
        top.addStretch()
        self.lbl_language = QLabel()
        top.addWidget(self.lbl_language)
        self.languages = QComboBox()
        for code, name in i18n.LANGS:
            self.languages.addItem(name, code)
        self.languages.setCurrentIndex(max(0, self.languages.findData(i18n.language())))
        self.languages.setFixedWidth(language_width(self.languages))
        top.addWidget(self.languages)
        layout.addLayout(top)
        layout.addSpacing(self.GAP - 1)

        # --- настройки ---
        self.settings_row = QWidget()
        top = QHBoxLayout(self.settings_row)
        top.setContentsMargins(0, 0, 0, 0)
        self.lbl_load = QLabel()
        top.addWidget(self.lbl_load)
        self.loads = QComboBox()
        for value in LOADS:
            self.loads.addItem("", value)
        self.loads.setCurrentIndex(max(0, self.loads.findData(self.loader.mode)))
        top.addWidget(self.loads)
        top.addStretch()
        self.lbl_rate = QLabel()
        top.addWidget(self.lbl_rate)
        self.rates = QComboBox()
        for value in RATE_VALUES:
            self.rates.addItem("", value)
        saved = int(self.settings.value("rate", 0))
        self.rates.setCurrentIndex(max(0, self.rates.findData(saved)))
        self.player.fixed_rate = self.rates.currentData()
        top.addWidget(self.rates)
        top.addSpacing(14)
        self.lbl_output = QLabel()
        top.addWidget(self.lbl_output)
        self.outputs = QComboBox()
        self.outputs.addItem("Qt", "qt")
        for name, label in pipe_output.available().items():
            self.outputs.addItem(label, name)
        self.outputs.setCurrentIndex(max(0, self.outputs.findData(
            str(self.settings.value("output", "qt")))))
        if self.outputs.currentData() != "qt":
            self.player.output = pipe_output.PipeOutput(self.outputs.currentData())
        top.addWidget(self.outputs)
        top.addSpacing(14)
        self.lbl_format = QLabel()
        top.addWidget(self.lbl_format)
        self.formats_box = QComboBox()
        for value, _ in SAMPLES:
            self.formats_box.addItem("", value)
        self.formats_box.setCurrentIndex(max(0, self.formats_box.findData(
            str(self.settings.value("sample", "s16le")))))
        self.player.output.preferred = self.formats_box.currentData()
        top.addWidget(self.formats_box)
        layout.addWidget(self.settings_row)
        self.settings_gap = self.GAP
        layout.addSpacing(self.GAP)
        for combo in (self.loads, self.rates, self.outputs, self.formats_box, self.languages):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)

        # --- выборочное проигрывание и вид списка ---
        top = QHBoxLayout()
        self.order_buttons = {}      # "Повтор" (зелёный - одна, жёлтый - список) и "Случайно" (зелёный)
        for mode in ("repeat", "shuffle"):
            button = TransportButton(mode, theme.PLAY_RIM, width=60, height=48)
            button.up.connect(lambda inside, mode=mode: inside and self.order_pressed(mode))
            self.order_buttons[mode] = button
            top.addWidget(button)
        top.addSpacing(10)
        self.preview_on = Switch()
        self.preview_on.setChecked(self.settings.value("preview/on", "0") == "1")
        top.addWidget(self.preview_on)
        saved_parts = str(self.settings.value("preview/parts", "begin,middle,end")).split(",")
        self.part_boxes = {}
        for key, _ in preview.PARTS:
            box = Switch()
            box.setChecked(key in saved_parts)
            self.part_boxes[key] = box
            top.addWidget(box)
        self.seconds = QComboBox()
        for value in preview.DURATIONS:
            self.seconds.addItem("", value)
        self.seconds.setCurrentIndex(max(0, self.seconds.findData(
            int(self.settings.value("preview/seconds", 30)))))
        self.seconds.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        top.addWidget(self.seconds)
        top.addStretch()
        layout.addLayout(top)
        layout.addSpacing(8)
        self.configure_preview()
        self.update_order_ui()
        for box in (self.preview_on, *self.part_boxes.values()):
            box.toggled.connect(self.change_preview)
        self.seconds.currentIndexChanged.connect(self.change_preview)

        # --- список и обложки ---
        self.table = PathTable()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        # ширина по содержимому не подбирается: на больших списках это очень медленно
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for column, width in ((0, 50), (2, 170), (3, 170), (4, 60), (5, 100), (6, 90)):
            self.table.setColumnWidth(column, width)
        self.table.doubleClicked.connect(lambda index: self.play(index.row()))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.art = ArtPanel()
        self.art.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.art.setFixedWidth(tuning.ART_WIDTH)      # ширина обложек не меняется
        middle = QHBoxLayout()
        middle.addWidget(self.table, 1)      # список занимает всё остальное
        middle.addWidget(self.art)
        layout.addLayout(middle, 1)
        layout.addSpacing(8)
        self.change_view()

        # --- экран: слева список и ход чтения, справа - что играет ---
        screen = QFrame()
        screen.setObjectName("display")
        screen.setMinimumHeight(100)
        inside = QHBoxLayout(screen)
        self.status = QLabel()
        self.status.setObjectName("status")
        self.status.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.status.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.status.setFixedWidth(tuning.STATUS_WIDTH)    # ширина окна строк не меняется
        inside.addWidget(self.status)
        divider = QFrame()
        divider.setFixedWidth(2)
        divider.setStyleSheet(f"background: {theme.GLOW_DIM}; border: none;")
        inside.addWidget(divider)
        right = QVBoxLayout()
        right.setSpacing(2)
        self.now = QLabel()
        self.now.setObjectName("now")
        self.now.setTextFormat(Qt.TextFormat.PlainText)
        self.info_tech = QLabel()
        self.info_tags = QLabel()
        for label in (self.now, self.info_tech, self.info_tags):
            # длинный текст не должен раздвигать окно
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            label.setTextFormat(Qt.TextFormat.PlainText)
        self.info_tech.setObjectName("info")
        self.info_tags.setObjectName("info")
        for label in (self.now, self.info_tech, self.info_tags):
            right.addWidget(label)
        right.addStretch()
        inside.addLayout(right, 1)           # сведения о фрагменте - остальная ширина
        for label in (self.now, self.info_tech, self.info_tags):
            label.setMinimumWidth(200)
        layout.addWidget(screen)
        layout.addSpacing(6)
        self.divider = divider
        self.glowing = [self.status, self.now, self.info_tech, self.info_tags]
        for label in self.glowing:
            add_glow(label, 0.55)

        # --- время и громкость: желобок времени слева, индикаторы столбиком справа ---
        seek_row = QHBoxLayout()
        self.seek = Fader(100, wheel=False)
        self.seek.released.connect(self.seek_to)
        digit = lcd_digit_width(18)
        # индикаторы одной ширины: самая длинная строка времени или громкости
        wide = max(13 * lcd_digit_width(20), 14 * digit) + 24
        self.clock = Lcd(20, width=wide, height=46)
        self.volume_text = Lcd(18, width=wide, height=46)
        for display in (self.clock, self.volume_text):
            add_glow(display.main, 0.6)
        seek_row.addSpacing(2 * digit)            # желобок короче на четыре знака
        seek_row.addWidget(self.seek, 1)          # индикатора громкости: по два с краёв
        seek_row.addSpacing(2 * digit)
        layout.addLayout(seek_row)
        layout.addSpacing(6)

        # --- кнопки управления, фильтры, режим эксперта, громкость ---
        bottom = QHBoxLayout()
        bottom.setSpacing(self.BOTTOM_SPACING)
        bottom.setSpacing(4)
        centre = Qt.AlignmentFlag.AlignVCenter
        # фильтры: два столбца по три кнопки (см. ниже); высота ряда - три кнопки и два промежутка
        gap = 6
        row_height = 3 * 56 + 2 * gap
        # левый блок: кнопки управления по центру ряда; под ними, левее кнопки "Вперёд" и на
        # уровне нижнего ряда фильтров, - кнопка режима эксперта, перед ней подпись
        left = QWidget()
        left.setFixedHeight(row_height)
        left_box = QVBoxLayout(left)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(0)
        transport_row = QHBoxLayout()
        transport_row.setSpacing(self.BOTTOM_SPACING)
        self.buttons = {}
        for name, rim in (("prev", theme.SKIP_RIM), ("rewind", theme.WIND_RIM),
                          ("play", theme.PLAY_RIM), ("stop", None),
                          ("forward", theme.WIND_RIM), ("next", theme.SKIP_RIM)):
            button = TransportButton(name, rim, 74 if name == "play" else 62, 56)
            self.buttons[name] = button
            transport_row.addWidget(button)
            if name in ("play", "stop"):
                action = self.play_pause if name == "play" else self.stop_pressed
                button.up.connect(lambda inside, action=action: inside and action())
            else:
                button.down.connect(lambda name=name: self.transport.press(name))
                button.up.connect(
                    lambda inside, name=name: self.transport.release(name, inside))
        self.expert_label = QLabel()
        self.expert_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        small = self.expert_label.font()
        small.setPixelSize(15)
        self.expert_label.setFont(small)
        self.expert_button = ExpertButton()
        self.expert_button.toggled.connect(self.expert_toggled)
        expert_row = QHBoxLayout()
        expert_row.setContentsMargins(0, 0, 0, 0)
        expert_row.setSpacing(0)
        expert_row.addStretch()
        expert_row.addWidget(self.expert_label, 0, Qt.AlignmentFlag.AlignVCenter)
        expert_row.addSpacing(8)
        expert_row.addWidget(self.expert_button)
        # центр кнопки - под центром кнопки "Вперёд" (она последняя, шириной 62)
        expert_row.addSpacing(31 - self.expert_button.width() // 2)
        below = row_height - 56 - (row_height - 56) // 2          # место под кнопками
        # центр кнопки эксперта - на уровне центра нижнего ряда фильтров (56 / 2 от низа)
        left_box.addSpacing((row_height - 56) // 2)
        left_box.addLayout(transport_row)
        left_box.addSpacing(below - 28 - self.expert_button.height() // 2)
        left_box.addLayout(expert_row)
        left_box.addStretch()
        bottom.addWidget(left, 0, centre)
        bottom.addSpacing(16)
        # фильтры: два столбца по три кнопки; средний ряд - на уровне кнопок управления;
        # промежутки между рядами равны промежутку между столбцами
        self.filters = {}             # ORC, VCS, CR, NRS, MP3AS: зелёный ободок
        self.loud_button = TransportButton("text:RG", theme.SKIP_RIM, 62, 56)
        self.loud_button.up.connect(lambda inside: inside and self.loud_pressed())
        grid = QGridLayout()
        grid.setSpacing(gap)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(self.loud_button, 0, 0)
        for number, code in enumerate(effects.ORDER):
            button = TransportButton("text:" + code, theme.PLAY_RIM, 62, 56)
            button.setToolTip(effects.EFFECTS[code].name)
            button.up.connect(lambda inside, code=code: inside and self.filter_pressed(code))
            self.filters[code] = button
            grid.addWidget(button, (number + 1) // 2, (number + 1) % 2)
        bottom.addLayout(grid)
        bottom.addSpacing(16)
        self.panel = ExpertPanel(effects.ORDER, self.table.fontMetrics().height(),
                                 self.table.fontMetrics().horizontalAdvance(" "), row_height)
        self.panel.changed.connect(self.filter_knob)
        self.panel.committed.connect(lambda: self.filter_timer.start(30))
        self.panel.switch.chosen.connect(self.loud_mode_chosen)
        self.panel.switch.released.connect(lambda: self.filter_timer.start(30))
        bottom.addWidget(self.panel, 0, centre)   # по высоте - как блок индикаторов
        # стрелочные индикаторы уровня: пробелы вокруг и между ними равны
        gap_meter = 12
        bottom.addSpacing(gap_meter - self.BOTTOM_SPACING)   # плюс промежуток между элементами ряда
        self.meters_box = QWidget()
        meters = QVBoxLayout(self.meters_box)
        meters.setSpacing(gap_meter)
        meters.setContentsMargins(0, 0, 0, 0)
        kind = LedMeter if tuning.METER_STYLE == "led" else NeedleMeter
        self.meters = [kind(ch, tuning.METER) for ch in ("L", "R")]
        self.meter_time = time.monotonic()
        self.meter_drawn = 0.0
        self.ballistics = [meter.Ballistics(tuning.METER) for _ in range(2)]
        for item in self.meters:
            item.setFixedHeight((row_height - gap_meter) // 2)
            meters.addWidget(item)
        bottom.addWidget(self.meters_box, 1)
        bottom.addStretch()          # когда индикаторы свёрнуты, правый столбец остаётся справа
        bottom.addSpacing(gap_meter - self.BOTTOM_SPACING)
        self.volume = Fader(100, big=True)
        # новый ключ: прежняя шкала ослабляла звук сильнее
        self.player.volume = int(self.settings.value("level", 100))
        self.volume.setValue(self.player.volume)
        self.volume.setFixedWidth(260)
        # правый столбец нижнего ряда: индикаторы (время над громкостью), под ними желобок
        # громкости, сдвинутый влево на два знака; ширину столбца задаёт желобок
        right = QVBoxLayout()
        right.setSpacing(0)
        for number, display in enumerate((self.clock, self.volume_text)):
            line = QHBoxLayout()
            line.addStretch()
            line.addWidget(display)
            line.addSpacing(2 * digit)        # правый край на одной линии с желобками
            right.addLayout(line)
            if number == 0:
                right.addSpacing(4)
        # пробел под индикаторами равен пробелу над ними (от желобка времени): желобок
        # лежит от нижнего края своего виджета на seek.h/2 - 5, от верхнего - на h/2 - 9
        above = self.seek.height() // 2 - 5 + 6          # 6 - промежуток между рядами
        margins = layout.contentsMargins()          # от кнопок до низа окна - как сверху
        layout.setContentsMargins(margins.left(), margins.top(), margins.right(), above)
        right.addSpacing(max(0, above - (self.volume.height() // 2 - 9)))
        slider = QHBoxLayout()
        slider.setContentsMargins(0, 0, 0, 0)
        slider.addWidget(self.volume)
        slider.addSpacing(2 * digit)
        right.addLayout(slider)
        right.addStretch()
        bottom.addLayout(right)
        self.volume.valueChanged.connect(self.change_volume)
        layout.addLayout(bottom)
        self.glowing += [self.clock.main, self.volume_text.main]
        self.filter_timer = QTimer(self, singleShot=True, interval=400)
        self.filter_timer.timeout.connect(self.apply_filters)
        self.apply_filters()
        self.update_filters_ui()

        # --- связи и язык ---
        self.loads.currentIndexChanged.connect(self.change_load)
        self.rates.currentIndexChanged.connect(self.change_rate)
        self.outputs.currentIndexChanged.connect(self.change_output)
        self.formats_box.currentIndexChanged.connect(self.change_format)
        self.languages.currentIndexChanged.connect(self.change_language)
        self.retranslate()

        QShortcut(QKeySequence(Qt.Key.Key_Space), self, self.play_pause)
        QShortcut(QKeySequence("["), self, lambda: self.change_wind_speed(-1))
        QShortcut(QKeySequence("]"), self, lambda: self.change_wind_speed(1))
        self.noparts_timer = QTimer(self, singleShot=True)
        self.noparts_timer.timeout.connect(self.switch_preview_off)
        self.audio_timer = QTimer(self, interval=20)
        self.audio_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.audio_timer.timeout.connect(self.tick)
        self.audio_timer.start()
        self.list_timer = QTimer(self, interval=100)
        self.list_timer.timeout.connect(self.receive)
        self.list_timer.start()
        QApplication.instance().setStyleSheet(theme.style())
        QApplication.instance().aboutToQuit.connect(self.save_state)
        self.init_compact()
        # окно не уже того, что требует раскладка: иначе правая часть уходит за край
        self.layout_fits()
        self.fit_to_screen()

    def layout_fits(self):
        self.setMinimumWidth(0)
        self.centralWidget().layout().activate()
        hint = self.centralWidget().minimumSizeHint().width()
        self.setMinimumWidth(hint)
        if self.width() < hint:
            self.resize(hint, self.height())

    def fit_to_screen(self):
        """Окно не создаётся больше доступной области экрана (сохранённый размер мог остаться
        от другого монитора)."""
        screen = self.screen()
        if screen:
            area = screen.availableGeometry()
            self.resize(min(self.width(), area.width()), min(self.height(), area.height()))

    # --- свёрнутый вид ---
    def init_compact(self):
        saved = self.settings.value("compact")
        if saved is None:          # самый первый запуск: смотрим на экран один раз
            screen = self.screen()
            area = screen.availableGeometry() if screen else None
            wide, high = tuning.FULL_SIZE
            self.compact = bool(area and (area.width() < wide or area.height() < high))
            self.settings.setValue("compact", "1" if self.compact else "0")
        else:
            self.compact = str(saved) == "1"
        self.apply_compact()

    def toggle_compact(self):
        self.compact = not self.compact
        self.settings.setValue("compact", "1" if self.compact else "0")
        self.apply_compact()
        self.layout_fits()

    def apply_compact(self):
        """Свёрнуто: строка настроек, выборочное проигрывание, обложки и индикаторы уровня
        скрыты. Язык остаётся в верхнем ряду, 'Повтор' и 'Случайно' - на виду."""
        shown = not self.compact
        self.settings_row.setVisible(shown)
        self.art.setVisible(shown)
        self.meters_box.setVisible(shown)
        for widget in (self.preview_on, *self.part_boxes.values(), self.seconds):
            widget.setVisible(shown)
        self.top_buttons["compact"].set_icon("unfold" if self.compact else "fold")
        self.update_compact_ui()

    def update_compact_ui(self):
        """Красный ободок кнопки и строка на экране: под свёрнутым включено выборочное
        проигрывание."""
        hidden_on = self.compact and self.preview_on.isChecked()
        self.top_buttons["compact"].set_look(theme.ERR_RIM, hidden_on)
        self.refresh_status()

    # --- сохранение настроек ---
    def load_filter_state(self):
        try:
            data = json.loads(str(self.settings.value("filters/state", "{}")))
        except ValueError:
            data = {}
        self.fstate.load(data)

    def save_state(self):
        """Всё, что нужно при следующем запуске. Вызывается при выходе."""
        s = self.settings
        s.setValue("level", self.player.volume)
        s.setValue("language", i18n.language())
        s.setValue("light", theme.light_index)
        s.setValue("wind", self.transport.speed)
        s.setValue("filters/state", json.dumps(self.fstate.dump()))
        s.setValue("preview/on", "1" if self.preview_on.isChecked() else "0")
        s.setValue("preview/parts", ",".join(sorted(
            k for k, box in self.part_boxes.items() if box.isChecked())))
        s.setValue("preview/seconds", self.seconds.currentData())
        s.setValue("load", self.loads.currentData())
        s.setValue("rate", self.rates.currentData())
        s.setValue("output", self.outputs.currentData())
        s.setValue("sample", self.formats_box.currentData())
        s.setValue("sources", json.dumps(self.sources))
        s.setValue("lastdir", self.last_dir)
        s.setValue("resume", json.dumps(self.resume_point()))
        s.setValue("geometry2", self.saveGeometry())
        s.sync()

    def resume_point(self):
        """Последнее, что играло: [путь, начало, номер, позиция в источнике] или None.
        Помнится и после "Стоп": берётся последнее значение, снятое во время игры.
        В выборочном проигрывании запоминается только композиция (позиция 0)."""
        if self.player.active:
            item = self.player.track
            source = self.sequence.source(item)
            position = 0.0 if self.sequence.enabled else round(
                item.clip + self.player.position(), 2)
            self.last_point = [source.path, source.start, source.number, position]
        return self.last_point

    def load_resume(self):
        try:
            data = json.loads(str(self.settings.value("resume", "null")))
        except ValueError:
            data = None
        ok = isinstance(data, list) and len(data) == 4 and isinstance(data[0], str)
        self.last_point = data if ok else None     # переживает "Стоп" и выход без игры
        self.resume = data if ok and tuning.RESUME else None

    def resume_row(self):
        """Строка списка, на которой остановились в прошлый раз, или None."""
        point = self.resume
        if not point:
            return None
        for row, track in enumerate(self.model.tracks):
            if (track.path, track.start, track.number) == (point[0], point[1], point[2]):
                return row
        return None

    def take_resume(self):
        """(строка, позиция), с которых продолжить, если такая дорожка есть в списке."""
        row = self.resume_row()
        point, self.resume = self.resume, None
        if row is None:
            return None
        if self.sequence.enabled:            # отрывки: играет композиция с начала
            return row, 0.0
        length = self.model.tracks[row].length
        position = float(point[3])
        if length and position >= length - 3:
            return None
        return row, max(0.0, position)

    def restore_sources(self):
        """Список прошлого запуска: те же файлы, папки и списки воспроизведения."""
        try:
            paths = json.loads(str(self.settings.value("sources", "[]")))
        except ValueError:
            return
        paths = [x for x in paths if isinstance(x, str) and os.path.exists(x)]
        if paths:
            self.load(paths)

    # --- подсветка экрана ---
    def update_light_tip(self):
        name = tr(f"light.{theme.light_index}")
        self.top_buttons["light"].setToolTip(tr("tip.light", name=name))

    def next_light(self):
        self.apply_light((theme.light_index + 1) % len(theme.LIGHTS))

    def apply_light(self, index):
        theme.set_light(index)
        self.settings.setValue("light", theme.light_index)
        QApplication.instance().setStyleSheet(theme.style())
        self.divider.setStyleSheet(f"background: {theme.GLOW_DIM}; border: none;")
        refresh_glow(self.glowing)
        self.top_buttons["light"].set_rim(theme.GLOW)
        self.update_light_tip()
        self.table.viewport().update()
        for widget in self.findChildren(QWidget):
            if isinstance(widget, QAbstractItemView):
                widget.viewport().update()          # у списков update() принимает индекс
            else:
                widget.update()

    # --- фильтры звука ---
    def filter_pressed(self, code):
        """Четыре вида кнопки: выключен, зелёный, жёлтый (изменённые параметры),
        красный (режим эксперта, окно ручек). Подробности - в filterstate.py."""
        self.fstate.press(code)
        self.filter_timer.start(30)
        self.update_filters_ui()

    def loud_pressed(self):
        """Выравнивание громкости: переключается в режиме эксперта; в обычном режиме
        действует то состояние, которое было записано последним."""
        if self.fstate.press_loud():
            self.filter_timer.start(30)
            self.update_filters_ui()

    def loud_mode_chosen(self, mode):
        self.fstate.set_loud_mode(mode)
        self.filter_timer.start(400)

    def expert_toggled(self, on):
        self.fstate.set_expert(on)
        self.filter_timer.start(30)
        self.update_filters_ui()

    def filter_knob(self, code, key, value):
        self.fstate.knob(code, key, value)
        self.filter_timer.start(400)         # пока крутят, ffmpeg не перезапускается
        self.update_filters_ui()

    def apply_filters(self):
        self.guard(self.player.set_filters, *self.fstate.applied())

    def update_filters_ui(self):
        rims = {"green": theme.PLAY_RIM, "yellow": theme.WIND_RIM, "red": theme.ERR_RIM}
        for code, button in self.filters.items():
            look = self.fstate.look(code)
            button.set_look(rims.get(look, theme.PLAY_RIM), look != "off")
        loud = self.fstate.look_loud()
        self.loud_button.set_look(theme.ERR_RIM if loud == "red" else theme.SKIP_RIM,
                                  loud != "off")
        self.expert_button.set_on(self.fstate.expert)
        self.panel.set_open(self.fstate.expert, animate=self.isVisible())
        code = self.fstate.selected if self.fstate.expert else None
        if code == "RG":
            self.panel.show_loud(self.fstate.loud_mode, [n for n, _ in effects.LOUD_MODES],
                                 [tr(f"tip.loud{i}") for i in range(1, 5)])
        elif code:
            self.panel.show_filter(code, effects.EFFECTS[code].params,
                                   self.fstate.params[code], lambda key: tr(key))
        else:
            self.panel.show_filter(None)

    # --- ширина подписей ---
    def variants(self, text):
        """Текст на всех языках интерфейса."""
        keep, found = i18n.language(), []
        for code in i18n.CODES:
            i18n.set_language(code)
            found.append(text())
        i18n.set_language(keep)
        return found

    def reserve_columns(self):
        """Шапка списка: каждый заголовок помещается целиком на любом из шести языков.
        "№" и "Время" - фиксированной ширины; у остальных столбцов ширина не меньше
        самого длинного заголовка, а наименьшая ширина списка это гарантирует."""
        header = self.table.horizontalHeader()
        face = QFont(header.font())
        face.setBold(True)
        metrics = QFontMetrics(face)
        need = [max(metrics.horizontalAdvance(text)
                    for text in self.variants(lambda c=column: tr(Playlist.COLUMNS[c]))) + 32
                for column in range(5)]
        first, last = max(need[0], 50), max(need[4], 64)
        self.table.setColumnWidth(0, first)
        self.table.setColumnWidth(4, last)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        header.setMinimumSectionSize(min(first, last))
        self.table.setMinimumWidth(first + last + 3 * max(need[1:4]) + 24)

    def reserve_widths(self):
        """Подписи занимают место самой длинной из шести версий: при смене языка
        интерфейс не дёргается."""
        self.reserve_columns()
        for label, key in ((self.lbl_language, "lbl.language"), (self.lbl_load, "lbl.load"),
                           (self.lbl_rate, "lbl.rate"), (self.lbl_output, "lbl.output"),
                           (self.lbl_format, "lbl.format"),
                           (self.expert_label, "expert.label")):
            label.setFixedWidth(max(label.fontMetrics().horizontalAdvance(t)
                                    for t in self.variants(lambda: tr(key))) + 6)
        combos = (
            (self.loads, lambda: [tr("load." + v) for v in LOADS]),
            (self.rates, lambda: [khz(v) if v else tr("rate.source") for v in RATE_VALUES[:]]),
            (self.formats_box, lambda: [tr(k) for _, k in SAMPLES]),
            (self.seconds, lambda: [tr("sec", n=v) for v in preview.DURATIONS]))
        for box, texts in combos:
            widest = max(box.fontMetrics().horizontalAdvance(t)
                         for names in self.variants(texts) for t in names)
            box.setFixedWidth(widest + 62)
        switches = [(self.preview_on, "pv.on")] + [
            (box, "part." + key) for key, box in self.part_boxes.items()]
        for switch, key in switches:
            switch.reserve(max(switch.fontMetrics().horizontalAdvance(t)
                               for t in self.variants(lambda: tr(key))))

    # --- язык ---
    def retranslate(self):
        self.setWindowTitle(tr("title"))
        for name, button in self.top_buttons.items():
            button.setToolTip(tr("tip." + name))
        self.loud_button.setToolTip(tr("tip.loud"))
        self.panel.set_notice(tr("expert.notice"))
        self.update_filters_ui()
        self.update_order_ui()
        for label, key in ((self.lbl_language, "lbl.language"), (self.lbl_load, "lbl.load"),
                           (self.lbl_rate, "lbl.rate"), (self.lbl_output, "lbl.output"),
                           (self.lbl_format, "lbl.format")):
            label.setText(tr(key))
        for i in range(self.loads.count()):
            self.loads.setItemText(i, tr("load." + self.loads.itemData(i)))
        for i in range(self.rates.count()):
            value = self.rates.itemData(i)
            self.rates.setItemText(i, khz(value) if value else tr("rate.source"))
        keys = dict(SAMPLES)
        for i in range(self.formats_box.count()):
            self.formats_box.setItemText(i, tr(keys[self.formats_box.itemData(i)]))
        for i in range(self.seconds.count()):
            self.seconds.setItemText(i, tr("sec", n=self.seconds.itemData(i)))
        self.preview_on.setText(tr("pv.on"))
        for key, box in self.part_boxes.items():
            box.setText(tr("part." + key))
        self.model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0,
                                          len(Playlist.COLUMNS) - 1)
        self.art.setToolTip(tr("art.tip"))
        self.art.update()
        for name in self.buttons:
            self.buttons[name].setToolTip(tr("tip." + name))
        self.expert_label.setText(tr("expert.label"))
        self.expert_button.setToolTip(tr("expert.tip"))
        self.update_light_tip()
        self.update_filters_ui()
        self.reserve_widths()
        self.change_volume(self.player.volume)
        self.refresh_status()
        self.render_now()

    def change_language(self):
        code = self.languages.currentData()
        self.settings.setValue("language", code)
        i18n.set_language(code)
        self.retranslate()

    # --- экран ---
    def refresh_status(self):
        text = tr("status.rows", n=len(self.model.tracks))
        if self.errors:
            text += "; " + tr("status.errors", n=len(self.errors))
        if self.unread:                    # подсчёт чтения тегов - на следующей строке
            text += "\n" + tr("status.unread", n=self.unread)
        if self.note:
            text += "\n" + self.note
        if self.compact and self.preview_on.isChecked():
            text += "\n" + tr("status.preview_hidden")
        self.status.setText(text)

    def say(self, note):
        self.note = note
        self.refresh_status()

    def render_now(self):
        """Название и сведения о том, что играет (или сообщение)."""
        item = self.current if self.player.active else None
        if self.now_message:
            self.now.setText(self.now_message)
            self.info_tech.clear()
            self.info_tags.clear()
        elif item is None:
            self.now.setText(tr("now.hint") if not self.model.tracks else "")
            self.info_tech.clear()
            self.info_tags.clear()
        else:
            title, tech, extra = self.describe(item)
            self.now.setText(title)
            self.info_tech.setText(tech)
            self.info_tags.setText(extra)

    def describe(self, item):
        """(название, строка о звуке, строка о записи) - всё значимое, что известно."""
        source = self.sequence.source(item)
        title = " — ".join(x for x in (source.artist, source.title) if x) or source.title
        if item.label:
            title += (f"   | {fragment_label(item.label)}: "
                      f"{fmt(item.clip)}–{fmt(item.clip + item.length)}")
        info = self.summaries.get(source.path) or {}
        tech = []
        name = info.get("format") or source.format
        if name:
            compression = {"Lossy": "info.lossy", "Lossless": "info.lossless"}.get(
                info.get("compression", ""))
            tech.append(f"{name} ({tr(compression)})" if compression else name)
        rate = info.get("rate") or source.rate
        if rate:
            tech.append(khz(rate))
        if info.get("depth"):
            tech.append(tr("bits", n=info["depth"]))
        channels = info.get("channels") or source.channels
        if channels:
            tech.append(tr("info.mono") if channels == 1 else tr("info.stereo")
                        if channels == 2 else tr("info.ch", n=channels))
        bitrate = info.get("bitrate") or source.bitrate
        if bitrate:
            mode = info.get("mode") or source.mode
            tech.append(f"{bitrate / 1000:.0f} {tr('unit.kbps')} {mode}".strip())
        if info.get("size"):
            tech.append(f"{i18n.number(info['size'] / 1048576, '.1f')} {tr('unit.mb')}")
        extra = []
        album = info.get("album") or source.album
        if album:
            extra.append(album)
        number = info.get("number") or source.number
        if number:
            extra.append(tr("info.track", n=number))
        year = info.get("year") or (source.date or "")[:4]
        if year:
            extra.append(year)
        genre = info.get("genre") or source.genre
        if genre:
            extra.append(genre)
        if info.get("library"):
            extra.append(f"{tr('info.encoder')}: {info['library']}")
        if self.player.rate:
            extra.append(f"{tr('info.out')}: {khz(self.player.rate)}, {self.player.sample}")
        return title, "  ·  ".join(tech), "  ·  ".join(extra)

    def request_summary(self, source):
        """Сведения MediaInfo берутся в фоне и один раз на файл."""
        if source.kind != "file" or source.path in self.summaries:
            return
        self.summaries[source.path] = {}     # пока пусто; повторно не запрашивается
        results = self.summary_results

        def work():
            try:
                results.put((source.path, mediainfo.summary(source.path)))
            except (tools.PlayerError, OSError, ValueError):
                results.put((source.path, {}))
        threading.Thread(target=work, daemon=True).start()

    # --- список ---
    def load(self, paths):
        self.say(tr("status.reading"))
        for path in paths:
            if os.path.abspath(path) not in self.sources:
                self.sources.append(os.path.abspath(path))
        self.loader.add(paths)

    def receive(self):
        """Забирает результаты фонового чтения порциями, не подвешивая окно."""
        rows = []
        changed = False
        for _ in range(300):
            try:
                event = self.loader.events.get_nowait()
            except queue.Empty:
                break
            changed = True
            if event[0] == "rows":
                rows += event[1]
                self.unread += len(event[1])
                continue
            self.model.extend(rows)
            rows = []
            if event[0] == "error":
                self.errors.append(event[1])
            else:
                self.finish_row(*event[1:])
        self.model.extend(rows)
        while not self.cd_results.empty():
            found, error = self.cd_results.get()
            self.model.extend(found)
            if error:
                self.errors.append(error)
            self.note = error or tr("status.disc_tracks", n=len(found))
            changed = True
        while not self.info_results.empty():
            path, sections, error = self.info_results.get()
            if error:
                self.errors.append(error)
                QMessageBox.warning(self, tr("ctx.info"), error)
            else:
                InfoDialog(self, path, sections).show()
        while not self.summary_results.empty():
            path, info = self.summary_results.get()
            self.summaries[path] = info
            if self.current and self.sequence.source(self.current).path == path:
                self.render_now()
        if changed:
            if not self.unread:
                self.loader.cache.save()
            if rows or self.model.tracks:
                self.note = self.note if self.note and self.note != tr("status.reading") else ""
            self.refresh_status()
        if (self.resume and not self.resume_shown and not self.player.active
                and self.table.currentIndex().row() < 0):
            row = self.resume_row()
            if row is not None:              # запомненная строка выделяется; "Играть" продолжит с неё
                self.resume_shown = True
                self.select(row)

    def finish_row(self, row, found, error):
        position = self.model.row_of(row)
        if position < 0:             # уже прочитана вне очереди
            return
        self.unread = max(0, self.unread - 1)
        if error:
            self.errors.append(error)
        self.model.replace(row, found)
        if row is self.wanted:
            self.wanted = None
            if found:
                self.play(position, self.wanted_peek)
            else:
                self.show_error(error)

    def context_menu(self, point):
        index = self.table.indexAt(point)
        if not index.isValid():
            return
        track = self.model.tracks[index.row()]
        menu = QMenu(self)
        menu.addAction(tr("ctx.play"), lambda: self.play(self.model.row_of(track)))
        action = menu.addAction(tr("ctx.info"), lambda: self.show_info(track.path))
        action.setEnabled(os.path.isfile(track.path))  # не для привода и папки Blu-ray
        menu.exec(self.table.viewport().mapToGlobal(point))

    def show_info(self, path):
        results = self.info_results

        def work():
            try:
                results.put((path, mediainfo.details(path), ""))
            except (tools.PlayerError, OSError, ValueError) as e:
                results.put((path, [], str(e)))
        threading.Thread(target=work, daemon=True).start()

    def next_of(self, item):
        if self.order.repeat == "one":             # та же строка: все её отрывки по кругу
            made = self.sequence.items(self.sequence.source(item))
            return made[(made.index(item) + 1) % len(made)] if item in made else item
        return self.sequence.following(item, self.next_row)

    def order_pressed(self, name):
        if name == "repeat":
            self.order.cycle_repeat()
            self.order.reset()
        else:
            self.order.toggle_shuffle()
        self.settings.setValue("order/repeat", self.order.repeat or "")
        self.settings.setValue("order/shuffle", "1" if self.order.shuffle else "0")
        self.update_order_ui()

    def update_order_ui(self):
        """Повтор: выключен / зелёный - одна композиция / жёлтый - список или диск."""
        repeat = self.order.repeat
        self.order_buttons["repeat"].set_look(
            theme.WIND_RIM if repeat == "list" else theme.PLAY_RIM, repeat is not None)
        self.order_buttons["repeat"].set_state(icon="repeat1" if repeat == "one" else "repeat")
        self.order_buttons["shuffle"].set_look(theme.PLAY_RIM, self.order.shuffle)
        for name, button in self.order_buttons.items():
            button.setToolTip(tr("tip." + name))

    def follow_row(self, row):
        """Строка, которую играть после row (для перехода, когда плавного не вышло)."""
        if self.order.repeat == "one":
            return row
        if self.order.active:
            following = self.next_row(self.model.tracks[row])
            return None if following is None else self.model.row_of(following)
        return row + 1

    def neighbor(self, current, direction):
        """Строка для кнопок "Вперёд"/"Назад" с учётом повтора списка и случайного порядка."""
        return self.order.step(self.model.tracks, current, direction, self.model.row_of)

    def next_row(self, track):
        row = self.model.row_of(track)
        if self.order.active and row >= 0:
            target = self.order.following(self.model.tracks, row, self.model.row_of)
            if target is None:
                return None
            following = self.model.tracks[target]
            if following.kind == "pending":
                self.loader.urgent(following)
                return None
            return following
        if row < 0 or row + 1 >= len(self.model.tracks):
            return None
        following = self.model.tracks[row + 1]
        if following.kind == "pending":
            self.loader.urgent(following)    # нужна заранее для перехода без разрыва
            return None
        return following

    def add_files(self):
        mask = " ".join("*" + e for e in sorted(formats.ALL_KNOWN))
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("dlg.files"), self.last_dir,
            f"{tr('dlg.mask')} ({mask});;{tr('dlg.all')} (*)")
        if paths:
            self.last_dir = os.path.dirname(paths[0])
            self.load(paths)

    def add_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("dlg.folder"), self.last_dir)
        if path:
            self.last_dir = path
            self.load([path])

    def add_playlist(self):
        mask = " ".join("*" + e for e in sorted(formats.PLAYLIST_FILES))
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("dlg.playlist"), self.last_dir,
            f"{tr('dlg.playlists')} ({mask});;{tr('dlg.all')} (*)")
        if paths:
            self.last_dir = os.path.dirname(paths[0])
            self.load(paths)

    def add_cd(self):
        default = "D:" if sys.platform == "win32" else "/dev/sr0"
        device, ok = QInputDialog.getText(self, tr("dlg.cd"), tr("dlg.drive"), text=default)
        if not (ok and device.strip()):
            return
        self.say(tr("status.disc_reading"))
        results = self.cd_results

        def work():
            try:
                results.put((discs.load_cd(device.strip()), ""))
            except (tools.PlayerError, OSError, ValueError) as e:
                results.put(([], str(e)))
        threading.Thread(target=work, daemon=True).start()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.load(paths)

    def clear(self):
        self.stop_pressed()
        self.model.set_playing(None)
        self.art.reset()
        self.loader.cancel()
        self.cd_results = queue.Queue()
        self.model.clear()
        self.order.reset()
        self.unread = 0
        self.sources = []
        self.last_point = self.resume = None
        self.current = None
        self.now_message = ""
        self.note = ""
        self.refresh_status()
        self.render_now()

    # --- управление ---
    def show_error(self, message):
        self.errors.append(message)
        self.now_message = tr("now.error", m=message)
        self.render_now()
        self.refresh_status()

    def guard(self, action, *args):
        try:
            action(*args)
        except (tools.PlayerError, OSError) as e:
            self.player.stop()
            self.show_error(str(e))

    def play(self, row, peek=False, position=0.0):
        """Играет строку; peek - только начало, середину и конец."""
        if not 0 <= row < len(self.model.tracks):
            return
        self.resume = None
        self.stop()
        self.sequence.end_peek()
        if not peek:
            self.check_preview_parts()
        self.shown = None
        self.now_message = ""
        track = self.model.tracks[row]
        self.select(row)
        if track.kind == "pending":
            self.wanted, self.wanted_peek = track, peek
            self.now_message = tr("now.reading")
            self.render_now()
            self.loader.urgent(track)
            return
        if peek:
            self.sequence.peek(track)
        self.guard(self.player.play, self.sequence.items(track)[0], position)

    # то, что нужно логике кнопок (transport.py)
    def count(self):
        return len(self.model.tracks)

    def current_row(self):
        if self.player.active:
            return self.model.row_of(self.sequence.source(self.player.track))
        return self.table.currentIndex().row()

    def select(self, row):
        self.table.selectRow(row)
        self.table.scrollTo(self.model.index(row, 0))

    def run(self, action, *args):
        self.guard(action, *args)

    def play_pause(self):
        if self.transport.wind:
            return
        if self.player.active:
            self.guard(self.player.toggle_pause)
        elif self.model.tracks:
            selected = self.table.currentIndex().row()
            found = self.take_resume()
            if found and selected in (-1, found[0]):     # другая строка - играет с начала
                self.play(found[0], position=found[1])
            else:
                self.play(max(selected, 0))

    def stop(self):
        self.wanted = None
        self.player.stop()

    def stop_pressed(self):
        self.transport.cancel()
        self.stop()
        self.sequence.end_peek()
        self.shown = None
        self.current = None
        self.render_now()

    def change_wind_speed(self, direction):
        speed = self.transport.change_speed(direction)
        self.say(tr("status.windspeed", v=f"{speed:g}"))

    def change_view(self):
        """Вид списка постоянный: номер, название, исполнитель, альбом, время и
        справа обложки. Формат и битрейт в списке не показываются."""
        header = self.table.horizontalHeader()
        for column in (5, 6):
            self.table.setColumnHidden(column, True)
        mode = QHeaderView.ResizeMode
        for column in (2, 3):
            header.setSectionResizeMode(column, mode.Stretch)
        header.setSectionResizeMode(4, mode.Fixed)
        self.art.setVisible(not self.compact)

    def change_volume(self, value):
        self.player.set_volume(value)
        self.volume.setValue(value)
        if not value:
            db = "-∞"
        else:
            db = i18n.number(20 * math.log10(engine.gain(value)), ".1f")
        # проценты и децибеллы одной величины, в ряд
        self.volume_text.setText(f"{value}%  {db} dB")

    def configure_preview(self):
        parts = [k for k, box in self.part_boxes.items() if box.isChecked()]
        self.sequence.configure(self.preview_on.isChecked(), self.seconds.currentData(), parts)

    def check_preview_parts(self):
        """Выборочное проигрывание включено, а ни одна часть не выбрана: дорожка играет в обычном
        порядке сразу, а переключатель выключается через NOPARTS_SECONDS."""
        if self.preview_on.isChecked() and not any(b.isChecked() for b in self.part_boxes.values()):
            self.sequence.configure(False, self.seconds.currentData(), [])
            self.noparts_timer.start(int(tuning.NOPARTS_SECONDS * 1000))
            self.say(tr("status.noparts"))

    def switch_preview_off(self):
        if self.preview_on.isChecked() and not any(b.isChecked() for b in self.part_boxes.values()):
            self.preview_on.blockSignals(True)
            self.preview_on.setChecked(False)
            self.preview_on.blockSignals(False)
            self.configure_preview()
            self.settings.setValue("preview/on", "0")
            self.update_compact_ui()

    def change_preview(self):
        self.noparts_timer.stop()
        QTimer.singleShot(0, self.update_compact_ui)
        playing = self.sequence.source(self.player.track) if self.player.active else None
        self.configure_preview()
        self.shown = None
        self.settings.setValue("preview/on", "1" if self.sequence.enabled else "0")
        self.settings.setValue("preview/parts", ",".join(sorted(self.sequence.parts)))
        self.settings.setValue("preview/seconds", self.sequence.seconds)
        if playing:                  # текущая композиция начинается в новом режиме
            self.play(self.model.row_of(playing))

    def change_output(self):
        name = self.outputs.currentData()
        self.settings.setValue("output", name)
        track = self.player.track if self.player.active else None
        position = self.player.position() if track else 0.0
        self.stop()
        self.player.output = (audio.QtOutput() if name == "qt"
                              else pipe_output.PipeOutput(name))
        self.player.output.preferred = self.formats_box.currentData()
        self.shown = None
        if track:                    # продолжаем с того же места
            self.guard(self.player.play, track, position)

    def change_format(self):
        value = self.formats_box.currentData()
        self.settings.setValue("sample", value)
        self.player.output.preferred = value
        if self.player.active:       # выход открывается заново с того же места
            self.shown = None
            self.guard(self.player.seek, self.player.position())

    def change_load(self):
        value = self.loads.currentData()
        self.settings.setValue("load", value)
        self.loader.set_mode(value)

    def choose_ffmpeg(self):
        if FFmpegDialog(self).exec() != QDialog.DialogCode.Accepted:
            return
        self.stop()
        self.shown = None
        # строки, которые прежний ffprobe не смог прочитать, читаются заново
        again = []
        for old in [t for t in self.model.tracks if t.kind == "file" and not t.rate]:
            row = library.pending(old.path)
            self.model.replace(old, [row])
            again.append(row)
        self.unread += len(again)
        self.loader.submit(again)
        self.say(tr("status.ffmpeg_saved"))

    def change_rate(self):
        value = self.rates.currentData()
        self.settings.setValue("rate", value)
        self.shown = None
        self.guard(self.player.set_rate, value)

    def seek_to(self, seconds):
        if not self.transport.wind:
            self.guard(self.player.seek, seconds)

    def update_meters(self, playing):
        """Столбики идут по звуку, который сейчас слышен; без звука возвращаются к нулю.
        Звук учитывается весь, а перерисовка - не чаще METER_FPS и только в видимом активном окне."""
        now = time.monotonic()
        idle = min(0.1, now - self.meter_time)
        self.meter_time = now
        blocks = self.player.take_levels() if playing else []
        positions = []
        for index, (needle, ballistic) in enumerate(zip(self.meters, self.ballistics)):
            position = None
            for seconds, levels in blocks:
                position = ballistic.step(levels[index], levels[2 + index], seconds)
            if position is None:
                position = needle.fraction if playing else ballistic.step(0.0, 0.0, idle)
            positions.append(position)
        if now - self.meter_drawn < 1.0 / max(1, tuning.METER_FPS):
            return
        if not (self.isVisible() and self.isActiveWindow()) or self.isMinimized():
            return
        self.meter_drawn = now
        for needle, position in zip(self.meters, positions):
            needle.set_fraction(position)

    def tick(self):
        watchdog.beat()
        self.transport.tick()
        now = time.monotonic()
        if now - self.point_time >= 1.0:     # место для следующего запуска, даже если закроют после "Стоп"
            self.point_time = now
            self.resume_point()
        last = self.player.track
        try:
            state = self.player.poll()
        except (tools.PlayerError, OSError) as e:
            self.player.stop()
            self.show_error(str(e))
            self.update_panel()
            return
        self.update_meters(state == "playing")
        if state == "finished" and last:
            row = self.model.row_of(self.sequence.source(last))
            if row >= 0:
                self.shown = last
                following = self.follow_row(row)
                if following is not None:
                    self.play(following)
        track = self.player.track
        if (track and self.sequence.peeked is not None
                and self.sequence.source(track) is not self.sequence.peeked):
            self.sequence.end_peek()          # показ трёх отрывков закончился
        wind = self.transport.wind
        if wind:
            self.show_wind(wind)
        else:
            if track and track is not self.shown:
                self.shown = track
                self.current = track
                self.now_message = ""
                row = self.model.row_of(self.sequence.source(track))
                self.order.visit(self.sequence.source(track))
                if row >= 0 and not self.transport.scrolling:
                    self.select(row)
                self.request_summary(self.sequence.source(track))
                self.render_now()
            if not track and self.current:    # игра закончилась сама
                self.current = None
                self.render_now()
            self.show_position(self.player.position(), track.length if track else 0)
        self.update_panel()

    def show_position(self, position, length):
        self.seek.setRange(0, int(length))
        if not self.seek.isSliderDown():
            self.seek.setValue(int(position))
        self.clock.setText(f"{fmt(position)} / {fmt(length)}")

    def show_wind(self, wind):
        arrow = "▶▶" if wind["direction"] > 0 else "◀◀"
        self.now.setText(f"{arrow} " + tr("wind.title", v=f"{self.transport.speed:g}",
                                         t=wind["track"].title))
        self.shown = None                     # после отпускания строка вернётся
        self.show_position(wind["position"], wind["track"].length)

    def update_panel(self):
        """Ободки кнопок, значок паузы, подсветка строки и обложки."""
        lights = self.transport.lights()
        for name, lit in lights.items():
            self.buttons[name].set_state(lit=lit)
        running = self.player.active and not self.player.paused
        self.buttons["play"].set_state(icon="pause" if running else "play")
        self.top_buttons["errors"].set_rim(theme.ERR_RIM if self.errors else theme.PLAY_RIM)
        track = (self.sequence.source(self.player.track)
                 if self.player.active else None)
        self.model.set_playing(track)
        if track is None:                     # ничего не играет: выбранная строка
            row = self.table.currentIndex().row()
            if 0 <= row < len(self.model.tracks):
                track = self.model.tracks[row]
        if self.transport.scrolling and self.transport.row >= 0:
            return                            # при ходе по списку обложки не мелькают
        if track is not None:
            self.art.show_for(track.path)

    def show_report(self):
        QMessageBox.information(self, tr("comp.title"), tools.report())

    def show_errors(self):
        ErrorLogDialog(self, self.errors).exec()
        self.refresh_status()
        self.update_panel()

    def show_help(self):
        HelpDialog(self).exec()

    def closeEvent(self, event):
        self.save_state()
        self.stop()
        self.loader.close()
        super().closeEvent(event)


def dark_palette():
    palette = QPalette()
    for name, color in theme.palette_colors().items():
        palette.setColor(getattr(QPalette.ColorRole, name), QColor(color))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText,
                 QPalette.ColorRole.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#7a7f87"))
    return palette


def main(paths, wind_speed=None):
    sys.setswitchinterval(tuning.SWITCH_INTERVAL)
    app = QApplication(sys.argv[:1])
    scaling.ensure(app)
    app.setStyle("Fusion")
    app.setPalette(dark_palette())
    app.setStyleSheet(theme.style())
    window = Window(wind_speed)
    window.show()
    if paths:
        window.load(paths)
    else:
        window.restore_sources()
    return app.exec()
