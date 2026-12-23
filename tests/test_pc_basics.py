"""
Управление ПК без модели: громкость, яркость, вкладки, правка, папки, сайты, карты (core/pc_basics) и
нормализация «открою / откроет / ватсап, открой» в fast_commands. Фразы — из настоящих логов октября–ноября.

    python tests/test_pc_basics.py
"""
import os
import sys
import traceback
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("ATLAS_TESTING", "1")
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

CALLS = []


class Rec(types.ModuleType):
    """Подставной модуль: любой вызов записывается и «удаётся»."""

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)

        def f(*a, **k):
            CALLS.append((self.__name__, n, a))
            return f"ok {n}"
        return f


_saved = {}
for _m in ("system_control", "system_advanced", "media_control", "deep_links", "browser_agent", "network_utils",
           "voice", "skills.fun", "file_search"):
    _saved[_m] = sys.modules.get(_m)
    sys.modules[_m] = Rec(_m)
sys.modules["system_control"].spotify_is_playing = lambda: False
sys.modules["system_advanced"].get_brightness = lambda: "Brightness is 40 percent."
sys.modules["browser_agent"]._browser_alive = lambda: False
sys.modules["voice"].get_response_language = lambda: "ru"
sys.modules["skills.fun"].game_active = lambda: False
sys.modules["file_search"]._ORD = {"первый": 1, "второй": 2}

import fast_commands as F  # noqa: E402
from core import pc_basics as P  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


class FakeWin:
    def __init__(self, top=(5, "Google - Google Chrome"), wins=None):
        self.top = top
        self.wins = wins or [(5, "Google - Google Chrome"), (6, "Безымянный — Блокнот")]
        self.pressed, self.started, self.focused = [], [], []

    def top_window(self):
        return self.top

    def windows(self):
        return self.wins

    def focus(self, h):
        self.focused.append(h)
        return True

    def keys(self, combo, times=1):
        self.pressed.append(combo)

    def startfile(self, p):
        self.started.append(p)

    def layout(self):
        return getattr(self, "lay", "ru")

    def newest(self, folder):
        return os.path.join(folder, "отчёт.pdf")


def _run(phrase):
    CALLS.clear()
    r = F.try_fast_command(phrase)
    return r[1] if isinstance(r, tuple) else r


@test
def volume_from_logs():
    cases = {
        "Atlas, убавь громкость.": ("volume_down", (10,)),
        "Atlas, убавь еще на 20 единиц.": ("volume_down", (20,)),
        "Повысить на 20.": ("volume_up", (20,)),
        "прибавь звук на 10": ("volume_up", (10,)),          # раньше ставило громкость НА 10
        "убавь громкость на 20": ("volume_down", (20,)),     # раньше ставило громкость НА 20
        "громкость на максимум": ("set_volume", (100,)),
        "громкость 40": ("set_volume", (40,)),
        "Atlas Bive громкость в Spotify на 50%.": ("spotify_volume", ("set", 50)),
    }
    for phrase, (fn, args) in cases.items():
        assert _run(phrase), phrase
        assert CALLS and CALLS[-1][1:] == (fn, args), (phrase, CALLS)


@test
def english_and_out_of_range():
    """Раунд 19.12: Atlas двуязычный, но английская громкость/настройки/корзина уходили к модели или в open_app."""
    io = FakeWin()
    P.set_io(io)
    cases = {
        "turn the volume down by 10": ("volume_down", (10,)),
        "turn up the volume": ("volume_up", (10,)),
        "volume up by 20": ("volume_up", (20,)),
        "громкость минус 10": ("volume_down", (10,)),      # не «громкость −10»
        "громкость на минус пять": ("volume_down", (5,)),
        "громкость 150": ("set_volume", (100,)),
        "яркость на 150": ("set_brightness", (100,)),
        "search youtube for lofi music": ("open_youtube", ("lofi music",)),
        "play lofi on youtube": ("open_youtube", ("lofi",)),
    }
    for phrase, (fn, args) in cases.items():
        assert _run(phrase), phrase
        assert CALLS and CALLS[-1][1:] == (fn, args), (phrase, CALLS)
    _run("open the recycle bin")
    assert io.started[-1] == "shell:RecycleBinFolder"
    _run("open bluetooth settings")
    assert io.started[-1] == "ms-settings:bluetooth"
    _run("open settings")
    assert io.started[-1] == "ms-settings:"
    _run("open chrome and go to youtube")
    assert CALLS[-1][1:] == ("open_url", ("https://www.youtube.com",)), CALLS


