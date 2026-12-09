"""Фильтры обработки звука: цепочки ffmpeg и регулируемые параметры (режим эксперта).
Здесь нет зависимости от Qt. Цепочки взяты как есть; в них заменены значения только
у двух-трёх самых заметных параметров каждого фильтра (диапазон +/-50% от обычного)."""
import re
from dataclasses import dataclass

TAIL = "mix=1:channels=all:normalize=false:transform=di:precision=auto:blocksize=0"
Q = "width_type=q:width={w}:poles=2:" + TAIL          # highpass, lowpass, treble, bass
EQ = "width_type=q:width={w}:gain={g}:" + TAIL          # equalizer
FFT = ("afftdn=noise_reduction={nr}:nr={nr}:noise_floor=-50:nf={nf}:noise_type=white:"
       "nt={nt}:residual_floor=-38:rf=-38:track_noise=false:tn=false:track_residual=false:"
       "tr=false:output_mode=output:om=output:adaptivity=0.5:ad=0.5:floor_offset=1:fo=1:"
       "noise_link=min:nl=min:band_multiplier=1.25:bm=1.25:sample_noise=none:sn=none:"
       "gain_smooth=0:gs=0")


def hp(f):
    return f"highpass=frequency={f}:" + Q.format(w="0.707")


def lp(f):
    return f"lowpass=frequency={f}:" + Q.format(w="0.707")


def eq(f, w, g):
    return f"equalizer=frequency={f}:" + EQ.format(w=w, g=g)


def treble(f, g):
    return f"treble=frequency={f}:width_type=q:width=0.5:gain={g}:poles=2:" + TAIL


def comp(thr, ratio, attack, release, makeup):
    return (f"acompressor=level_in=1:mode=downward:threshold={thr}dB:ratio={ratio}:"
            f"attack={attack}:release={release}:makeup={makeup}:knee=2.82843:link=average:"
            "detection=rms:level_sc=1:mix=1")


def limiter(limit):
    return (f"alimiter=level_in=1:level_out=1:limit={limit}:attack=5:release=50:asc=false:"
            "asc_level=0.5:level=true:latency=false")


def fft(nr, nf, nt="white"):
    return FFT.format(nr=nr, nf=nf, nt=nt)


@dataclass(frozen=True)
class Param:
    key: str
    label: str            # ключ перевода p.<...>
    default: float
    low: float
    high: float
    unit: str = ""
    decimals: int = 1


@dataclass(frozen=True)
class Effect:
    code: str             # ORC, VCS, ...
    name: str
    params: tuple
    build: object         # функция(значения) -> список звеньев цепочки

    def defaults(self):
        return {p.key: p.default for p in self.params}


def _orc(v):
    return [hp(45), lp(v["lp"]), eq(180, 1.5, -2.8), eq(3500, 1.6, -2.2),
            eq(6000, 1.8, -1.8), treble(9000, -1.5), fft(v["nr"], -35),
            comp(v["thr"], 2.4, 18, 140, 2)]


def _vcs(v):
    return [hp(35), lp(v["lp"]), eq(2500, 1.8, -2.5), eq(4500, 1.6, -2.0),
            treble(7000, v["tre"]), fft(v["nr"], -38, "w"), comp(-20, 2.2, 8, 90, 1.5)]


def _cr(v):
    return [hp(50), f"bass=frequency=120:width_type=q:width=0.8:gain=-2.5:poles=2:{TAIL}",
            eq(300, 1.4, -1.8), eq(2800, 1.3, v["mid"]), treble(6500, v["tre"]), lp(13500),
            fft(v["nr"], -36), comp(-19, 2.6, 12, 110, 2.2)]


def _nrs(v):
    return [hp(55), lp(v["lp"]), eq(200, 1.5, -3.0), eq(4000, 1.7, -2.5),
            fft(v["nr"], -32, "w"),
            f"anlmdn=strength={v['nlm']}:patch=0.002:research=0.01:output=o:smooth=11",
            comp(-18, 3.0, 10, 100, 2.5), limiter(0.95)]


def _mp3(v):
    return [hp(40), lp(v["lp"]), eq(2500, 1.8, v["body"]), eq(5000, 1.6, -1.8),
            treble(9000, -1.5), fft(v["nr"], -40), comp(-21, 2.3, 20, 150, 1.8),
            limiter(0.96)]


