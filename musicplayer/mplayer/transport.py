"""Логика кнопок управления: короткое и долгое нажатие, промотка, ход по списку,
подсветка ободков. Здесь нет зависимости от Qt.

"rewind" и "forward" (промотать назад/вперёд):
    короче WIND_HOLD - начало, середина и конец предыдущей/следующей композиции;
    дольше - промотка текущей композиции, пока кнопка удерживается.
"prev" и "next" (назад/вперёд):
    короче SCROLL_HOLD - предыдущая/следующая композиция с начала;
    дольше - ход по списку, при отпускании играется выбранная композиция.

host: player (engine.Engine), sequence (preview.Sequence), count(), current_row(),
play(row, peek), select(row), run(действие, ...).
"""
import time

from . import settings

DIRECTION = {"prev": -1, "rewind": -1, "forward": 1, "next": 1}
WIND = ("rewind", "forward")


class Transport:
    def __init__(self, host, clock=time.monotonic):
        self.host, self.clock = host, clock
        self.speed = settings.WIND_SPEED
        self.held = None             # имя удерживаемой кнопки
        self.since = 0.0
        self.engaged = False         # удержание дольше порога
        self.wind = None             # состояние промотки
        self.row = -1                # строка при ходе по списку
        self.steps, self.next_step = 0, 0.0
        self.peek_direction = 0
        self.flash_name, self.flash_until = None, 0.0

    # --- события кнопок ---
    def press(self, name):
        if self.held:
            return
        self.held, self.since, self.engaged = name, self.clock(), False

    def release(self, name, inside=True):
        if self.held != name:
            return
        self.tick()                  # порог мог наступить между тактами таймера
        engaged = self.engaged
        self.held, self.engaged = None, False
        if engaged:
            if name in WIND:
                self._end_wind()
            elif self.row >= 0:
                row, self.row = self.row, -1
                self.host.play(row, False)
        elif inside:                 # курсор увели с кнопки - нажатие отменено
            self._click(name)

    def cancel(self):
        """Прерывает удержание без действия (список очищен и т. п.)."""
        self.held, self.engaged, self.wind, self.row = None, False, None, -1

    def tick(self):
        if not self.held:
            return
        now = self.clock()
        if self.held in WIND:
            if not self.engaged and now - self.since >= settings.WIND_HOLD:
                self.engaged = True
                self._start_wind(self.since + settings.WIND_HOLD)
            if self.engaged and self.wind:
                self._move(now)
        else:
            if not self.engaged and now - self.since >= settings.SCROLL_HOLD:
                self.engaged = True
                self.row, self.steps, self.next_step = self.host.current_row(), 0, now
            if self.engaged and now >= self.next_step:
                self._scroll(now)

    # --- короткое нажатие ---
    def _click(self, name):
        current = self.host.current_row()
        target = current + DIRECTION[name]
        if current < 0:              # ничего не выбрано: начинаем с первой строки
            target = 0
        elif hasattr(self.host, "neighbor"):   # повтор списка и случайный порядок
            target = self.host.neighbor(current, DIRECTION[name])
        if target is None or not 0 <= target < self.host.count():
            return
        if name in WIND:
            self.peek_direction = DIRECTION[name]
            self.host.play(target, True)
        else:
            if settings.CLICK_GLOW:
                self.flash_name, self.flash_until = name, self.clock() + settings.FLASH
            self.host.play(target, False)

    # --- ход по списку ---
    def _scroll(self, now):
        count = self.host.count()
        if not count:
            return
        step = DIRECTION[self.held]
        self.row = 0 if self.row < 0 else max(0, min(count - 1, self.row + step))
        self.steps += 1
        fast = self.steps > settings.SCROLL_FAST_AFTER
        self.next_step = now + (settings.SCROLL_FAST_STEP if fast else settings.SCROLL_STEP)
        self.host.select(self.row)

    # --- промотка ---
    def _start_wind(self, began):
        player = self.host.player
        if not player.active:
            return
        item = player.track
        source = self.host.sequence.source(item)
        # место во всей композиции, даже если сейчас звучит её отрывок
        position = player.position() + item.clip - source.clip
        paused = player.paused
        if not paused:
            self.host.run(player.toggle_pause)
        self.wind = {"track": source, "position": position, "paused": paused,
                     "last": began, "direction": DIRECTION[self.held]}

    def _move(self, now):
        wind = self.wind
        passed, wind["last"] = max(0.0, now - wind["last"]), now
        position = wind["position"] + wind["direction"] * self.speed * passed
        length = wind["track"].length
        if length:
            position = min(position, max(0.0, length - 0.2))
        wind["position"] = max(0.0, position)

    def _end_wind(self):
        wind, self.wind = self.wind, None
        if not wind:
            return
        self.host.sequence.end_peek()
        self.host.run(self.host.player.play, wind["track"], wind["position"])
        if wind["paused"]:
            self.host.run(self.host.player.toggle_pause)

    @property
    def scrolling(self):
        return self.engaged and self.held not in WIND

    def change_speed(self, direction):
        """Подбор скорости на ходу (клавиши [ и ])."""
        values = (2, 3, 5, 7, 10, 15, 20, 30, 45, 60, 90, 120)
        if direction > 0:
            self.speed = float(next((v for v in values if v > self.speed), values[-1]))
        else:
            self.speed = float(next((v for v in reversed(values) if v < self.speed),
                                    values[0]))
        return self.speed

    # --- подсветка ---
    def lights(self):
        """{имя кнопки: горит ли ободок}."""
        result = dict.fromkeys(("prev", "rewind", "play", "forward", "next"), False)
        if self.wind:
            result["forward" if self.wind["direction"] > 0 else "rewind"] = True
            return result
        if self.scrolling:
            result[self.held] = True
        if self.flash_name and self.clock() < self.flash_until:
            result[self.flash_name] = True
        player, sequence = self.host.player, self.host.sequence
        if player.active:
            peeking = (sequence.peeked is not None
                       and sequence.source(player.track) is sequence.peeked)
            if peeking and settings.CLICK_GLOW:
                result["forward" if self.peek_direction > 0 else "rewind"] = True
            elif not player.paused:
                result["play"] = True
        return result
