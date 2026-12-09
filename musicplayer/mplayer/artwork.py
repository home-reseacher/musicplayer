"""Поиск сканов дисков, обложек и афиш рядом с музыкой. Без зависимости от Qt."""
import os
import re

EXTENSIONS = {"jpg", "jpeg", "png", "gif", "bmp", "webp", "tif", "tiff"}
FOLDERS = re.compile(r"^(scans?\b.*|scans?|covers?|arts?|artworks?|booklet|images?|img|photos?|"
                     r"posters?|сканы?|обложк[аи]|афиш[аи]|буклет|фото)$", re.IGNORECASE)
DISC = re.compile(r"^(cd|disc|disk|dvd|диск)[\s._-]*\d+\b", re.IGNORECASE)
# порядок показа: сначала лицевая сторона и афиши, потом остальное
ORDER = ((3, ("back", "rear", "inlay", "tray", "зад")),
         (0, ("front", "cover", "folder", "облож", "лицев")),
         (1, ("poster", "афиш")),
         (4, ("booklet", "буклет", "page")),
         (5, ("disc", "disk", "label", "диск")))
LIMIT = 100


def natural(text):
    return [(0, int(part), "") if part.isdigit() else (1, 0, part)
            for part in re.split(r"(\d+)", text.casefold()) if part]


def rank(path):
    name = os.path.splitext(os.path.basename(path))[0].casefold()
    for value, words in ORDER:
        if any(word in name for word in words):
            return value
    return 2


def _is_picture(name):
    lower = name.casefold()
    stem, _, ext = lower.rpartition(".")
    # миниатюры проигрывателей Windows и скрытые файлы не показываются
    return (ext in EXTENSIONS and not lower.startswith(".") and "thumb" not in stem
            and not (stem.startswith("albumart") and "small" in stem))


def _scan(folder, depth):
    """Картинки папки и её подпапок с обложками (внутри них - любые подпапки)."""
    try:
        with os.scandir(folder) as found:
            entries = list(found)
    except OSError:
        return []
    result, inner = [], []
    for entry in entries:
        try:
            if entry.is_file() and _is_picture(entry.name):
                result.append(entry.path)
            elif entry.is_dir() and depth < 2 and (depth or FOLDERS.match(entry.name)):
                inner.append(entry.path)
        except OSError:
            continue
    result.sort(key=lambda p: (rank(p), natural(os.path.basename(p))))
    for path in sorted(inner, key=lambda p: natural(os.path.basename(p))):
        result += _scan(path, depth + 1)
    return result


def folder_of(path):
    """Папка альбома для дорожки; "" для привода и несуществующих путей."""
    if os.path.isdir(path):
        return os.path.abspath(path)
    if os.path.isfile(path):
        return os.path.dirname(os.path.abspath(path))
    return ""


def find(folder):
    """Сначала изображения альбома, а если их нет - папки исполнителя (уровнем выше)."""
    if not folder:
        return []
    result = _scan(folder, 0)
    parent = os.path.dirname(folder)
    # домашняя папка и корень не просматриваются: там посторонние картинки
    usable = parent not in (folder, os.path.dirname(parent), os.path.expanduser("~"))
    disc = DISC.match(os.path.basename(folder))      # CD1, Disc 2: альбом уровнем выше
    if usable and (disc or not result):
        result += _scan(parent, 0)
        if disc and not result:
            above = os.path.dirname(parent)
            if above not in (parent, os.path.dirname(above), os.path.expanduser("~")):
                result = _scan(above, 0)
    return list(dict.fromkeys(result))[:LIMIT]
