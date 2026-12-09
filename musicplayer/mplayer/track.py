"""Одна строка плейлиста."""
from dataclasses import dataclass, field


@dataclass(eq=False)             # строки различаются как объекты
class Track:
    path: str                      # файл, образ или устройство
    kind: str = "file"             # file | raw | cdda | cdparanoia | bluray | pending
    title: str = ""
    artist: str = ""
    album: str = ""
    number: str = ""
    date: str = ""
    genre: str = ""
    start: float = 0.0             # начало дорожки внутри источника, сек
    length: float = 0.0            # 0 - до конца файла (или неизвестно)
    bounded: bool = False          # True - остановиться через length секунд
    rate: int = 0                  # частота дискретизации источника
    channels: int = 0              # 0 - неизвестно
    clip: float = 0.0              # начало отрывка при выборочном проигрывании
    label: str = ""                # какой это отрывок
    format: str = ""               # кодек
    bitrate: int = 0               # бит/с
    mode: str = ""                 # VBR | CBR
    options: dict = field(default_factory=dict)

    def apply(self, tags):
        for key in ("title", "artist", "album", "date", "genre"):
            if tags.get(key) and not getattr(self, key):
                setattr(self, key, tags[key])
        if tags.get("track") and not self.number:
            self.number = tags["track"]