@test
def brightness():
    P.set_io(FakeWin())
    _run("сделай ярче")
    assert CALLS[-1][1:] == ("set_brightness", (60,)), CALLS
    _run("сделай темнее")
    assert CALLS[-1][1:] == ("set_brightness", (20,)), CALLS


@test
def stt_variants_of_open():
    for phrase in ("Открою диспетчер задачи.", "Атлас откроет WhatsApp.", "Ватсап, открой, ватсап, открой.",
                   "ватсап открой", "откройте калькулятор"):
        assert _run(phrase), phrase
        assert CALLS[-1][1] == "open_app", (phrase, CALLS)
    assert CALLS[-1][2] == ("калькулятор",)


@test
def tabs_go_to_the_right_window():
    io = FakeWin()
    P.set_io(io)
    assert "Новая вкладка" in _run("Атлас, открой новую вкладку в блокноте, нажми на плюсик сверху.")
    assert io.focused[-1] == 6 and io.pressed[-1] == "ctrl+t"
    _run("открой новую вкладку")
    assert io.focused[-1] == 5 and io.pressed[-1] == "ctrl+t"
    _run("закрой вкладку")
    assert io.pressed[-1] == "ctrl+w"
    _run("обнови страницу")
    assert io.pressed[-1] == "f5"
    io2 = FakeWin(top=(9, "Документ1 - Word"))           # вкладка без уточнения, а сверху Word — всё равно в браузер
    P.set_io(io2)
    _run("открой новую вкладку")
    assert io2.focused[-1] == 5


@test
def editing_keys_into_top_window():
    io = FakeWin(top=(6, "Безымянный — Блокнот"))
    P.set_io(io)
    for phrase, combo in (("скопируй", "ctrl+c"), ("вставь", "ctrl+v"), ("выдели всё", "ctrl+a"),
                          ("сохрани", "ctrl+s"), ("отмени последнее действие", "ctrl+z")):
        assert _run(phrase), phrase
        assert io.pressed[-1] == combo and io.focused[-1] == 6, (phrase, io.pressed)


@test
def close_all_windows_only_minimizes():
    io = FakeWin()
    P.set_io(io)
    said = _run("закрой все окна")
    assert io.pressed == ["windows+d"] and "не стану" in said and not any(c[1] == "close_app" for c in CALLS)


@test
def folders_settings_bin():
    io = FakeWin()
    P.set_io(io)
    _run("открой загрузки")
    assert io.started[-1].endswith("Downloads")
    _run("открой папку документы")
    assert io.started[-1].endswith("Documents")
    _run("открой корзину")
    assert io.started[-1] == "shell:RecycleBinFolder"
    _run("открой настройки звука")
    assert io.started[-1] == "ms-settings:sound"
    assert _run("открой музыку") is None or io.started[-1] != os.path.join(os.path.expanduser("~"), "Music")


@test
def sites_maps_youtube():
    P.set_io(FakeWin())
    _run("Atlas, открой мне карту Парижа в гугле.")
    assert CALLS[-1][1:] == ("open_deep_link", ("maps", "парижа")), CALLS
    _run("покажи на карте Бишкек")
    assert CALLS[-1][1:] == ("open_deep_link", ("maps", "бишкек"))
    _run("открой гугл")
    assert CALLS[-1][1:] == ("open_url", ("https://www.google.com",))
    _run("открой википедию")
    assert CALLS[-1][1:] == ("open_url", ("https://ru.wikipedia.org",))
    _run("найди в википедии Эйнштейн")
    assert CALLS[-1][1:] == ("open_deep_link", ("wikipedia", "эйнштейн"))
    _run("включи lofi на ютубе")
    assert CALLS[-1][1:] == ("open_youtube", ("lofi",))
    _run("открой гугл хром")                             # это приложение, а не сайт
    assert CALLS[-1][1:] == ("open_app", ("хром",))


@test
def system():
    P.set_io(FakeWin())
    _run("проверь скорость интернета")
    assert CALLS[-1][1] == "check_internet_speed"
    _run("заблокируй компьютер")
    assert CALLS[-1][1] == "lock_screen"


