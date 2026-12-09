"""Сведение многоканального звука в стерео и обработка для наушников (без Qt).
Настройки - в settings.py: DOWNMIX и HEADPHONES."""
from . import settings


def downmix(channels):
    """Звено цепочки для записей больше чем с двумя каналами; "" - обычное сведение ffmpeg."""
    if channels <= 2:
        return ""
    if settings.DOWNMIX == "voice":          # центр громче, тыловые тише
        return "aresample=ocl=stereo:center_mix_level=1.0:surround_mix_level=0.35"
    return ""


def headphones(rate):
    """Звенья после основной цепочки: кроссфид или расширение образа (earwax)."""
    mode = settings.HEADPHONES
    if mode == "crossfeed":
        return ["crossfeed"]
    if mode == "earwax":         # фильтр рассчитан только на 44,1 кГц
        return ["aresample=44100", "earwax", f"aresample={int(rate)}"]
    return []


def hrir_graph(channels, chain, rate):
    """Режим "hrir": виртуальные колонки через фильтр headphone. Возвращает строку для
    -filter_complex (выход [out]) или None, если набор откликов не задан или не читается.
    Стерео (и моно) - две колонки по +-HRIR_FRONT градусов, больше двух каналов - 5.1.
    chain - обычная цепочка фильтров (ORC и другие): для стерео она стоит до колонок,
    для многоканальных - после (она рассчитана на стерео)."""
    from . import hrir
    if settings.HEADPHONES != "hrir" or not settings.HRIR_DIR:
        return None
    layout = "stereo" if channels <= 2 else "5.1"
    try:
        path, order = hrir.build(settings.HRIR_DIR, settings.HRIR_DISTANCE,
                                 settings.HRIR_ELEVATION, settings.HRIR_EARS,
                                 settings.HRIR_FRONT, settings.HRIR_REAR, layout)
    except (OSError, ValueError, IndexError, LookupError):
        return None
    first = {1: "pan=stereo|c0=c0|c1=c0", 2: ""}.get(channels, "aformat=channel_layouts=5.1")
    before = [first] + ([chain] if channels <= 2 and chain else [])
    before.append("aresample=48000")
    quoted = path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    after = [f"aresample={int(rate)}"] + ([chain] if channels > 2 and chain else [])
    return (f"[0:a]{','.join(x for x in before if x)}[a];amovie='{quoted}'[h];"
            f"[a][h]headphone=map={order}:hrir=multich:gain={settings.HRIR_GAIN}[b];"
            f"[b]{','.join(after)}[out]")
