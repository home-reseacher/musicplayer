"""Параметры, которые подбираются опытным путём. Меняйте значения здесь.
Parameters tuned by experiment. Change the values here."""

# Скорость промотки: сколько секунд записи проходит за 1 секунду удержания кнопки.
# Подбор на ходу: клавиши [ и ] или запуск  allplayer --wind 20
# Wind speed: how many seconds of the recording pass per second of holding the button.
# Tune on the fly: the [ and ] keys or run  allplayer --wind 20
WIND_SPEED = 10.0

# "Промотать": удержание дольше этого - промотка, с
# "Wind": holding longer than this winds the track, s
WIND_HOLD = 3.0
# "Назад"/"Вперёд": удержание дольше этого - ход по списку, с
# "Back"/"Forward": holding longer than this moves along the list, s
SCROLL_HOLD = 2.0
# Пауза между шагами по списку, с / Pause between steps along the list, s
SCROLL_STEP = 0.4
# После стольких шагов список идёт быстрее / After this many steps the list moves faster
SCROLL_FAST_AFTER = 5
# Пауза между быстрыми шагами, с / Pause between fast steps, s
SCROLL_FAST_STEP = 0.12
# Подсветка после короткого нажатия "Назад"/"Вперёд", с
# Highlight after a short press of "Back"/"Forward", s
FLASH = 0.6
# Подсвечивать ободок при коротком нажатии (вспышка "Назад"/"Вперёд", показ отрывков у
# "Промотать"). False - ободок горит только при удержании: 2 с ("Назад"/"Вперёд") и 3 с ("Промотать").
# Light the rim on a short press (flash of "Back"/"Forward", fragments preview of "Wind").
# False - the rim lights only while holding: 2 s ("Back"/"Forward") and 3 s ("Wind").
CLICK_GLOW = False

# Смена сканов и афиш, с / Change of disc scans and posters, s
SLIDE_SECONDS = 10

# При следующем запуске "Играть" продолжает с того места, где закрыли программу.
# False - всегда с начала выбранной строки.
# On the next launch "Play" continues from where the program was closed.
# False - always from the start of the selected row.
RESUME = True

# Ширина окна обложек/афиш и окна с числом строк в списке, пиксели.
# Остальную ширину делят список и окно сведений о фрагменте.
# Width of the covers/posters window and of the row-count window, pixels.
# The rest of the width is shared by the list and the fragment information window.
ART_WIDTH = 540
STATUS_WIDTH = 396

# Индикаторы уровня (до регулятора громкости):
# "vu" - классический, показывает среднее (инерция около 300 мс);
# "ppm" - пиковый: быстрая атака, медленный спад.
# Level meters (before the volume control):
# "vu" - classic, shows the average (about 300 ms inertia);
# "ppm" - peak: fast attack, slow decay.
METER = "vu"

# Подсказка с полным путём файла в списке: через сколько секунд покоя курсора на строке.
# Tooltip with the full file path in the list: after how many seconds the cursor rests on a row.
HOVER_SECONDS = 3.0

# Выборочное проигрывание включено, но ни одна часть не выбрана: дорожка играет целиком сразу,
# а переключатель гаснет через столько секунд (чтобы было видно, что произошло).
# Selective playback is on but no part is ticked: the track plays whole at once,
# and the switch turns itself off after this many seconds (so the change is noticeable).
NOPARTS_SECONDS = 3.0

# Частота обновления индикаторов уровня, кадров в секунду (звук при этом учитывается весь);
# в неактивном или свёрнутом окне индикаторы не перерисовываются.
# Level meter refresh rate in frames per second (all audio is still accounted for);
# an inactive or minimised window does not redraw the meters.
METER_FPS = 30

# Вид индикаторов уровня: "led" - светодиодные столбики (зелёные, красные при зашкаливании,
# с задержкой пика), "needle" - стрелочные.
# Meter style: "led" - LED bars (green, red on overload, with peak hold), "needle" - needles.
METER_STYLE = "led"

# Калибровка VU: какому уровню RMS (в дБ от полной шкалы) соответствует 0 VU.
# -18 - вещательный стандарт для динамичного материала; у современных записей, записанных
# громко, средний уровень около -14...-10, поэтому по умолчанию -14 (стрелка у нуля,
# красное - только на самых громких местах). Меньшее число - стрелка выше.
# VU calibration: which RMS level (dB below full scale) is 0 VU.
# -18 is the broadcast standard for dynamic material; loud modern recordings average
# about -14...-10, so the default is -14 (needle near zero, red only on the loudest
# passages). A smaller number puts the needle higher.
VU_REFERENCE = -10.0