@test
def not_ours():
    P.set_io(FakeWin())
    for phrase in ("назад", "отмени", "что ты сделал для того чтобы включить игровой режим",
                   "открой мне папку со всеми моими письмами", "выключи компьютер через час"):
        assert P.handle(phrase.lower()) is None, phrase


@test
def game_mode_with_mne():
    from core import game_mode
    assert game_mode.intent("Включи мне игровой режим.") == "on"
    assert game_mode.intent("Что ты сделал для того, чтобы включить игровой режим?") is None


@test
def numbers_in_words_and_questions():
    for phrase, call in (("громкость пятьдесят", ("set_volume", (50,))),
                         ("громкость на тридцать процентов", ("set_volume", (30,))),
                         ("убавь на десять", ("volume_down", (10,))),
                         ("сделай громкость семьдесят пять", ("set_volume", (75,))),
                         ("намного тише", ("volume_down", (30,))),
                         ("какая сейчас громкость?", ("get_volume", ())),
                         ("яркость сорок", ("set_brightness", (40,)))):
        assert _run(phrase), phrase
        assert CALLS[-1][1:] == call, (phrase, CALLS)


@test
def close_site_closes_tab_not_browser():
    io = FakeWin(wins=[(5, "Google - Google Chrome"), (8, "Лофи музыка - YouTube - Google Chrome")])
    P.set_io(io)
    said = _run("закрой ютуб")
    assert io.focused[-1] == 8 and io.pressed[-1] == "ctrl+w" and "YouTube" in said
    assert not any(c[1] == "close_app" for c in CALLS)
    io2 = FakeWin()
    P.set_io(io2)
    said = _run("закрой вкладку с ютубом")
    assert "не вижу" in said.lower() and not io2.pressed
    _run("закрой блокнот без сохранения")
    assert CALLS[-1][1:] == ("close_app", ("блокнот",))


@test
def layout_switch_only_when_needed():
    io = FakeWin()
    io.lay = "en"
    P.set_io(io)
    assert "и так" in _run("переключись на английский") and not io.pressed
    assert _run("переключись на русский") and io.pressed == ["windows+space"]


@test
def drives_last_download_english_compound():
    io = FakeWin()
    P.set_io(io)
    _run("открой диск D")
    assert io.started[-1] == "D:\\"
    _run("открой проводник на диске д")
    assert io.started[-1] == "D:\\"
    said = _run("открой последнюю загрузку")
    assert io.started[-1].endswith("отчёт.pdf") and "отчёт.pdf" in said
    _run("open downloads")
    assert io.started[-1].endswith("Downloads")
    for phrase, combo in (("new tab", "ctrl+t"), ("close tab", "ctrl+w")):
        _run(phrase)
        assert io.pressed[-1] == combo, phrase
    _run("open google")
    assert CALLS[-1][1:] == ("open_url", ("https://www.google.com",))
    _run("открой хром и зайди на ютуб")                  # раньше искало на YouTube «хром и зайди»
    assert CALLS[-1][1:] == ("open_url", ("https://www.youtube.com",)), CALLS
    _run("открой браузер и перейди на github.com")
    assert CALLS[-1][1:] == ("open_url", ("https://github.com",))
    _run("сделай снимок экрана")
    assert CALLS[-1][1] == "take_screenshot"


@test
def keys_do_not_depend_on_layout():
    from core.win_input import vk_codes
    assert vk_codes("ctrl+v") == [0x11, 0x56] and vk_codes("ctrl+shift+t") == [0x11, 0x10, 0x54]
    assert vk_codes("windows+d") == [0x5B, 0x44] and vk_codes("page down") == [0x22] and vk_codes("f5") == [0x74]
    assert vk_codes("ctrl+=") == [0x11, 0xBB] and vk_codes("ctrl+-") == [0x11, 0xBD]
    assert vk_codes("play/pause media") is None          # медиа-клавиши — по-старому, через keyboard


def main():
    ok = 0
    for fn in TESTS:
        try:
            fn()
            ok += 1
            print(f"  ✓ {fn.__name__}")
        except Exception:
            print(f"  ✗ {fn.__name__}")
            traceback.print_exc()
    P.set_io(None)
    print(f"Тестов пройдено: {ok} из {len(TESTS)}")
    sys.exit(0 if ok == len(TESTS) else 1)


if __name__ == "__main__":
    main()
