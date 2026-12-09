"""Объёмные кнопки с подсветкой ободка, тумблеры, ползунки-фейдеры и экранные индикаторы.
Значки рисуются кодом и всегда цвета основной подсветки экрана (theme.GLOW)."""
import math
import time

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (QFontMetrics, QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF,
                           QRadialGradient)
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGraphicsDropShadowEffect,
                               QHBoxLayout, QLabel, QSizePolicy, QToolTip, QVBoxLayout, QWidget)

from . import meter, theme
from . import settings as tuning

# значки управления воспроизведением: многоугольники в квадрате 1x1
_LEFT = ((0.0, 0.5), (0.5, 0.1), (0.5, 0.9))
_RIGHT = ((1.0, 0.5), (0.5, 0.1), (0.5, 0.9))


def _shift(shape, dx):
    return tuple((x + dx, y) for x, y in shape)


def _box(x1, y1, x2, y2):
    return ((x1, y1), (x2, y1), (x2, y2), (x1, y2))


POLYS = {
    "prev": (_box(0.14, 0.12, 0.30, 0.88), _shift(_LEFT, 0.32)),
    "rewind": (_LEFT, _shift(_LEFT, 0.5)),
    "play": (((0.18, 0.06), (0.92, 0.5), (0.18, 0.94)),),
    "pause": (_box(0.18, 0.1, 0.40, 0.9), _box(0.60, 0.1, 0.82, 0.9)),
    "stop": (_box(0.16, 0.16, 0.84, 0.84),),
    "forward": (_shift(_RIGHT, -0.5), _RIGHT),
    "next": (_shift(_RIGHT, -0.32), _box(0.70, 0.12, 0.86, 0.88)),
}


def draw_icon(p, name, rect, color, halo=False):
    """Рисует значок name в квадрате по центру rect. "text:..." - надпись.
    halo - мягкий ореол вокруг штрихов (свечение экрана)."""
    if halo:
        glow = QColor(color)
        glow.setAlpha(45)
        p.save()
        draw_icon_once(p, name, rect.adjusted(-0.6, -0.6, 0.6, 0.6), glow, thick=True)
        p.restore()
    draw_icon_once(p, name, rect, color)


def draw_icon_once(p, name, rect, color, thick=False):
    if name.startswith("text:"):
        font = QFont(p.font())
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)
        p.setPen(color)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, name[5:])
        return
    s = min(rect.width(), rect.height())
    x0, y0 = rect.center().x() - s / 2, rect.center().y() - s / 2

    def pt(x, y):
        return QPointF(x0 + x * s, y0 + y * s)

    def line(*points):
        p.drawPolyline(QPolygonF([pt(*q) for q in points]))

    def closed(*points):
        p.drawPolygon(QPolygonF([pt(*q) for q in points]))

    def circle(x, y, r):
        p.drawEllipse(pt(x, y), r * s, r * s)

    if name in POLYS:
        p.setPen(QPen(color, s * 0.14) if thick else Qt.PenStyle.NoPen)
        p.setBrush(color)
        for shape in POLYS[name]:
            closed(*shape)
        return
    pen = QPen(color, s * (0.16 if thick else 0.085))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if name == "files":
        closed((0.22, 0.08), (0.60, 0.08), (0.80, 0.28), (0.80, 0.92), (0.22, 0.92))
        line((0.60, 0.08), (0.60, 0.28), (0.80, 0.28))
        line((0.51, 0.48), (0.51, 0.78))
        line((0.36, 0.63), (0.66, 0.63))
    elif name == "folder":
        closed((0.07, 0.22), (0.38, 0.22), (0.47, 0.34), (0.93, 0.34), (0.93, 0.82),
               (0.07, 0.82))
        line((0.07, 0.46), (0.93, 0.46))
    elif name == "cd":
        circle(0.5, 0.5, 0.43)
        circle(0.5, 0.5, 0.11)
        p.drawArc(QRectF(pt(0.2, 0.2), pt(0.8, 0.8)), 100 * 16, 60 * 16)
    elif name == "clear":
        line((0.18, 0.25), (0.82, 0.25))
        line((0.38, 0.25), (0.38, 0.12), (0.62, 0.12), (0.62, 0.25))
        line((0.26, 0.25), (0.32, 0.9), (0.68, 0.9), (0.74, 0.25))
        line((0.43, 0.40), (0.43, 0.76))
        line((0.57, 0.40), (0.57, 0.76))
    elif name == "gear":
        circle(0.5, 0.5, 0.26)
        circle(0.5, 0.5, 0.09)
        for k in range(8):
            a = k * math.pi / 4
            line((0.5 + 0.26 * math.cos(a), 0.5 + 0.26 * math.sin(a)),
                 (0.5 + 0.43 * math.cos(a), 0.5 + 0.43 * math.sin(a)))
    elif name == "check":
        closed((0.2, 0.16), (0.8, 0.16), (0.8, 0.92), (0.2, 0.92))
        line((0.38, 0.08), (0.62, 0.08), (0.62, 0.22), (0.38, 0.22), (0.38, 0.08))
        line((0.32, 0.56), (0.46, 0.70), (0.69, 0.42))
    elif name == "warning":
        closed((0.5, 0.08), (0.95, 0.88), (0.05, 0.88))
        line((0.5, 0.38), (0.5, 0.62))
        line((0.5, 0.75), (0.5, 0.76))
    elif name == "playlist":
        for y in (0.22, 0.48, 0.74):
            line((0.08, y), (0.62, y))
        p.setBrush(color)
        closed((0.72, 0.38), (0.94, 0.62), (0.72, 0.86))
        p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "repeat":
        line((0.16, 0.52), (0.16, 0.30), (0.74, 0.30))
        line((0.84, 0.48), (0.84, 0.70), (0.26, 0.70))
        p.setBrush(color)
        closed((0.72, 0.14), (0.72, 0.46), (0.94, 0.30))
        closed((0.28, 0.54), (0.28, 0.86), (0.06, 0.70))
        p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "repeat1":
        line((0.16, 0.52), (0.16, 0.30), (0.74, 0.30))
        line((0.84, 0.48), (0.84, 0.70), (0.26, 0.70))
        p.setBrush(color)
        closed((0.72, 0.14), (0.72, 0.46), (0.94, 0.30))
        closed((0.28, 0.54), (0.28, 0.86), (0.06, 0.70))
        p.setBrush(Qt.BrushStyle.NoBrush)
        font = QFont(p.font())
        font.setPixelSize(max(8, int(s * 0.36)))
        font.setBold(True)
        p.setFont(font)
        p.drawText(QRectF(x0, y0 + s * 0.30, s, s * 0.40), Qt.AlignmentFlag.AlignCenter, "1")
    elif name == "shuffle":
        line((0.08, 0.28), (0.34, 0.28), (0.62, 0.72), (0.76, 0.72))
        line((0.08, 0.72), (0.34, 0.72), (0.62, 0.28), (0.76, 0.28))
        p.setBrush(color)
        closed((0.74, 0.12), (0.74, 0.44), (0.96, 0.28))
        closed((0.74, 0.56), (0.74, 0.88), (0.96, 0.72))
        p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "light":
        circle(0.5, 0.5, 0.17)
        for k in range(8):
            a = k * math.pi / 4
            line((0.5 + 0.28 * math.cos(a), 0.5 + 0.28 * math.sin(a)),
                 (0.5 + 0.44 * math.cos(a), 0.5 + 0.44 * math.sin(a)))
    elif name in ("fold", "unfold"):
        # две шевронных стрелки: вверх - свернуть, вниз - развернуть
        up = name == "fold"
        for y in (0.30, 0.58):
            tip, wing = (y, y + 0.22) if up else (y + 0.22, y)
            line((0.18, wing), (0.5, tip), (0.82, wing))
    elif name == "help":
        circle(0.5, 0.5, 0.43)
        font = QFont(p.font())
        font.setPixelSize(max(8, int(s * 0.62)))
        font.setBold(True)
        p.setFont(font)
        p.drawText(QRectF(x0, y0, s, s), Qt.AlignmentFlag.AlignCenter, "?")