# Многоканальные записи на стерео и наушники (действует при следующем запуске дорожки).
# Multichannel recordings on stereo and headphones (applies when the next track starts).
#
# DOWNMIX: "standard" - обычное сведение ffmpeg; "voice" - центр громче, тыловые тише
#          (разборчивее голос в фильмах и концертных записях). Стерео и моно не затрагиваются.
# DOWNMIX: "standard" - usual ffmpeg downmix; "voice" - louder centre, quieter rear
#          (clearer speech in films and concert recordings). Stereo and mono are unaffected.
DOWNMIX = "standard"
# HEADPHONES: "" - выключено; "crossfeed" - частичное смешение каналов, как в наушниках
#          высокого класса (снимает «звук в голове» у стерео-записей); "earwax" - расширение
#          стереообраза; "hrir" - виртуальные колонки (см. ниже). Только для наушников;
#          на колонках не включайте.
# HEADPHONES: "" - off; "crossfeed" - partial channel mixing as in high-end headphones
#          (removes the "sound inside the head" of stereo recordings); "earwax" - wider
#          stereo image; "hrir" - virtual speakers (see below). Headphones only;
#          do not enable on loudspeakers.
HEADPHONES = "hrir"

# HEADPHONES = "hrir": виртуальные колонки по набору откликов головы (HRIR).
# HRIR_DIR - каталог с файлами вида *_distcm_300_el_0_az_30.wav (берите безэховый anechoic).
# Стерео играет как две колонки на +-HRIR_FRONT градусов, записи с несколькими каналами -
# как 5.1 (тыловые - +-HRIR_REAR).
# HEADPHONES = "hrir": virtual speakers from a head-related impulse response (HRIR) set.
# HRIR_DIR - folder with files like *_distcm_300_el_0_az_30.wav (use the anechoic one).
# Stereo plays as two speakers at +-HRIR_FRONT degrees, multichannel recordings as 5.1
# (rear speakers at +-HRIR_REAR).
HRIR_DIR = "hrir/anechoic"
# Расстояние (см) и высота (градусы) в именах файлов / Distance (cm) and elevation (degrees) in file names
HRIR_DISTANCE = 300
HRIR_ELEVATION = 0
# Номера каналов (с нуля) в файле: левое и правое ухо; в базе Ольденбурга это первые
# два канала (остальные шесть - заушные микрофоны слуховых аппаратов).
# Channel numbers (from zero) in the file: left and right ear; in the Oldenburg database
# these are the first two channels (the other six are behind-the-ear hearing-aid microphones).
HRIR_EARS = (0, 1)
# Углы фронтальных и тыловых колонок, градусы / Angles of front and rear speakers, degrees
HRIR_FRONT = 30
HRIR_REAR = 110
# Усиление, дБ: набор откликов заметно тише исходного сигнала
# Gain, dB: the response set is much quieter than the source signal
HRIR_GAIN = 9

# Как часто Python передаёт процессор между потоками, секунд (по умолчанию в Python 0.005).
# Меньше - интерфейс отзывчивее, когда фоновые потоки заняты вычислениями.
# How often Python switches between threads, in seconds (Python's default is 0.005).
# Lower - the interface stays more responsive while background threads compute.
SWITCH_INTERVAL = 0.001

# Размер окна полного вида, пикселей (ширина, высота). Если экран меньше, при самом первом запуске
# включается свёрнутый вид (кнопка в верхнем ряду); дальше его переключают только вручную.
# Size of the full-view window, pixels (width, height). If the screen is smaller, the collapsed
# view is switched on at the very first start (button in the top row); after that, manually only.
FULL_SIZE = (1650, 860)

# Масштаб интерфейса, вручную: 1.0 - 100%, 0.85 - 85% и так далее. Для маленьких экранов
# (ноутбуки 1366x768) подойдёт 0.85. Действует при запуске.
# Interface scale, manual: 1.0 is 100%, 0.85 is 85%, and so on. 0.85 suits small screens
# (1366x768 laptops). Takes effect at start.
UI_SCALE = 1.0

# Шторка окна ручек (режим эксперта): время открывания, миллисекунд; 0 - без анимации.
# The shutter of the knob window (expert mode): opening time in milliseconds; 0 - no animation.
SHUTTER_MS = 350

# Барабан окна ручек: время смены содержимого (предупреждение / ручки), миллисекунд; 0 - без анимации.
# The knob-window drum: time of the content change (warning / knobs) in milliseconds; 0 - none.
DRUM_MS = 450
