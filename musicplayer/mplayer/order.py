"""Порядок проигрывания списка, как в аппаратных проигрывателях.

Повтор (три состояния): None - выключен, "one" - одна композиция, "list" - весь список.
Случайно (включено / выключено) работает независимо от повтора:
  - каждая композиция один раз за круг; после круга проигрывание останавливается,
    а при повторе списка начинается новый круг;
  - повтор одной композиции сильнее случайного порядка.
Кнопки "Вперёд" и "Назад" учитывают оба режима (step). Модуль не зависит от Qt."""
import random

REPEATS = (None, "one", "list")


class Order:
    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.repeat = None
        self.shuffle = False
        self.reset()

    def reset(self):
        self.played = set()      # дорожки, уже сыгранные в текущем круге
        self.picks = {}          # дорожка -> выбранная следом (для плавного перехода)
        self.history = []        # что звучало: для кнопки "Назад" в случайном порядке

    @property
    def active(self):
        """Порядок отличается от обычного (нужен разбор в окне)."""
        return self.shuffle or self.repeat == "list"

    def set_modes(self, repeat, shuffle):
        self.repeat = repeat if repeat in REPEATS else None
        self.shuffle = bool(shuffle)
        self.reset()

    def cycle_repeat(self):
        """Нажатие "Повтор": выкл -> одна -> список -> выкл."""
        self.repeat = REPEATS[(REPEATS.index(self.repeat) + 1) % len(REPEATS)]
        return self.repeat

    def toggle_shuffle(self):
        self.shuffle = not self.shuffle
        self.reset()
        return self.shuffle

    def visit(self, track):
        """Дорожка начала звучать: выбор, приведший к ней, использован."""
        for before, picked in list(self.picks.items()):
            if picked is track:
                del self.picks[before]
        if not self.history or self.history[-1] is not track:
            self.history.append(track)
            del self.history[:-500]

    def _pick(self, tracks, row, row_of, usable, new_round):
        row_of = row_of or (lambda t: tracks.index(t) if t in tracks else -1)
        current = tracks[row]
        pick = self.picks.get(current)
        if pick is not None and row_of(pick) >= 0:
            return row_of(pick)
        self.played.add(current)
        candidates = [t for t in tracks if usable(t) and t not in self.played]
        if not candidates and new_round:          # круг закончен: новый, без текущей
            self.played = {current}
            candidates = [t for t in tracks if usable(t) and t is not current]
        if not candidates:
            return None
        pick = self.rng.choice(candidates)
        self.picks[current] = pick
        self.played.add(pick)
        return row_of(pick)

    def following(self, tracks, row, row_of=None, usable=lambda t: t.kind != "pending"):
        """Строка, которая играет сама следом за row, или None (остановиться).
        Ответ для одной строки не меняется, пока не сыграна следующая."""
        if not 0 <= row < len(tracks):
            return None
        if self.repeat == "one":
            return row
        if self.shuffle:
            return self._pick(tracks, row, row_of, usable, self.repeat == "list")
        if row + 1 < len(tracks):
            return row + 1
        return 0 if self.repeat == "list" else None

    def step(self, tracks, row, direction, row_of=None, usable=lambda t: t.kind != "pending"):
        """Кнопки "Вперёд" (direction 1) и "Назад" (-1): строка или None."""
        if not tracks:
            return None
        if not 0 <= row < len(tracks):
            return 0
        row_of = row_of or (lambda t: tracks.index(t) if t in tracks else -1)
        if self.shuffle:
            if direction > 0:
                return self._pick(tracks, row, row_of, usable, True)
            if self.history and self.history[-1] is tracks[row]:
                self.history.pop()
            while self.history and row_of(self.history[-1]) < 0:
                self.history.pop()
            return row_of(self.history[-1]) if self.history else None
        target = row + direction
        if 0 <= target < len(tracks):
            return target
        return target % len(tracks) if self.repeat == "list" else None
