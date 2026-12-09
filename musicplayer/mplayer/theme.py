"""Внешний вид: графитовая передняя панель и тёмный экран с бирюзовым свечением,
как у люминесцентных дисплеев аппаратуры hi-fi. Все цвета собраны здесь."""

# ободки кнопок
PLAY_RIM = "#35e06a"      # воспроизведение - зелёный
WIND_RIM = "#ffd21f"      # "Промотать" - жёлтый
SKIP_RIM = "#ff8316"      # "Назад" / "Вперёд" - оранжевый
ERR_RIM = "#ff3030"       # журнал ошибок: есть ошибки (нет ошибок - PLAY_RIM)

PANEL = "#2b2e33"         # корпус
TEXT = "#e4e6ea"
SCREEN = "#06100f"        # стекло экрана (зависит от подсветки)
SCREEN_ROW = "#0a1817"    # через строку
GLOW = "#8cecdd"          # свет экрана: текст, значки
GLOW_DIM = "#4c8f87"
SELECTED = "#173f3b"
PLAYING = "#1d6a60"
PLAYING_TEXT = "#f0fffc"

# подсветка экрана по кругу: название, цвет света. Первая - исходная.
LIGHTS = (("default", "#8cecdd"), ("blue", "#3a9fe8"), ("red", "#ff4a3d"),
          ("violet", "#b57bff"), ("white", "#f4f7f8"), ("yellow", "#ffe14d"))
light_index = 0


def blend(top, bottom, amount):
    """Смесь цветов #rrggbb: amount - доля top."""
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (top, bottom))
    return "#" + "".join(f"{round(x * amount + y * (1 - amount)):02x}" for x, y in zip(a, b, strict=True))


def set_light(index):
    """Меняет подсветку: свет экрана и всё, что от него зависит."""
    global light_index, GLOW, GLOW_DIM, SELECTED, PLAYING, PLAYING_TEXT, SCREEN, SCREEN_ROW
    light_index = index % len(LIGHTS)
    if light_index == 0:             # исходная подсветка: прежние точные цвета
        GLOW, GLOW_DIM, SELECTED, PLAYING = "#8cecdd", "#4c8f87", "#173f3b", "#1d6a60"
        PLAYING_TEXT, SCREEN, SCREEN_ROW = "#f0fffc", "#06100f", "#0a1817"
        return 0
    GLOW = LIGHTS[light_index][1]
    GLOW_DIM = blend(GLOW, "#000000", 0.5)
    SELECTED = blend(GLOW, "#050707", 0.22)
    PLAYING = blend(GLOW, "#050707", 0.42)
    PLAYING_TEXT = blend(GLOW, "#ffffff", 0.2) if light_index == 4 else blend(GLOW, "#ffffff", 0.8)
    SCREEN = blend(GLOW, "#000000", 0.035)
    SCREEN_ROW = blend(GLOW, "#000000", 0.07)
    return light_index


# вдавленная рамка экрана: верх и лево в тени, низ и право освещены
BEZEL = "border: 4px solid; border-color: #0b0c0d #565b63 #6a707a #15171a; border-radius: 8px;"


def _raised(top, bottom):
    return f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {top}, stop:1 {bottom})"


def style():
    return f"""
QMainWindow, QDialog, QMessageBox {{ background: {PANEL}; }}
QWidget {{ color: {TEXT}; }}
QToolTip {{ background: #15171a; color: {TEXT}; border: 1px solid #666b74; }}

QPushButton {{
    background: {_raised("#646a73", "#373b42")};
    border: 1px solid #15171a; border-top-color: #8a909a; border-bottom: 4px solid #15171a;
    border-radius: 7px; padding: 5px 14px;
}}
QPushButton:hover {{ background: {_raised("#737a84", "#41464e")}; }}
QPushButton:pressed {{
    background: {_raised("#2e3238", "#4a4f57")};
    border-top: 4px solid #15171a; border-bottom: 1px solid #8a909a;
}}

QComboBox {{
    background: {_raised("#5b616a", "#353940")};
    border: 1px solid #15171a; border-top-color: #848a94; border-bottom: 3px solid #15171a;
    border-radius: 6px; padding: 3px 10px;
}}
QComboBox:hover {{ background: {_raised("#69707a", "#3e434b")}; }}
QComboBox:on {{ background: #30343a; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox::down-arrow {{
    width: 0; height: 0; border-left: 5px solid transparent;
    border-right: 5px solid transparent; border-top: 6px solid {TEXT};
}}
QComboBox QAbstractItemView, QMenu {{
    background: #33373d; border: 1px solid #6a707a; color: {GLOW};
    selection-background-color: {PLAYING}; selection-color: {PLAYING_TEXT};
}}
QComboBox {{ color: {GLOW}; }}
QMenu::item {{ padding: 5px 22px; }}
QMenu::item:selected {{ background: {PLAYING}; }}
QMenu::item:disabled {{ color: #7a7f87; }}

QLineEdit {{ background: #17191c; {BEZEL} border-width: 2px; padding: 3px; }}

QTableView {{
    background: {SCREEN}; alternate-background-color: {SCREEN_ROW}; color: {GLOW};
    selection-background-color: {SELECTED}; selection-color: {PLAYING_TEXT}; {BEZEL}
}}
QHeaderView {{ background: {SCREEN}; }}
QHeaderView::section {{
    background: {_raised("#3a4146", "#23282c")}; color: {GLOW_DIM}; padding: 5px;
    border: none; border-right: 1px solid #0b0c0d; border-bottom: 2px solid #0b0c0d;
}}
QTreeWidget {{ background: {SCREEN}; color: {GLOW}; {BEZEL} }}

QFrame#display {{ background: {SCREEN}; {BEZEL} }}
QFrame#display QLabel {{ color: {GLOW}; background: transparent; }}
QLabel#now {{ font-weight: bold; }}

QScrollBar:vertical {{ background: #101214; width: 16px; }}
QScrollBar:horizontal {{ background: #101214; height: 16px; }}
QScrollBar::handle {{
    background: {_raised("#70767f", "#42464d")}; border: 1px solid #8a909a;
    border-radius: 5px; min-height: 30px; min-width: 30px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QPlainTextEdit, QTextBrowser {{ background: {SCREEN}; color: {GLOW}; {BEZEL} }}
"""


def palette_colors():
    """Тёмная палитра для окон, которые не покрыты таблицей стилей (диалог файлов и др.)."""
    return {"Window": PANEL, "WindowText": TEXT, "Base": "#1b1d20", "AlternateBase": "#23262a",
            "Text": TEXT, "Button": "#3a3e45", "ButtonText": TEXT, "Highlight": PLAYING,
            "HighlightedText": "#ffffff", "ToolTipBase": "#15171a", "ToolTipText": TEXT,
            "PlaceholderText": "#8a8f97", "BrightText": "#ffffff", "Link": GLOW}
