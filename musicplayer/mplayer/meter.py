"""Измерение уровня сигнала для стрелочных индикаторов (без Qt).

Уровень берётся из потока, который идёт на выход, ДО регулятора выходной громкости.
Поток разбит на короткие блоки (BLOCK секунд): для каждого - среднеквадратичное (RMS)
и пиковое значение по левому и правому каналам, 1.0 = полная шкала.

VU  - классический индикатор: показывает среднее, стрелка набирает 99% за ~300 мс;
      0 VU = VU_REFERENCE дБFS (RMS, settings.py), шкала -20 ... +3 VU, отклонение стрелки - по напряжению.
PPM - квазипиковый: быстрая атака, медленный спад; шкала -40 ... 0 дБFS."""
import math
import sys
from array import array

from . import settings

BLOCK = 0.01                  # длина блока измерения, с
FULL = {"s16le": 32768.0, "s32le": 2147483648.0, "f32le": 1.0}
TYPES = {"s16le": "h", "s32le": "i", "f32le": "f"}
VU_REF = settings.VU_REFERENCE   # 0 VU в дБ от полной шкалы (RMS)
VU_RANGE = (-20.0, 3.0)
PPM_RANGE = (-40.0, 0.0)
PPM_RED = -6.0                # красная зона PPM начинается с этого уровня
PPM_FALL = 11.8               # дБ/с (DIN: 20 дБ за 1,7 с)
VU_TAU = 0.065                # постоянная времени: 99% за 4,6*tau = 300 мс
SILENCE = 1e-6


def analyse(data, sample, rate, block=BLOCK):
    """data - стерео, чередующиеся отсчёты. Список (кадров в блоке, (rmsL, rmsR, pkL, pkR))."""
    unit = array(TYPES[sample]).itemsize * 2
    values = array(TYPES[sample], data[:len(data) // unit * unit])
    if sys.byteorder == "big":
        values.byteswap()
    scale = 1.0 / FULL[sample]
    size = max(1, int(rate * block))
    frames = len(values) // 2
    result = []
    for start in range(0, frames, size):
        end = min(frames, start + size)
        stride = max(1, (end - start) // 96)
        row = []
        peaks = []
        for channel in (0, 1):
            part = values[2 * start + channel:2 * end:2]
            sampled = part[::stride]
            mean = sum(x * x for x in sampled) / len(sampled)
            row.append(math.sqrt(mean) * scale)
            peaks.append(max(max(part), -min(part)) * scale)
        result.append((end - start, (row[0], row[1], peaks[0], peaks[1])))
    return result


def to_db(amplitude):
    return 20.0 * math.log10(max(amplitude, SILENCE))


def vu_fraction(db_fs):
    """Положение стрелки VU 0..1 по уровню в дБFS (отклонение пропорционально напряжению)."""
    vu = db_fs - VU_REF
    top = 10 ** (VU_RANGE[1] / 20)
    return max(0.0, min(1.0, 10 ** (vu / 20) / top))


def ppm_fraction(db_fs):
    low, high = PPM_RANGE
    return max(0.0, min(1.0, (db_fs - low) / (high - low)))


def ticks(mode):
    """Деления шкалы: (положение 0..1, подпись или "", в красной зоне, длинное)."""
    result = []
    if mode == "ppm":
        for db in range(-40, 1, 2):
            result.append((ppm_fraction(db), str(db) if db % 10 == 0 or db in (-6, 0) else "",
                           db >= PPM_RED, db % 10 == 0 or db in (-6, 0)))
        return result
    for vu in (-20, -10, -7, -5, -3, -2, -1, 0, 1, 2, 3):
        result.append((vu_fraction(vu + VU_REF), str(vu) if vu in (-20, -10, -7, -5, -3, 0, 3) else "",
                       vu >= 0, True))
    return result


class Ballistics:
    """Стрелка одного канала. step(блок, секунды) -> положение 0..1."""

    def __init__(self, mode="vu"):
        self.mode = "ppm" if mode == "ppm" else "vu"
        self.amplitude = 0.0           # VU: сглаженная амплитуда
        self.db = PPM_RANGE[0]         # PPM: уровень в дБ

    def reset(self):
        self.amplitude, self.db = 0.0, PPM_RANGE[0]

    def step(self, rms, peak, dt):
        if self.mode == "ppm":
            level = to_db(peak)
            self.db = max(level, self.db - PPM_FALL * dt)
            return ppm_fraction(self.db)
        k = 1.0 - math.exp(-dt / VU_TAU)
        self.amplitude += (rms - self.amplitude) * k
        return vu_fraction(to_db(self.amplitude))