class TransportButton(QWidget):
    """Кнопка передней панели без подписи. down - нажали; up(True/False) - отпустили
    над кнопкой / в стороне. Ободок: set_rim(цвет) всегда горит, иначе - set_state(lit)."""
    down = Signal()
    up = Signal(bool)

    def __init__(self, icon, rim=None, width=78, height=56):
        super().__init__()
        self.icon = icon
        self.rim = QColor(rim) if rim else None
        self.lit = self.pressed = False
        self.setFixedSize(width, height)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_state(self, lit=None, icon=None):
        new = (self.lit if lit is None else lit, icon or self.icon)
        if new != (self.lit, self.icon):
            self.lit, self.icon = new
            self.update()

    def set_rim(self, color):
        """Ободок, который горит всегда (журнал ошибок)."""
        color = QColor(color)
        if not self.lit or color != self.rim:
            self.rim, self.lit = color, True
            self.update()

    def set_icon(self, icon):
        if icon != self.icon:
            self.icon = icon
            self.update()

    def set_look(self, color, lit):
        """Цвет ободка и горит ли он (фильтры: зелёный, у выбранного - красный)."""
        color = QColor(color)
        if color != self.rim or lit != self.lit:
            self.rim, self.lit = color, lit
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressed = True
            self.update()
            self.down.emit()

    mouseDoubleClickEvent = mousePressEvent    # частые нажатия не теряются

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.pressed:
            self.pressed = False
            self.update()
            self.up.emit(self.rect().contains(event.position().toPoint()))

    def event(self, event):
        # окно потеряло фокус с нажатой кнопкой: отпускания может не прийти
        if event.type() == QEvent.Type.WindowDeactivate and self.pressed:
            self.pressed = False
            self.update()
            self.up.emit(False)
        return super().event(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        radius = min(14.0, outer.height() / 3)
        if self.rim:
            if self.lit:                       # ореол вокруг ободка
                for width, alpha in ((8, 40), (5, 80)):
                    glow = QColor(self.rim)
                    glow.setAlpha(alpha)
                    p.setPen(QPen(glow, width))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(outer, radius, radius)
            p.setPen(QPen(QColor(self.rim) if self.lit else self.rim.darker(330), 3))
        else:
            p.setPen(QPen(QColor("#15171a"), 2))
        p.setBrush(QColor("#121316"))          # гнездо, в котором сидит кнопка
        p.drawRoundedRect(outer, radius, radius)

        travel = 3 if self.pressed else 0
        body = outer.adjusted(5, 4, -5, -8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#25282d"))          # боковая грань
        p.drawRoundedRect(body.translated(0, 4), 9, 9)
        body = body.translated(0, travel)
        face = QLinearGradient(body.topLeft(), body.bottomLeft())
        colors = ["#8b929d", "#565c66", "#383c43"]
        if self.pressed:
            colors = ["#34383e", "#474c54", "#5a606a"]
        elif self.underMouse():
            colors = ["#9ea5b0", "#646b76", "#41464e"]
        for position, color in zip((0.0, 0.45, 1.0), colors, strict=True):
            face.setColorAt(position, QColor(color))
        p.setBrush(QBrush(face))
        p.setPen(QPen(QColor("#1b1d20"), 1))
        p.drawRoundedRect(body, 9, 9)
        p.setBrush(Qt.BrushStyle.NoBrush)      # блик по верхней кромке
        p.setPen(QPen(QColor(255, 255, 255, 25 if self.pressed else 70), 1.2))
        p.drawRoundedRect(body.adjusted(1.5, 1.5, -1.5, -1.5), 8, 8)

        size = body.height() * 0.62
        if self.icon.startswith("text:"):
            area = body
        else:
            area = QRectF(body.center().x() - size / 2, body.center().y() - size / 2,
                          size, size)
        ink = QColor(theme.GLOW)
        draw_icon(p, self.icon, area.translated(0, 1.4), QColor(0, 0, 0, 160))
        draw_icon(p, self.icon, area, ink, halo=not self.icon.startswith("text:"))
        p.end()


class Switch(QCheckBox):
    """Объёмный тумблер: врезанная прорезь, хромированный рычажок с рёбрами и тенью.
    reserve(ширина) - место под самую длинную надпись на всех языках."""
    WIDTH, HEIGHT = 52, 24
    PAD = 16       # просвет после подписи, до соседнего переключателя

    def __init__(self, text=""):
        super().__init__(text)
        self.reserved = 0
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(self.HEIGHT + 2)

    def reserve(self, width):
        self.reserved = width
        self.updateGeometry()

    def sizeHint(self):
        text = max(self.fontMetrics().horizontalAdvance(self.text()), self.reserved)
        return QSize(self.WIDTH + 12 + text + self.PAD, self.HEIGHT + 2)

    minimumSizeHint = sizeHint

    def hitButton(self, point):
        return self.rect().contains(point)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        slot = QRectF(1, 1, self.WIDTH, self.HEIGHT)
        r = self.HEIGHT / 2
        p.setPen(QPen(QColor(150, 156, 166, 140), 1.4))         # нижняя кромка освещена
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(slot.translated(0, 1.2), r, r)
        inside = QLinearGradient(slot.topLeft(), slot.bottomLeft())
        inside.setColorAt(0, QColor("#020303"))
        inside.setColorAt(0.5, QColor("#0e5a50" if on else "#101215"))
        inside.setColorAt(1, QColor("#2fb5a0" if on else "#343941"))
        p.setBrush(QBrush(inside))
        p.setPen(QPen(QColor("#767c86" if self.hasFocus() else "#050607"), 1.5))
        p.drawRoundedRect(slot, r, r)
        shade = QLinearGradient(slot.topLeft(), slot.bottomLeft())      # тень от верхнего края
        shade.setColorAt(0, QColor(0, 0, 0, 170))
        shade.setColorAt(0.45, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(shade))
        p.drawRoundedRect(slot.adjusted(1, 1, -1, -1), r - 1, r - 1)
        radius = self.HEIGHT / 2 - 1.5
        x = slot.right() - radius - 2 if on else slot.left() + radius + 2
        center = QPointF(x, slot.center().y() - 0.5)
        p.setBrush(QColor(0, 0, 0, 130))                        # тень рычажка
        p.drawEllipse(center + QPointF(1.5, 3), radius, radius)
        knob = QRadialGradient(center - QPointF(radius * 0.35, radius * 0.5), radius * 1.9)
        for position, color in ((0.0, "#ffffff"), (0.35, "#c4c9d0"), (0.75, "#737a84"),
                                (1.0, "#3d4249")):
            knob.setColorAt(position, QColor(color))
        p.setBrush(QBrush(knob))
        p.setPen(QPen(QColor("#15171a"), 1))
        p.drawEllipse(center, radius, radius)
        p.setBrush(Qt.BrushStyle.NoBrush)                       # рифление и блик на рычажке
        p.setPen(QPen(QColor(0, 0, 0, 70), 1))
        p.drawEllipse(center, radius * 0.62, radius * 0.62)
        p.setPen(QPen(QColor(255, 255, 255, 110), 1.2))
        p.drawArc(QRectF(center.x() - radius * 0.8, center.y() - radius * 0.8,
                         radius * 1.6, radius * 1.6), 40 * 16, 100 * 16)
        p.setPen(QColor(theme.TEXT if self.isEnabled() else "#7a7f87"))
        p.drawText(QRectF(self.WIDTH + 10, 0, self.width() - self.WIDTH - 10, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.end()


class SelectorBox(QComboBox):
    """Селектор как у аппаратуры: рельефная рамка, врезанное окошко с текстом
    света экрана и рельефная кнопка со стрелками. Список - обычный."""

    def __init__(self):
        super().__init__()
        self._open = False

    def wheelEvent(self, event):
        event.ignore()                  # колёсиком значение не меняется

    def showPopup(self):
        self._open = True
        self.update()
        super().showPopup()

    def hidePopup(self):
        super().hidePopup()
        self._open = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(1, 1, -1, -2)
        frame = QLinearGradient(outer.topLeft(), outer.bottomLeft())
        for position, color in ((0, "#7c838d"), (0.5, "#4a4f57"), (1, "#2c3036")):
            frame.setColorAt(position, QColor(color))
        p.setPen(QPen(QColor("#121316"), 1.2))
        p.setBrush(QBrush(frame))
        p.drawRoundedRect(outer, 7, 7)
        button_w = 24.0
        window = outer.adjusted(4, 4, -button_w - 5, -4)       # врезанное окошко
        glass = QLinearGradient(window.topLeft(), window.bottomLeft())
        glass.setColorAt(0, QColor("#000000"))
        glass.setColorAt(1, QColor(theme.SCREEN))
        p.setPen(QPen(QColor("#050607"), 1))
        p.setBrush(QBrush(glass))
        p.drawRoundedRect(window, 4, 4)
        p.setPen(QPen(QColor(160, 166, 176, 120), 1))           # освещённая нижняя кромка
        p.drawLine(QPointF(window.left() + 4, window.bottom() + 0.8),
                   QPointF(window.right() - 4, window.bottom() + 0.8))
        p.setPen(QColor(theme.GLOW if self.isEnabled() else "#6a7077"))
        text = p.fontMetrics().elidedText(self.currentText(), Qt.TextElideMode.ElideRight,
                                          int(window.width()) - 10)
        p.drawText(window.adjusted(6, 0, -4, 0),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        key = QRectF(outer.right() - button_w - 2, outer.top() + 3, button_w, outer.height() - 6)
        if self._open:
            key = key.translated(0, 1)
        face = QLinearGradient(key.topLeft(), key.bottomLeft())
        colors = ("#2e3238", "#3c4148", "#4d535b") if self._open else (
            ("#aab0b9", "#6d747e", "#454a52") if self.underMouse() else
            ("#959ba5", "#5d646e", "#3a3f46"))
        for position, color in zip((0, 0.5, 1), colors, strict=True):
            face.setColorAt(position, QColor(color))
        p.setPen(QPen(QColor("#15171a"), 1))
        p.setBrush(QBrush(face))
        p.drawRoundedRect(key, 4, 4)
        p.setPen(QPen(QColor(255, 255, 255, 80), 1))
        p.drawLine(QPointF(key.left() + 4, key.top() + 1.5), QPointF(key.right() - 4, key.top() + 1.5))
        cx, cy = key.center().x(), key.center().y()
        p.setPen(Qt.PenStyle.NoPen)
        for dy, up in ((-4.5, True), (4.5, False)):             # стрелки вверх и вниз
            points = ([QPointF(cx - 4, cy + dy + 1.6), QPointF(cx + 4, cy + dy + 1.6),
                       QPointF(cx, cy + dy - 2.4)] if up else
                      [QPointF(cx - 4, cy + dy - 1.6), QPointF(cx + 4, cy + dy - 1.6),
                       QPointF(cx, cy + dy + 2.4)])
            p.setBrush(QColor(0, 0, 0, 140))
            p.drawPolygon(QPolygonF([q + QPointF(0, 1) for q in points]))
            p.setBrush(QColor(theme.GLOW))
            p.drawPolygon(QPolygonF(points))
        p.end()


def add_glow(widget, strength=0.8):
    """Свечение вокруг текста метки (подсветка экрана)."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setOffset(0, 0)
    effect.setBlurRadius(10)
    effect.setColor(_glow_color(strength))
    widget.setGraphicsEffect(effect)


def _glow_color(strength=0.8):
    color = QColor(theme.GLOW)
    color.setAlpha(int(255 * strength))
    return color


def refresh_glow(widgets):
    for widget in widgets:
        effect = widget.graphicsEffect()
        if effect is not None:
            effect.setColor(_glow_color())


class Fader(QWidget):
    """Ползунок как у микшерного пульта: врезанный жёлоб с рисками и хромированный
    движок. Без подсветки. valueChanged - при движении, released - когда отпустили."""
    valueChanged = Signal(int)
    released = Signal(int)

    def __init__(self, maximum=100, big=False, wheel=True):
        super().__init__()
        self.wheel = wheel                  # крутится ли колёсиком
        self.low, self.high, self.val = 0, maximum, 0
        self.cap = QSize(26, 36) if big else QSize(20, 34)
        self.down, self.grab = False, 0.0
        self.setFixedHeight(self.cap.height() + (18 if big else 22))
        self.setMinimumWidth(140)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    # интерфейс, привычный по QSlider
    def setRange(self, low, high):
        self.low, self.high = low, max(low, high)
        self.val = max(self.low, min(self.high, self.val))
        self.update()

    def setValue(self, value):
        value = max(self.low, min(self.high, int(value)))
        if value != self.val:
            self.val = value
            self.update()

    def value(self):
        return self.val

    def isSliderDown(self):
        return self.down

    # геометрия
    def _edge(self):
        return self.cap.width() / 2 + 4

    def _x_of(self, value):
        span = self.high - self.low
        a = self._edge()
        return a + ((value - self.low) / span if span else 0.0) * (self.width() - 2 * a)

    def _value_at(self, x):
        a = self._edge()
        width = self.width() - 2 * a
        fraction = (x - a) / width if width > 0 else 0.0
        return round(self.low + max(0.0, min(1.0, fraction)) * (self.high - self.low))

    def _cap_rect(self):
        return QRectF(self._x_of(self.val) - self.cap.width() / 2,
                      (self.height() - self.cap.height()) / 2 - 2,
                      self.cap.width(), self.cap.height())

    # мышь
    def _move_to(self, value):
        if value != self.val:
            self.val = value
            self.update()
            self.valueChanged.emit(value)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        x, rect = event.position().x(), self._cap_rect()
        self.grab = x - rect.center().x() if rect.contains(event.position()) else 0.0
        self.down = True
        self._move_to(self._value_at(x - self.grab))
        self.update()

    def mouseMoveEvent(self, event):
        if self.down:
            self._move_to(self._value_at(event.position().x() - self.grab))

    def mouseReleaseEvent(self, event):
        if self.down and event.button() == Qt.MouseButton.LeftButton:
            self.down = False
            self.update()
            self.released.emit(self.val)

    def wheelEvent(self, event):
        if not self.wheel:
            event.ignore()
            return
        step = max(1, (self.high - self.low) // 50)
        self._move_to(max(self.low, min(self.high, self.val
                                        + (step if event.angleDelta().y() > 0 else -step))))
        self.released.emit(self.val)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        a = self._edge()
        mid = self.height() / 2 - 2
        groove = QRectF(2, mid - 7, self.width() - 4, 14)
        # нижняя кромка корпуса освещена, верхняя в тени
        p.setPen(QPen(QColor(150, 156, 166, 150), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(groove.translated(0, 1.5), 7, 7)
        body = QLinearGradient(groove.topLeft(), groove.bottomLeft())
        for position, color in ((0.0, "#020303"), (0.55, "#0c0d0f"), (1.0, "#25282d")):
            body.setColorAt(position, QColor(color))
        p.setPen(QPen(QColor("#050607"), 1.2))
        p.setBrush(QBrush(body))
        p.drawRoundedRect(groove, 7, 7)
        slot = QRectF(groove.left() + 6, mid - 2.5, groove.width() - 12, 5)
        p.setPen(QPen(QColor("#000000"), 1))
        p.setBrush(QColor("#000000"))
        p.drawRoundedRect(slot, 2.5, 2.5)
        p.setPen(QPen(QColor(110, 116, 126, 110), 1))
        p.drawLine(QPointF(slot.left() + 2, slot.bottom() + 0.8),
                   QPointF(slot.right() - 2, slot.bottom() + 0.8))
        # риски шкалы под жёлобом
        for k in range(11):
            x = a + (self.width() - 2 * a) * k / 10
            long = k % 5 == 0
            p.setPen(QPen(QColor("#9aa0aa" if long else "#6d737c"), 1.3 if long else 1))
            p.drawLine(QPointF(x, groove.bottom() + 5), QPointF(x, groove.bottom() + (13 if long else 10)))
        # движок
        cap = self._cap_rect()
        if self.down:
            cap = cap.translated(0, 1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        p.drawRoundedRect(cap.translated(2.5, 4.5), 5, 5)
        metal = QLinearGradient(cap.topLeft(), cap.topRight())
        for position, color in ((0.0, "#5b616b"), (0.18, "#d4d8de"), (0.5, "#8d939c"),
                                (0.82, "#d4d8de"), (1.0, "#4e545d")):
            metal.setColorAt(position, QColor(color))
        p.setPen(QPen(QColor("#15171a"), 1.2))
        p.setBrush(QBrush(metal))
        p.drawRoundedRect(cap, 5, 5)
        shade = QLinearGradient(cap.topLeft(), cap.bottomLeft())    # купол по вертикали
        shade.setColorAt(0.0, QColor(255, 255, 255, 90))
        shade.setColorAt(0.5, QColor(255, 255, 255, 0))
        shade.setColorAt(1.0, QColor(0, 0, 0, 110))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(shade))
        p.drawRoundedRect(cap.adjusted(1, 1, -1, -1), 4, 4)
        cx = cap.center().x()                  # центральная риска и поперечные ребра
        p.setPen(QPen(QColor("#202327"), 2))
        p.drawLine(QPointF(cx, cap.top() + 4), QPointF(cx, cap.bottom() - 4))
        p.setPen(QPen(QColor(255, 255, 255, 140), 1))
        p.drawLine(QPointF(cx + 1.6, cap.top() + 4), QPointF(cx + 1.6, cap.bottom() - 4))
        for fraction in (0.14, 0.24, 0.76, 0.86):
            y = cap.top() + cap.height() * fraction
            p.setPen(QPen(QColor(0, 0, 0, 110), 1))
            p.drawLine(QPointF(cap.left() + 3, y), QPointF(cap.right() - 3, y))
            p.setPen(QPen(QColor(255, 255, 255, 90), 1))
            p.drawLine(QPointF(cap.left() + 3, y + 1), QPointF(cap.right() - 3, y + 1))
        p.end()


def lcd_digit_width(size=18):
    """Ширина одного знака индикатора Lcd (тот же шрифт), без создания виджета."""
    font = QFont("DejaVu Sans Mono")
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setBold(True)
    font.setPixelSize(size)
    return QFontMetrics(font).horizontalAdvance("0")


class Lcd(QFrame):
    """Индикатор в стиле экрана списка: крупная строка и (по желанию) мелкая под ней."""

    def __init__(self, size=22, sub=False, width=150, height=56):
        super().__init__()
        self.setObjectName("display")
        self.setFixedSize(width, height)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 2, 8, 2)
        layout.setSpacing(0)
        self.main = QLabel()
        font = QFont("DejaVu Sans Mono")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setBold(True)
        font.setPixelSize(size)
        self.main.setFont(font)
        self.main.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.main)
        self.sub = None
        if sub:
            self.sub = QLabel()
            small = QFont(font)
            small.setPixelSize(11)
            small.setBold(False)
            self.sub.setFont(small)
            self.sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.sub)

    def setText(self, main, sub=""):
        self.main.setText(main)
        if self.sub is not None:
            self.sub.setText(sub)


class Knob(QWidget):
    """Поворотная ручка: шкала, рифлёный хромированный корпус, белая метка.
    Тянуть вверх / вниз или крутить колесом; двойной щелчок - значение по умолчанию."""
    valueChanged = Signal(float)
    released = Signal()
    SWEEP = 270.0
    SCALE = 1.5                                  # рисунок рассчитан на 72 x 80

    def __init__(self, top=0, bottom=0):
        super().__init__()
        # top - запас над ручкой (название уходит вверх); bottom не используется:
        # высота кончается на базовой линии значения, как верх - на верхе названия
        self.top, self.bottom = top, bottom
        self.setFixedSize(round(72 * self.SCALE), self.label_height(top))
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.name, self.low, self.high, self.default = "", 0.0, 1.0, 0.5
        self.val, self.show_text, self.drag = 0.5, str, None

    @classmethod
    def label_font(cls, base):
        font = QFont(base)
        font.setPixelSize(15)
        return font

    @classmethod
    def label_height(cls, top):
        """Название: верх заглавных букв на нулевой линии; значение: его базовая линия -
        нижний край виджета. Поэтому отступы сверху и снизу окна равны."""
        metrics = QFontMetrics(cls.label_font(QFont()))
        return top + 100 + metrics.ascent()

    def configure(self, name, low, high, default, value, show_text):
        self.name, self.low, self.high, self.default = name, low, high, default
        self.val, self.show_text = value, show_text
        self.update()

    def value(self):
        return self.val

    def _set(self, value):
        value = max(self.low, min(self.high, value))
        if value != self.val:
            self.val = value
            self.update()
            self.valueChanged.emit(value)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag = (event.position().y(), self.val)

    def mouseMoveEvent(self, event):
        if self.drag:
            moved = self.drag[0] - event.position().y()
            self._set(self.drag[1] + moved / (140.0 * self.SCALE) * (self.high - self.low))

    def mouseReleaseEvent(self, event):
        if self.drag and event.button() == Qt.MouseButton.LeftButton:
            self.drag = None
            self.released.emit()

    def mouseDoubleClickEvent(self, event):
        self._set(self.default)
        self.released.emit()

    def wheelEvent(self, event):
        step = (self.high - self.low) / 40.0
        self._set(self.val + (step if event.angleDelta().y() > 0 else -step))
        self.released.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        small = self.label_font(self.font())
        p.setFont(small)
        p.setPen(QColor(theme.GLOW_DIM))
        width = 72
        cap = p.fontMetrics().capHeight()
        name = p.fontMetrics().elidedText(self.name, Qt.TextElideMode.ElideRight,
                                          int(width * self.SCALE) - 2)
        p.drawText(QPointF((width * self.SCALE - p.fontMetrics().horizontalAdvance(name)) / 2, cap),
                   name)
        p.translate(0, self.top)                  # дальше - ручка
        p.scale(self.SCALE, self.SCALE)
        center = QPointF(width / 2, 40)
        span = self.high - self.low
        fraction = (self.val - self.low) / span if span else 0.0
        angle = -self.SWEEP / 2 + fraction * self.SWEEP
        p.save()
        p.translate(center)
        for k in range(11):                       # шкала
            a = math.radians(-self.SWEEP / 2 + self.SWEEP * k / 10)
            long = k % 5 == 0
            p.setPen(QPen(QColor("#b4bac4" if long else "#767c86"), 1.6 if long else 1.1))
            p.drawLine(QPointF(math.sin(a) * 24, -math.cos(a) * 24),
                       QPointF(math.sin(a) * (30 if long else 28), -math.cos(a) * (30 if long else 28)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))          # тень под ручкой
        p.drawEllipse(QPointF(1.5, 3.5), 22, 22)
        ring = QRadialGradient(QPointF(-5, -7), 30)
        ring.setColorAt(0, QColor("#3a3e45"))
        ring.setColorAt(1, QColor("#0c0d0f"))
        p.setBrush(QBrush(ring))
        p.setPen(QPen(QColor("#050607"), 1))
        p.drawEllipse(QPointF(0, 0), 22, 22)
        p.rotate(angle)
        p.setPen(QPen(QColor(0, 0, 0, 150), 1.2))   # рифление по краю
        for k in range(30):
            a = math.radians(k * 12)
            p.drawLine(QPointF(math.sin(a) * 18.5, -math.cos(a) * 18.5),
                       QPointF(math.sin(a) * 21, -math.cos(a) * 21))
        body = QRadialGradient(QPointF(-6, -8), 26)
        for position, color in ((0.0, "#f2f4f7"), (0.45, "#a4abb5"), (1.0, "#454a52")):
            body.setColorAt(position, QColor(color))
        p.setPen(QPen(QColor("#15171a"), 1))
        p.setBrush(QBrush(body))
        p.drawEllipse(QPointF(0, 0), 17.5, 17.5)
        cap = QRadialGradient(QPointF(-4, -6), 16)
        for position, color in ((0.0, "#ffffff"), (0.5, "#c3c9d1"), (1.0, "#69707a")):
            cap.setColorAt(position, QColor(color))
        p.setBrush(QBrush(cap))
        p.setPen(QPen(QColor(0, 0, 0, 90), 1))
        p.drawEllipse(QPointF(0, 0), 12.5, 12.5)
        p.setPen(QPen(QColor("#15171a"), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(0, -4), QPointF(0, -15))   # метка-указатель
        p.setPen(QPen(QColor("#ffffff"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(0, -5), QPointF(0, -14))
        p.restore()
        p.resetTransform()
        p.setFont(small)
        p.setPen(QColor(theme.GLOW))
        text = self.show_text(self.val)           # значение - под ручкой, целиком
        p.drawText(QPointF((self.width() - p.fontMetrics().horizontalAdvance(text)) / 2,
                           self.height() - 0.5), text)
        p.end()


class ExpertButton(QWidget):
    """Небольшая круглая красная кнопка, наполовину утопленная в корпус."""
    toggled = Signal(bool)

    def __init__(self):
        super().__init__()
        self.on = self.pressed = False
        self.setFixedSize(44, 40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_on(self, on):
        if on != self.on:
            self.on = on
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressed = True
            self.update()

    def mouseReleaseEvent(self, event):
        if self.pressed and event.button() == Qt.MouseButton.LeftButton:
            self.pressed = False
            self.update()
            if self.rect().contains(event.position().toPoint()):
                self.toggled.emit(not self.on)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        p.setPen(QPen(QColor(150, 156, 166, 150), 1.5))       # освещённая кромка гнезда
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c + QPointF(0, 1.2), 17, 17)
        socket = QLinearGradient(c - QPointF(0, 17), c + QPointF(0, 17))
        socket.setColorAt(0, QColor("#000000"))
        socket.setColorAt(1, QColor("#2b2e33"))
        p.setPen(QPen(QColor("#050607"), 1.5))
        p.setBrush(QBrush(socket))
        p.drawEllipse(c, 17, 17)
        if self.on:                                           # свечение включённой кнопки
            for radius, alpha in ((19, 40), (16, 70)):
                glow = QColor("#ff2a2a")
                glow.setAlpha(alpha)
                p.setPen(QPen(glow, 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, radius - 3, radius - 3)
        sink = 2.5 if self.pressed else 0.0                   # кнопка торчит наполовину
        top = c + QPointF(0, 1 + sink)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 140))
        p.drawEllipse(top + QPointF(0, 2), 12.5, 12.5)
        dome = QRadialGradient(top - QPointF(4, 5), 20)
        stops = ((0.0, "#ffb0a8"), (0.3, "#ff3d33"), (1.0, "#7d0d0a")) if self.on else (
            (0.0, "#c06a64"), (0.3, "#8e1d18"), (1.0, "#3d0705"))
        for position, color in stops:
            dome.setColorAt(position, QColor(color))
        p.setBrush(QBrush(dome))
        p.setPen(QPen(QColor("#2a0605"), 1))
        p.drawEllipse(top, 12, 12)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 90 if self.on else 45), 1.2))
        p.drawArc(QRectF(top.x() - 9, top.y() - 9, 18, 18), 40 * 16, 90 * 16)
        p.end()


class Shutter(QWidget):
    """Шторка поверх окна ручек: закрыта - закрывает ручки целиком, открыта - уехала влево за
    край окна. Рисуется как рифлёная металлическая пластина с ручкой на правой кромке."""

    def __init__(self, panel):
        super().__init__(panel)
        self.setObjectName("shutter")
        self.offset = 0.0              # 0 - закрыта, 1 - открыта
        self.target = False
        self.anim = QVariantAnimation(self)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._moved)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.place()

    def set_open(self, on, animate=True):
        if on == self.target:
            return
        self.target = on
        end = 1.0 if on else 0.0
        self.anim.stop()
        span = tuning.SHUTTER_MS * abs(end - self.offset)
        if not animate or span <= 0:
            self.offset = end
            self.place()
            return
        self.anim.setStartValue(self.offset)
        self.anim.setEndValue(end)
        self.anim.setDuration(int(span))
        self.anim.start()

    def _moved(self, value):
        self.offset = float(value)
        self.place()

    def place(self):
        parent = self.parentWidget()
        if parent is None:
            return
        self.setGeometry(round(-self.offset * parent.width()), 0, parent.width(), parent.height())
        self.setVisible(self.offset < 0.999)
        self.raise_()

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        body = QLinearGradient(0, 0, 0, h)
        body.setColorAt(0.0, QColor("#4a4f57"))
        body.setColorAt(0.5, QColor("#363a40"))
        body.setColorAt(1.0, QColor("#2b2e33"))
        p.fillRect(0, 0, w, h, body)
        for y in range(4, h - 3, 7):                   # рёбра жалюзи
            p.fillRect(0, y, w, 2, QColor(0, 0, 0, 80))
            p.fillRect(0, y + 2, w, 1, QColor(255, 255, 255, 30))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        grip = QRectF(w - 19, h / 2 - 24, 9, 48)       # ручка на правой кромке: шторка уходит влево
        shade = QLinearGradient(grip.left(), 0, grip.right(), 0)
        shade.setColorAt(0.0, QColor("#8b9099"))
        shade.setColorAt(0.5, QColor("#d2d6dc"))
        shade.setColorAt(1.0, QColor("#6e737b"))
        p.setPen(QPen(QColor(0, 0, 0, 170), 1))
        p.setBrush(shade)
        p.drawRoundedRect(grip, 4, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 70), 2))   # блик на кромке с ручкой
        p.drawLine(w - 2, 1, w - 2, h - 2)
        p.setPen(QPen(QColor(0, 0, 0, 190), 2))        # рамка и толщина пластины слева
        p.drawRect(QRectF(1, 1, w - 2, h - 2))
        p.fillRect(0, 0, 6, h, QColor(0, 0, 0, 70))


class Drum(QWidget):
    """Барабан: при смене содержимого окна ручек старое уходит вниз, а новое приходит сверху,
    как будто проворачивается барабан с блоками."""

    def __init__(self, panel):
        super().__init__(panel)
        self.setObjectName("drum")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.old = self.new = None
        self.progress = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.valueChanged.connect(self._moved)
        self.anim.finished.connect(self.hide)
        self.hide()

    def stop(self):
        self.anim.stop()
        self.hide()

    def run(self, old, new, rect):
        self.old, self.new, self.progress = old, new, 0.0
        self.setGeometry(rect)
        self.anim.setDuration(tuning.DRUM_MS)
        self.show()
        self.raise_()
        self.anim.start()

    def _moved(self, value):
        self.progress = float(value)
        self.update()

    def paintEvent(self, _):
        if self.old is None or self.new is None:
            return
        p = QPainter(self)
        shift = round(self.progress * self.height())
        p.drawPixmap(0, shift, self.old)
        p.drawPixmap(0, shift - self.height(), self.new)


class ExpertPanel(QFrame):
    """Окно режима эксперта: до трёх ручек выбранного фильтра.
    codes - все названия фильтров (ширина названия слева по самому длинному);
    line, space - высота строки и ширина пробела шрифта списка: значение под ручкой
    получает строку, название над ручкой уходит вверх на пробел."""
    changed = Signal(str, str, float)       # фильтр, параметр, значение
    committed = Signal()

    def __init__(self, codes=("ORC",), line=16, space=4, height=0):
        super().__init__()
        self.setObjectName("display")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(0)
        self.title = QLabel("")
        face = QFont(self.title.font())
        face.setBold(True)
        title_w = max(QFontMetrics(face).horizontalAdvance(c) for c in codes) + 16
        title_w = max(52, title_w)
        self.title.setFixedWidth(title_w)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title)
        self.notice = QLabel("")                  # предупреждение, пока фильтр не выбран
        self.notice.setWordWrap(True)
        self.notice.setAlignment(Qt.AlignmentFlag.AlignCenter)
        small = QFont(self.notice.font())
        small.setPixelSize(15)
        self.notice.setFont(small)
        self.knobs = [Knob(top=space, bottom=line) for _ in range(3)]
        centre = Qt.AlignmentFlag.AlignVCenter
        for knob in self.knobs:
            layout.addWidget(knob, 0, centre)
        # height - заданная высота окна: содержимое не растёт и стоит по центру
        self.setFixedSize(8 + 8 + title_w + 3 * round(72 * Knob.SCALE),
                          max(height, 4 + 4 + self.knobs[0].height()))
        self.switch = LoudSwitch(3 * round(72 * Knob.SCALE), self.knobs[0].height())
        layout.addWidget(self.switch, 0, centre)
        layout.addWidget(self.notice, 1)
        self.switch.hide()
        self.code = None
        for index, knob in enumerate(self.knobs):
            knob.valueChanged.connect(lambda value, i=index: self._moved(i, value))
            knob.released.connect(self.committed.emit)
        self.keys = []
        self.drum = Drum(self)
        self.show_filter(None)
        self.shutter = Shutter(self)

    def set_open(self, on, animate=True):
        """Шторка: открыта - ручки доступны, закрыта - закрыты."""
        self.shutter.set_open(on, animate)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "shutter"):
            self.shutter.place()

    def _moved(self, index, value):
        if self.code and index < len(self.keys):
            self.changed.emit(self.code, self.keys[index], value)

    def set_notice(self, text):
        self.notice.setText(text)

    def _swap(self, change, apply):
        """Применяет apply(); если содержимое меняется на открытой панели - барабаном."""
        animate = (change and tuning.DRUM_MS > 0 and self.isVisible()
                   and hasattr(self, "shutter") and self.shutter.target
                   and not self.shutter.isVisible())
        rect = QRect(3, 3, self.width() - 6, self.height() - 6)
        if animate:
            self.drum.stop()
            old = self.grab(rect)
        apply()
        if animate:
            self.layout().activate()
            self.drum.run(old, self.grab(rect), rect)

    def show_loud(self, mode, names, tips):
        """Выравнивание громкости: вместо ручек - переключатель на четыре положения."""
        def apply():
            self.code, self.keys = "RG", []
            self.title.setText("RG")
            self.title.show()
            self.notice.hide()
            for knob in self.knobs:
                knob.hide()
            self.switch.configure(mode, names, tips)
            self.switch.show()
        self._swap(self.code != "RG", apply)

    def show_filter(self, code, params=(), values=None, label=str):
        """code - фильтр или None (пустое окно с предупреждением). params - effects.Param."""
        def apply():
            self.switch.hide()
            self.code, self.keys = code, [p.key for p in params]
            self.title.setText(code or "")
            self.title.setVisible(bool(code))
            self.notice.setVisible(not code)
            for index, knob in enumerate(self.knobs):
                if code and index < len(params):
                    p = params[index]
                    knob.configure(label(p.label), p.low, p.high, p.default,
                                   (values or {}).get(p.key, p.default), unit_text(p))
                    knob.show()
                else:
                    knob.hide()
        self._swap(self.code != code, apply)


def unit_text(param):
    def show(value):
        if param.unit == "Hz":
            return f"{value / 1000:.1f} kHz"
        return f"{value:.{param.decimals}f} {param.unit}".strip()
    return show


class LoudSwitch(QWidget):
    """Горизонтальный переключатель на четыре положения (выравнивание громкости).
    Номер - над положением, короткое имя - под ним; тянуть рычаг или щёлкнуть по положению."""
    chosen = Signal(int)           # 1..4
    released = Signal()

    def __init__(self, width, height):
        super().__init__()
        self.setFixedSize(width, height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.mode, self.names, self.tips, self.drag = 1, ("1", "2", "3", "4"), (), False

    def configure(self, mode, names, tips):
        self.mode, self.names, self.tips = mode, tuple(names), tuple(tips)
        self.update()

    # пустое место слева от подписи RG (с её полем) и справа от последней подписи равно:
    # первая риска - в 44 px от левого края, последняя - в 67 px от правого
    FIRST, LAST_FROM_RIGHT = 44.0, 67.0

    def _x(self, index):
        return self.FIRST + index * (self.width() - self.LAST_FROM_RIGHT - self.FIRST) / 3

    def _index_at(self, x):
        return max(0, min(3, round((x - self.FIRST) / ((self.width() - self.LAST_FROM_RIGHT
                                                         - self.FIRST) / 3))))

    def _pick(self, x):
        mode = self._index_at(x) + 1
        if mode != self.mode:
            self.mode = mode
            self.update()
            self.chosen.emit(mode)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag = True
            self._pick(event.position().x())

    def mouseMoveEvent(self, event):
        if self.drag:
            self._pick(event.position().x())

    def mouseReleaseEvent(self, event):
        if self.drag and event.button() == Qt.MouseButton.LeftButton:
            self.drag = False
            self.released.emit()

    def wheelEvent(self, event):
        step = 1 if event.angleDelta().y() > 0 else -1
        mode = max(1, min(4, self.mode + step))
        if mode != self.mode:
            self.mode = mode
            self.update()
            self.chosen.emit(mode)
            self.released.emit()

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            index = self._index_at(event.pos().x())
            if index < len(self.tips):
                QToolTip.showText(event.globalPos(), self.tips[index], self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = Knob.label_font(self.font())
        p.setFont(font)
        metrics = p.fontMetrics()
        cap = metrics.capHeight()
        mid = self.height() / 2
        for index in range(4):
            x = self._x(index)
            active = index + 1 == self.mode
            p.setPen(QColor(theme.GLOW if active else theme.GLOW_DIM))
            number = str(index + 1)
            p.drawText(QPointF(x - metrics.horizontalAdvance(number) / 2, cap), number)
            name = self.names[index] if index < len(self.names) else ""
            p.drawText(QPointF(x - metrics.horizontalAdvance(name) / 2, self.height() - 0.5), name)
            p.setPen(QPen(QColor("#b4bac4" if active else "#767c86"), 1.4))
            p.drawLine(QPointF(x, mid - 22), QPointF(x, mid - 14))         # риски положений
            p.drawLine(QPointF(x, mid + 14), QPointF(x, mid + 22))
        rail = QRectF(self._x(0) - 10, mid - 5, self._x(3) - self._x(0) + 20, 10)
        groove = QLinearGradient(rail.topLeft(), rail.bottomLeft())
        groove.setColorAt(0, QColor("#000000"))
        groove.setColorAt(1, QColor("#2b2e33"))
        p.setPen(QPen(QColor("#050607"), 1))
        p.setBrush(QBrush(groove))
        p.drawRoundedRect(rail, 5, 5)
        x = self._x(self.mode - 1)
        lever = QRectF(x - 12, mid - 17, 24, 34)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        p.drawRoundedRect(lever.translated(1.5, 2.5), 5, 5)
        body = QLinearGradient(lever.topLeft(), lever.topRight())
        for position, color in ((0.0, "#6c727c"), (0.35, "#f2f4f7"), (0.65, "#a4abb5"), (1.0, "#454a52")):
            body.setColorAt(position, QColor(color))
        p.setPen(QPen(QColor("#15171a"), 1))
        p.setBrush(QBrush(body))
        p.drawRoundedRect(lever, 5, 5)
        p.setPen(QPen(QColor("#15171a"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(x, mid - 11), QPointF(x, mid + 11))             # метка рычага
        p.setPen(QPen(QColor("#ffffff"), 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(x, mid - 10), QPointF(x, mid + 10))
        p.end()


class NeedleMeter(QWidget):
    """Стрелочный индикатор уровня одного канала. Шкала не зависит от цвета подсветки:
    зелёные деления, красная зона. Положение стрелки - 0..1 (см. meter.py)."""
    GREEN, RED = "#46c46f", "#e5483c"

    def __init__(self, channel="L", mode="vu"):
        super().__init__()
        self.channel, self.mode, self.fraction = channel, mode, 0.0
        self.setMinimumSize(170, 60)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

    def set_fraction(self, value):
        value = max(0.0, min(1.0, value))
        if abs(value - self.fraction) > 0.002:
            self.fraction = value
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        outer = QRectF(1, 1, w - 2, h - 3)
        p.setPen(QPen(QColor(150, 156, 166, 120), 1))                 # освещённая нижняя кромка
        p.drawLine(QPointF(5, h - 0.8), QPointF(w - 5, h - 0.8))
        face = QLinearGradient(outer.topLeft(), outer.bottomLeft())
        face.setColorAt(0, QColor("#050807"))
        face.setColorAt(1, QColor("#161c1a"))
        p.setPen(QPen(QColor("#050607"), 1.5))
        p.setBrush(QBrush(face))
        p.drawRoundedRect(outer, 6, 6)
        p.setClipRect(outer.adjusted(2, 2, -2, -2))
        sweep = math.radians(54)
        pivot = QPointF(w / 2, h - 7)
        radius = min(h * 0.80, (w / 2 - 18) / math.sin(sweep))
        small = QFont(self.font())
        small.setPixelSize(10)
        p.setFont(small)
        metrics = p.fontMetrics()

        def point(fraction, r):
            a = -sweep + 2 * sweep * fraction
            return QPointF(pivot.x() + math.sin(a) * r, pivot.y() - math.cos(a) * r)

        for fraction, label, red, long in meter.ticks(self.mode):
            color = QColor(self.RED if red else self.GREEN)
            p.setPen(QPen(color, 1.6 if long else 1.0))
            p.drawLine(point(fraction, radius - (9 if long else 5)), point(fraction, radius))
            if label:
                spot = point(fraction, radius + 8)
                p.drawText(QPointF(spot.x() - metrics.horizontalAdvance(label) / 2,
                                   spot.y() + metrics.ascent() / 2 - 1), label)
        arc = QRectF(pivot.x() - radius, pivot.y() - radius, 2 * radius, 2 * radius)
        edge = meter.vu_fraction(meter.VU_REF) if self.mode != "ppm" else meter.ppm_fraction(meter.PPM_RED)
        start = 90 - math.degrees(sweep)
        total = 2 * math.degrees(sweep)
        p.setPen(QPen(QColor(self.GREEN), 2))
        p.drawArc(arc, int((start + total * (1 - edge)) * 16), int(total * edge * 16))
        p.setPen(QPen(QColor(self.RED), 3.2))
        p.drawArc(arc, int(start * 16), int(total * (1 - edge) * 16))
        p.setPen(QColor(self.GREEN))
        caption = "VU" if self.mode != "ppm" else "PPM"
        p.drawText(QPointF(w / 2 - metrics.horizontalAdvance(caption) / 2, pivot.y() - radius * 0.38),
                   caption)
        p.drawText(QPointF(10, h - 9), self.channel)
        tip = point(self.fraction, radius - 3)
        p.setPen(QPen(QColor(0, 0, 0, 150), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(pivot + QPointF(1.2, 1.5), tip + QPointF(1.2, 1.5))
        p.setPen(QPen(QColor("#f0f2f4"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(pivot, tip)
        p.setPen(QPen(QColor("#050607"), 1))
        p.setBrush(QColor("#aab0b8"))
        p.drawEllipse(pivot, 4.5, 4.5)
        p.end()


class LedMeter(NeedleMeter):
    """Светодиодный столбик уровня: зелёные сегменты, жёлтые у предела, красные при
    зашкаливании; отдельный сегмент задерживается на пике (PEAK_HOLD секунд).
    Цвета не зависят от подсветки экрана."""
    SEGMENTS = 40
    PEAK_HOLD = 1.0
    YELLOW = "#e8c23a"

    def __init__(self, channel="L", mode="vu"):
        super().__init__(channel, mode)
        self.peak, self.peak_time = 0.0, 0.0

    def set_fraction(self, value):
        value = max(0.0, min(1.0, value))
        now = time.monotonic()
        if value >= self.peak or now - self.peak_time > self.PEAK_HOLD:
            self.peak = value if value >= self.peak else max(value, self.peak - 0.03)
            if value >= self.peak:
                self.peak_time = now
        changed = abs(value - self.fraction) > 0.002
        self.fraction = value
        if changed or self.peak > value:
            self.update()

    def _color(self, fraction):
        red = (meter.vu_fraction(meter.VU_REF) if self.mode != "ppm"
               else meter.ppm_fraction(meter.PPM_RED))
        if fraction > red:
            return self.RED
        return self.YELLOW if fraction > red - 0.08 else self.GREEN

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        outer = QRectF(1, 1, w - 2, h - 3)
        p.setPen(QPen(QColor(150, 156, 166, 120), 1))
        p.drawLine(QPointF(5, h - 0.8), QPointF(w - 5, h - 0.8))
        face = QLinearGradient(outer.topLeft(), outer.bottomLeft())
        face.setColorAt(0, QColor("#050807"))
        face.setColorAt(1, QColor("#161c1a"))
        p.setPen(QPen(QColor("#050607"), 1.5))
        p.setBrush(QBrush(face))
        p.drawRoundedRect(outer, 6, 6)
        small = QFont(self.font())
        small.setPixelSize(10)
        p.setFont(small)
        metrics = p.fontMetrics()
        left, right = 26.0, w - 12.0
        text_h = metrics.height()
        bar_h = max(10.0, min(30.0, h - text_h - 26))
        top = (h - (bar_h + 4 + text_h)) / 2          # столбик и шкала - по центру окна
        p.setPen(QColor(self.GREEN))
        p.drawText(QPointF(9, top + bar_h / 2 + metrics.ascent() / 2 - 1), self.channel)
        step = (right - left) / self.SEGMENTS
        peak_index = min(self.SEGMENTS - 1, int(self.peak * self.SEGMENTS))
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(self.SEGMENTS):
            fraction = (i + 0.5) / self.SEGMENTS
            color = QColor(self._color(fraction))
            lit = fraction <= self.fraction or (i == peak_index and self.peak > 0.01)
            if not lit:
                color.setAlpha(45)
            p.setBrush(color)
            p.drawRect(QRectF(left + i * step + 0.5, top, step - 1.5, bar_h))
        for fraction, label, red, long in meter.ticks(self.mode):
            x = left + fraction * (right - left)
            p.setPen(QPen(QColor(self.RED if red else self.GREEN), 1))
            p.drawLine(QPointF(x, top + bar_h + 1), QPointF(x, top + bar_h + (4 if long else 2)))
            if label:
                p.drawText(QPointF(x - metrics.horizontalAdvance(label) / 2,
                                   top + bar_h + 4 + metrics.ascent()), label)
        p.end()
