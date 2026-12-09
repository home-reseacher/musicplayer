"""Панель сканов и афиш текущего альбома: одна картинка или плавная смена."""
import os
import queue
import threading

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import artwork, settings, theme
from .i18n import tr

MAX_SIDE = 1600           # большие сканы уменьшаются уже при чтении
FADE_STEP = 0.08


def read_image(path):
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > MAX_SIDE:
        reader.setScaledSize(size.scaled(QSize(MAX_SIDE, MAX_SIDE),
                                         Qt.AspectRatioMode.KeepAspectRatio))
    return reader.read()


class ArtPanel(QWidget):
    """Поиск и чтение картинок идут в фоне; результаты забирает таймер окна."""

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.results = queue.Queue()
        self.fade_timer = QTimer(self, interval=40)
        self.fade_timer.timeout.connect(self.fade_step)
        self.poll_timer = QTimer(self, interval=100)
        self.poll_timer.timeout.connect(self.receive)
        self.poll_timer.start()
        self.slide_timer = QTimer(self, interval=settings.SLIDE_SECONDS * 1000)
        self.slide_timer.timeout.connect(self.advance)
        self.reset()

    def reset(self):
        self.path = self.folder = None
        self.images, self.index, self.token = [], 0, object()
        self.image, self.previous, self.alpha = QImage(), QImage(), 1.0
        self.name, self.busy = "", False
        self.slide_timer.stop()
        self.update()

    def show_for(self, path):
        """path - файл дорожки; тот же альбом не перезагружается."""
        if path == self.path:
            return
        self.path = path
        folder = artwork.folder_of(path) if path else ""
        if folder == self.folder:
            return
        self.folder = folder
        self.token = token = object()
        self.busy = True
        self.slide_timer.stop()
        results = self.results

        def work():
            found = artwork.find(folder)
            for index, name in enumerate(found):      # первая читаемая картинка
                image = read_image(name)
                if not image.isNull():
                    results.put((token, found, index, image))
                    return
            results.put((token, [], 0, QImage()))
        threading.Thread(target=work, daemon=True).start()

    def advance(self):
        if len(self.images) < 2 or self.busy or not self.isVisible():
            return
        self.busy = True
        images, start, token, results = self.images, self.index, self.token, self.results

        def work():
            for step in range(1, len(images)):
                index = (start + step) % len(images)
                image = read_image(images[index])
                if not image.isNull():
                    results.put((token, images, index, image))
                    return
            results.put((token, images, start, QImage()))
        threading.Thread(target=work, daemon=True).start()

    def receive(self):
        while not self.results.empty():
            token, images, index, image = self.results.get()
            if token is not self.token:       # пока читали, альбом сменился
                continue
            self.busy = False
            if image.isNull() and images:     # другие картинки не читаются
                continue
            same = images and images == self.images and index == self.index
            self.images, self.index = images, index
            if not same:
                self.previous, self.image, self.alpha = self.image, image, 0.0
                self.name = os.path.basename(images[index]) if images else ""
                self.fade_timer.start()
            if len(images) > 1:
                self.slide_timer.start()

    def fade_step(self):
        self.alpha = min(1.0, self.alpha + FADE_STEP)
        if self.alpha >= 1.0:
            self.previous = QImage()
            self.fade_timer.stop()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.advance()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing
                         | QPainter.RenderHint.SmoothPixmapTransform)
        frame = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        p.setPen(QPen(QColor("#565b63"), 4))
        p.setBrush(QColor(theme.SCREEN))
        p.drawRoundedRect(frame, 8, 8)
        text_height = p.fontMetrics().height()
        area = frame.adjusted(10, 10, -10, -(text_height + 12))
        for image, alpha in ((self.previous, 1.0 - self.alpha), (self.image, self.alpha)):
            if image.isNull() or area.width() <= 0 or area.height() <= 0:
                continue
            scale = min(area.width() / image.width(), area.height() / image.height())
            width, height = image.width() * scale, image.height() * scale
            p.setOpacity(alpha)
            p.drawImage(QRectF(area.center().x() - width / 2,
                               area.center().y() - height / 2, width, height), image)
        p.setOpacity(1.0)
        p.setPen(QColor(theme.GLOW_DIM))
        if not self.images:
            p.drawText(area, Qt.AlignmentFlag.AlignCenter,
                       tr("art.search") if self.busy else tr("art.none"))
        else:
            text = f"{self.index + 1} / {len(self.images)}   {self.name}"
            line = QRectF(frame.left() + 10, frame.bottom() - text_height - 6,
                          frame.width() - 20, text_height + 2)
            text = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle,
                                              int(line.width()))
            p.drawText(line, Qt.AlignmentFlag.AlignCenter, text)
        p.end()
