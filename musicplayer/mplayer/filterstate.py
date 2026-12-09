"""Состояние пяти кнопок фильтров (без Qt, чтобы можно было проверить тестами).

У кнопки четыре вида:
  off     - выключен
  green   - включён, параметры по умолчанию
  yellow  - включён с изменёнными параметрами
  red     - режим эксперта, фильтр выбран: открыто окно ручек

Обычный режим:   off -> green -> (yellow, если параметры менялись) -> off.
Режим эксперта:  off -> green; green/yellow -> red (выбран);
                 red -> yellow, если параметры менялись, иначе off.
Нажатие на другую кнопку в режиме эксперта снимает выбор с прежнего фильтра
(он становится жёлтым или зелёным) и выбирает новый."""
from . import effects


class FilterState:
    def __init__(self):
        self.on = set()
        self.custom = set()      # у этих фильтров действуют изменённые параметры
        self.selected = None     # только в режиме эксперта
        self.expert = False
        self.loud = False        # выравнивание громкости: переключается только в режиме эксперта
        self.loud_mode = effects.LOUD_DEFAULT      # позиция переключателя 1..4
        self.params = {c: effects.clean(c) for c in effects.ORDER}

    # --- вид ---
    def modified(self, code):
        return self.params[code] != effects.clean(code)

    def look(self, code):
        if code not in self.on:
            return "off"
        if self.expert and code == self.selected:
            return "red"
        return "yellow" if code in self.custom else "green"

    def look_loud(self):
        """off - выключено; red - выбрано (режим эксперта, открыт переключатель);
        orange - включено, но не выбрано."""
        if not self.loud:
            return "off"
        return "red" if self.expert and self.selected == "RG" else "orange"

    def press_loud(self):
        """Только в режиме эксперта: выкл -> выбрано; включено -> выбрано;
        выбрано -> выкл. True - состояние изменилось."""
        if not self.expert:
            return False
        if self.selected == "RG":
            self.selected = None
            self.loud = False
            return True
        if self.selected:
            self._release(self.selected)
        self.selected = "RG"
        self.loud = True
        return True

    def set_loud_mode(self, mode):
        self.loud_mode = effects.clean_loud(mode)

    def applied(self):
        """(включённые коды, параметры, выравнивание громкости) для движка."""
        params = {c: (self.params[c] if c in self.custom else effects.clean(c))
                  for c in effects.ORDER}
        return sorted(self.on), params, (self.loud_mode if self.loud else 0)

    # --- действия ---
    def _release(self, code):
        """Фильтр перестаёт быть выбранным: жёлтый, если параметры менялись."""
        if self.modified(code):
            self.custom.add(code)
        else:
            self.custom.discard(code)

    def _select(self, code):
        previous = self.selected
        if previous and previous != code:
            self._release(previous)
        self.selected = code
        if self.modified(code):
            self.custom.add(code)
        else:
            self.custom.discard(code)

    def _off(self, code):
        self.on.discard(code)
        self.custom.discard(code)
        if self.selected == code:
            self.selected = None

    def press(self, code):
        if self.selected == "RG":
            self.selected = None
        if self.expert:
            if code not in self.on:
                if self.selected:
                    self._release(self.selected)
                    self.selected = None
                self.on.add(code)
                self.custom.discard(code)
            elif code != self.selected:
                self._select(code)
            else:
                self.selected = None
                if self.modified(code):
                    self.custom.add(code)
                else:
                    self._off(code)
        elif code not in self.on:
            self.on.add(code)
            self.custom.discard(code)
        elif code not in self.custom and self.modified(code):
            self.custom.add(code)
        else:
            self._off(code)

    def set_expert(self, value):
        self.expert = bool(value)
        if not self.expert and self.selected:
            if self.selected != "RG":
                self._release(self.selected)
            self.selected = None

    def knob(self, code, key, value):
        """Ручка повёрнута: параметры действуют сразу."""
        self.params[code][key] = value
        if code in self.on:
            self.custom.add(code)

    # --- сохранение ---
    def dump(self):
        return {"loud": self.loud, "loud_mode": self.loud_mode, "on": sorted(self.on), "custom": sorted(self.custom), "expert": self.expert,
                "selected": self.selected, "params": self.params}

    def load(self, data):
        data = data if isinstance(data, dict) else {}
        raw = data.get("params") if isinstance(data.get("params"), dict) else {}
        self.params = {c: effects.clean(c, raw.get(c)) for c in effects.ORDER}
        self.on = {c for c in data.get("on", []) if c in effects.EFFECTS}
        self.custom = {c for c in data.get("custom", []) if c in self.on and self.modified(c)}
        self.expert = bool(data.get("expert", False))
        self.loud = bool(data.get("loud", False))
        self.loud_mode = effects.clean_loud(data.get("loud_mode"))
        selected = data.get("selected")
        self.selected = selected if self.expert and (
            selected in self.on or (selected == "RG" and self.loud)) else None
        if self.selected and self.selected != "RG" and self.modified(self.selected):
            self.custom.add(self.selected)