NR = lambda d: Param("nr", "p.nr", d, d / 2, d * 1.5, "dB")      # noqa: E731


EFFECTS = {e.code: e for e in (
    Effect("ORC", "Old Recording Cleaner",
           (NR(12), Param("lp", "p.lp", 14500, 7250, 21750, "Hz", 0),
            Param("thr", "p.thr", -21, -31.5, -10.5, "dB")), _orc),
    Effect("VCS", "Vinyl Crackles Softener",
           (NR(8), Param("lp", "p.lp", 16000, 8000, 24000, "Hz", 0),
            Param("tre", "p.tre", -2.8, -4.2, -1.4, "dB")), _vcs),
    Effect("CR", "Cassette Restoration",
           (NR(10), Param("tre", "p.tre", 4.0, 2.0, 6.0, "dB"),
            Param("mid", "p.mid", 2.8, 1.4, 4.2, "dB")), _cr),
    Effect("NRS", "Noisy Recording Salvage",
           (NR(18), Param("nlm", "p.nlm", 3.0, 1.5, 4.5, ""),
            Param("lp", "p.lp", 13000, 6500, 19500, "Hz", 0)), _nrs),
    Effect("MP3AS", "MP3 Artifact Softener",
           (NR(7), Param("lp", "p.lp", 15500, 7750, 23250, "Hz", 0),
            Param("body", "p.body", -2.2, -3.3, -1.1, "dB")), _mp3),
)}
ORDER = tuple(EFFECTS)           # порядок включения в цепочку: всегда этот


def clean(code, values=None):
    """Значения параметров фильтра: недостающие - по умолчанию, лишние отброшены,
    выход за диапазон +/-50% исправляется."""
    effect = EFFECTS[code]
    result = effect.defaults()
    for p in effect.params:
        try:
            value = float((values or {}).get(p.key, p.default))
        except (TypeError, ValueError):
            continue
        if value == value:                      # не NaN
            result[p.key] = max(p.low, min(p.high, value))
    return result


def number(value):
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


# Выравнивание громкости: четыре позиции переключателя (короткие имена - по стандартам)
LOUD_MODES = (
    ("R128", "loudnorm=I=-16:LRA=11:TP=-1.5"),                      # EBU R128, всю запись
    ("DAN", "dynaudnorm=f=120:g=13:p=0.85:m=8:r=0.4:b=1"),           # динамический, компромисс
    ("DAN-L", "dynaudnorm=f=180:g=9:p=0.8:m=6:r=0.5:b=1"),           # динамический, бережный
    ("CMP+DAN", "acompressor=threshold=-22dB:ratio=2.5:attack=50:release=300:makeup=4,"
                "dynaudnorm=f=150:g=9:p=0.82:m=5:r=0.45"),           # компрессор + динамический
)
LOUD_DEFAULT = 2
LOUDNESS = LOUD_MODES[0][1]


def clean_loud(mode):
    try:
        mode = int(mode)
    except (TypeError, ValueError):
        return LOUD_DEFAULT
    return mode if 1 <= mode <= len(LOUD_MODES) else LOUD_DEFAULT


def build(active, params=None, rate=44100, loud=0):
    """Строка для -af: фильтры из active в порядке ORDER. Частоты ограничены
    0,45 частоты дискретизации (выше предела Найквиста ffmpeg отказывает).
    loud - 0 (выключено) или позиция переключателя 1..4 (True = R128)."""
    params = params or {}
    stages = []
    for code in ORDER:
        if code in active:
            values = {k: number(v) for k, v in clean(code, params.get(code)).items()}
            stages += EFFECTS[code].build(values)
    chain = ",".join(stages)
    limit = rate * 0.45
    chain = re.sub(r"frequency=([0-9.]+)",
                   lambda m: "frequency=" + number(min(float(m.group(1)), limit)), chain)
    if loud:       # последним
        mode = clean_loud(loud) if loud is not True else 1
        tail = [LOUD_MODES[mode - 1][1]]
        if mode == 1:        # loudnorm работает на 192 кГц, частота возвращается
            tail.append(f"aresample={int(rate)}")
        chain = ",".join(x for x in [chain] + tail if x)
    return chain
