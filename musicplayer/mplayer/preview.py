"""Выборочное проигрывание: начало, середина и конец каждой композиции."""
from dataclasses import replace

PARTS = (("begin", "Начало"), ("middle", "Середина"), ("end", "Конец"))
DURATIONS = (10, 15, 25, 30, 50)


def fragments(length, seconds, parts):
    """[(начало, длительность, подпись)]. Пересекающиеся отрывки объединяются,
    чтобы в короткой композиции звук не повторялся."""
    if not length:                       # длина неизвестна: можно только начало
        return [(0.0, float(seconds), "Начало")]
    size = min(float(seconds), length)
    starts = {"begin": 0.0, "middle": (length - size) / 2, "end": length - size}
    result = []
    for key, label in PARTS:
        if key not in parts:
            continue
        start, end = starts[key], starts[key] + size
        if result and start <= result[-1][1] + 0.001:
            result[-1][1] = max(result[-1][1], end)
            result[-1][2].append(label)
        else:
            result.append([start, end, [label]])
    return [(a, b - a, " + ".join(labels)) for a, b, labels in result]


class Sequence:
    """Порядок проигрывания: целые дорожки или их отрывки."""

    def __init__(self):
        self.enabled, self.seconds = False, 30
        self.parts = {"begin", "middle", "end"}
        self._made, self._source = {}, {}
        self.peeked = None       # строка, показываемая тремя отрывками по кнопке

    def configure(self, enabled, seconds, parts):
        self.enabled, self.seconds, self.parts = enabled, seconds, set(parts)
        self._made, self._source = {}, {}
        self.peeked = None

    def peek(self, track):
        """Разовый показ строки: начало, середина и конец, при любых настройках."""
        self.end_peek()
        self.peeked = track
        self._made.pop(track, None)

    def end_peek(self):
        if self.peeked is not None:
            self._made.pop(self.peeked, None)
            self.peeked = None

    def items(self, track):
        """Что играть для строки списка. Объекты для одной строки всегда те же."""
        peek = track is self.peeked
        if not peek and (not self.enabled or not self.parts):
            return [track]
        if track not in self._made:
            made = []
            parts = {key for key, _ in PARTS} if peek else self.parts
            for start, length, label in fragments(track.length, self.seconds, parts):
                whole_end = track.length and start + length >= track.length - 0.001
                item = replace(
                    track, clip=start, length=length, label=label,
                    # отрывок до самого конца играется, пока не кончится звук
                    bounded=track.bounded or not whole_end)
                self._source[item] = track
                made.append(item)
            self._made[track] = made
        return self._made[track]

    def source(self, item):
        """Строка списка, которой принадлежит дорожка или отрывок."""
        return self._source.get(item, item)

    def following(self, item, next_row):
        """Следующий отрывок той же строки или первый отрывок следующей.
        next_row(строка) -> следующая строка или None."""
        row = self.source(item)
        made = self.items(row)
        if item in made and made.index(item) + 1 < len(made):
            return made[made.index(item) + 1]
        following = next_row(row)
        return None if following is None else self.items(following)[0]
