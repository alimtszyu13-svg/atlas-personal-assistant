"""
«Открой X и пиши» (core/write_to) + диктовка в это окно — без Windows, на подставных окнах.

    python tests/test_write_to.py
"""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("ATLAS_TESTING", "1")
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from core import dictation, write_to as W  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


class FakeIO:
    """Подставной Windows: окна, активное окно, что напечатано, какие клавиши нажаты."""

    def __init__(self, windows=None, fields=()):
        self.wins = dict(windows or {})          # hwnd → заголовок
        self.fg = 0
        self.typed, self.pressed, self.urls, self.apps, self.clicked = [], [], [], [], []
        self.fields = set(fields)                # какие поля UIA «находит»
        self.t = 0.0

    def windows(self):
        return list(self.wins.items())

    def foreground(self):
        return self.fg

    def title_of(self, h):
        return self.wins.get(h, "")

    def focus(self, h):
        if h in self.wins:
            self.fg = h
            return True
        return False

    def keys(self, combo, times=1):
        self.pressed += [combo] * times

    def paste(self, text):
        self.typed.append(text)

    def _new(self, title):
        h = max(self.wins or {100: ""}) + 1
        self.wins[h] = title
        self.fg = h
        return h

    def open_url(self, url):
        self.urls.append(url)
        self._new("YouTube - Google Chrome" if "youtube" in url else "Google - Google Chrome")

    def new_note(self):
        self.apps.append("заметка")
        self._new("Заметка Atlas 2026-12-19 18-00-00 — Блокнот")
        return "Заметка Atlas 2026-12-19 18-00-00"

    def open_app(self, name):
        self.apps.append(name)
        self._new({"блокнот": "Безымянный — Блокнот", "ворд": "Документ1 - Word"}.get(name, name))
        return "ok"

    def sleep(self, s):
        self.t += s

    def now(self):
        return self.t

    def click_field(self, hwnd, name_rx, kinds=None):
        import re
        for f in self.fields:
            if re.search(name_rx, f, re.I):
                self.clicked.append(f)
                return True
        return False

    def focused_text(self):
        return "".join(self.typed)


def _go(phrase, io):
    W.set_io(io)
    plan = W.parse(phrase)
    assert plan, phrase
    return W.run(plan)


@test
def parses_the_ways_people_say_it():
    cases = {
        "открой гугл и пиши рецепт плова": ("google", "рецепт плова", False),
        "Атлас, открой гугл и пиши": ("google", "", False),
        "открой гугл. напиши как приготовить плов": ("google", "как приготовить плов", False),
        "зайди в гугл и введи погода": ("google", "погода", False),
        "в гугле напиши погода": ("google", "погода", False),
        "открой хром и вбей погода завтра": ("google", "погода завтра", False),
        "открой браузер и найди котиков": ("google", "котиков", True),
        "найди в гугле погоду в Бишкеке": ("google", "погоду в Бишкеке", True),
        "загугли курс доллара": ("google", "курс доллара", True),
        "открой ютуб и пиши лофи музыка": ("youtube", "лофи музыка", False),
        "найди на ютубе лофи": ("youtube", "лофи", True),
        "открой ютуб, видео, комментарии и пиши классное видео": ("yt_comment", "классное видео", False),
        "открой комментарии на ютубе и напиши спасибо за видео": ("yt_comment", "спасибо за видео", False),
        "открой блокнот и напиши привет как дела": ("notepad", "привет как дела", False),
        "напиши в блокноте список покупок: молоко, хлеб": ("notepad", "список покупок: молоко, хлеб", False),
        "открой ворд и пиши заявление": ("word", "заявление", False),
        "Атлас, а ну-ка, открой гугл и пиши, рецепт плова, пожалуйста.": ("google", "рецепт плова", False),
        "открой блокнот и напиши в нём список дел": ("notepad", "список дел", False),
        "открой блокнот и начни писать подготовку": ("notepad", "подготовку", False),
        "открой гугл и пиши кошки и собаки": ("google", "кошки и собаки", False),
        "open notepad and type hello world": ("notepad", "hello world", False),
    }
    for phrase, (target, text, submit) in cases.items():
        p = W.parse(phrase)
        assert p and (p["target"], p["text"], p["submit"]) == (target, text, submit), (phrase, p)


@test
def not_ours():
    for phrase in ("открой блокнот", "напиши маме привет", "открой ватсап и напиши назару привет",
                   "открой гугл", "включи музыку", "что такое гугл", "открой телеграм и напиши ане",
                   "напиши в гугл документ отчёт", "открой гугл переводчик и пиши hello", "открой хром и зайди на ютуб"):
        assert W.parse(phrase) is None, phrase


@test
def router_gives_it_to_write_to():
    from core import intent_router as R
    for phrase in ("открой гугл и пиши рецепт плова", "напиши в блокноте список покупок",
                   "открой комментарии на ютубе и пиши круто"):
        assert R.route(phrase).label == "write_to", (phrase, R.route(phrase).claims)
    assert R.route("напиши маме привет").label == "messengers"


@test
def meaning_fallback_only_for_known_places_and_users_words():
    llm = lambda *a, **k: '{"target": "google", "text": "погода в бишкеке", "search_now": false}'
    p = W.parse("будь добр, в поисковой строке гугла набери погода в бишкеке", llm=llm)
    assert p and p["target"] == "google" and p["text"] == "погода в бишкеке", p
    # модель придумала текст, которого не было во фразе — не печатаем
    bad = lambda *a, **k: '{"target": "google", "text": "что-то своё", "search_now": false}'
    assert W.parse("будь добр, в поисковой строке гугла набери погода", llm=bad) is None
    # место, которого нет в списке, — не наше
    other = lambda *a, **k: '{"target": "excel", "text": "погода", "search_now": false}'
    assert W.parse("будь добр, в поисковой строке гугла набери погода", llm=other) is None


@test
def google_type_then_send():
    io = FakeIO()
    said = _go("открой гугл и пиши рецепт плова", io)
    assert io.urls == ["https://www.google.com/"] and io.typed == ["рецепт плова"], (io.urls, io.typed)
    assert "найди" in said.lower() and dictation.active()
    assert dictation.handle("с бараниной") is None
    assert io.typed[-1] == " с бараниной"
    assert dictation.handle("отправь") == "Ищу." and io.pressed[-1] == "enter" and not dictation.active()


@test
def google_search_word_submits():
    io = FakeIO()
    _go("открой гугл и пиши погода", io)
    assert dictation.handle("найди") == "Ищу." and io.pressed[-1] == "enter"


@test
def search_now_goes_straight_to_results():
    io = FakeIO()
    said = _go("найди на ютубе лофи музыка", io)
    assert io.urls == ["https://www.youtube.com/results?search_query=%D0%BB%D0%BE%D1%84%D0%B8+%D0%BC%D1%83%D0%B7%D1%8B%D0%BA%D0%B0"]
    assert io.typed == [] and "Ищу" in said and not dictation.active()


@test
def youtube_search_box():
    io = FakeIO(fields={"Введите запрос"})
    _go("открой ютуб и пиши лофи", io)
    assert io.clicked == ["Введите запрос"] and io.typed == ["лофи"]
    io2 = FakeIO()                                  # UIA поле не нашла — горячая клавиша «/»
    _go("открой ютуб и пиши лофи", io2)
    assert "/" in io2.pressed and io2.typed == ["лофи"]


@test
def youtube_comment_flow():
    io = FakeIO(windows={7: "Крутое видео - YouTube - Google Chrome"},
                fields={"Добавьте комментарий…", "Оставить комментарий"})
    said = _go("открой комментарии на ютубе и пиши классное видео", io)
    assert io.clicked[0].startswith("Добавьте") and io.typed == ["классное видео"], (io.clicked, io.typed)
    assert "Отправь" in said
    assert dictation.handle("найди") is None        # в комментарии «найди» — просто слово
    assert io.typed[-1] == " найди"
    assert dictation.handle("отправь") == "Опубликовал комментарий."
    assert io.clicked[-1] == "Оставить комментарий"


@test
def youtube_comment_needs_open_video():
    io = FakeIO(windows={3: "YouTube - Google Chrome"})
    said = _go("открой комментарии на ютубе и пиши привет", io)
    assert "открой видео" in said.lower() and not io.typed


@test
def comment_box_scrolls_until_found():
    class Late(FakeIO):
        n = 0

        def click_field(self, hwnd, name_rx, kinds=None):
            self.n += 1
            return self.n >= 3 and super().click_field(hwnd, name_rx, kinds)
    io = Late(windows={7: "Видео - YouTube - Google Chrome"}, fields={"Add a comment…"})
    _go("открой комментарии и пиши wow", io)
    assert io.pressed.count("page down") == 2 and io.typed == ["wow"]


@test
def notepad_new_and_reuse():
    io = FakeIO()
    said = _go("открой блокнот и напиши привет как дела", io)
    assert io.apps == ["заметка"] and io.typed == ["привет как дела"] and "Блокнот" in said
    assert dictation.handle("сохрани").startswith("Сохраняю") and io.pressed[-1] == "ctrl+s"
    assert dictation.handle("отправь").startswith("Диктовка закончена")      # в документе Enter не жмём
    assert "enter" not in io.pressed
    io2 = FakeIO(windows={5: "Заметка Atlas 2026-12-18 10-00-00 — Блокнот"})
    _go("напиши в блокноте молоко", io2)
    assert io2.apps == [] and io2.fg == 5 and io2.typed == ["молоко"]


@test
def never_types_into_someone_elses_file():
    """Живая проверка 10.12 и 19.12: Блокнот открыл старые вкладки (HeapAdjuster.ini, эссе) — туда печатать нельзя."""
    io = FakeIO(windows={5: "letter_en.txt — Блокнот", 6: "HeapAdjuster.ini — Блокнот"})
    io.fg = 5
    _go("напиши в блокноте молоко", io)
    assert io.apps == ["заметка"] and io.fg not in (5, 6) and io.typed == ["молоко"]
    io = FakeIO(windows={5: "letter_en.txt — Блокнот"})
    _go("открой блокнот и напиши привет", io)
    assert io.apps == ["заметка"] and io.fg != 5


@test
def word_already_open_is_not_overwritten():
    class OldWord(FakeIO):
        def open_app(self, name):
            self.apps.append(name)
            self.fg = 7                        # Word просто вынес вперёд уже открытый документ
            return "ok"
    io = OldWord(windows={7: "Эссе.docx - Word"})
    said = _go("открой ворд и напиши привет", io)
    assert io.typed == [] and "уже открыт" in said and not dictation.active(), said


@test
def says_so_when_text_missed_the_document():
    class Lost(FakeIO):
        def focused_text(self):
            return "ОК"
    io = Lost()
    said = _go("открой блокнот и напиши привет", io)
    assert "не попал" in said, said


@test
def clear_all_and_undo():
    io = FakeIO()
    _go("открой блокнот и пиши раз два", io)
    dictation.handle("три четыре")
    assert dictation.handle("сотри всё") is None
    assert io.pressed[-len("раз два три четыре"):] == ["backspace"] * len("раз два три четыре")
    assert dictation.typed() == ""
    dictation.stop()


@test
def window_never_appeared():
    class Dead(FakeIO):
        def open_url(self, url):
            self.urls.append(url)
    io = Dead()
    said = _go("открой гугл и пиши котики", io)
    assert "не появилось" in said and io.typed == [] and not dictation.active()


@test
def retypes_when_text_missed_the_search_box():
    class Slow(FakeIO):
        n = 0

        def focused_text(self):
            self.n += 1
            return "Google" if self.n == 1 else "".join(self.typed[-1:])
    io = Slow(fields={"Найти"})
    said = _go("открой гугл и пиши котики", io)
    assert io.typed == ["котики", "котики"] and "Найти" in io.clicked and "найди" in said.lower(), (io.typed, said)


@test
def new_place_during_dictation():
    io = FakeIO()
    _go("открой блокнот и пиши список", io)
    said = dictation.handle("открой гугл и пиши погода")
    assert io.urls == ["https://www.google.com/"] and io.typed[-1] == "погода" and "поиск" in said.lower(), said
    assert dictation._s["kind"] == "search"


@test
def dictation_punctuation_and_word_erase():
    io = FakeIO()
    _go("открой блокнот и пиши привет", io)
    dictation.handle("как дела")
    dictation.handle("точка")
    dictation.handle("Всё хорошо запятая а у тебя вопросительный знак")
    assert dictation.typed() == "привет как дела. Всё хорошо, а у тебя?", dictation.typed()
    dictation.handle("Точка зрения важна")                # «точка» в начале — это слово, не знак
    assert dictation.typed().endswith(" Точка зрения важна")
    dictation.handle("сотри последнее слово")
    assert dictation.typed().endswith(" Точка зрения") and io.pressed[-1] == "backspace"
    assert dictation.handle("хватит, атлас").startswith("Диктовка закончена")


@test
def dictated_words_are_not_rewrite_commands():
    """Раунд 19.12: «он говорит по-английски» в тексте переводило всё надиктованное на английский."""
    io = FakeIO()
    _go("открой блокнот и пиши привет", io)
    asked = []
    from core import quick_llm
    old = quick_llm.ask
    quick_llm.ask = lambda *a, **k: asked.append(a) or "REWRITTEN"
    try:
        for phrase in ("он говорит по-английски", "встреча с деловым партнёром", "объясни простыми словами",
                       "сократи расходы на обед"):
            assert dictation.handle(phrase) is None, phrase
        assert asked == [] and "деловым партнёром" in dictation.typed(), dictation.typed()
        assert dictation.handle("сделай это короче") == "Переписал." and len(asked) == 1
        assert dictation.typed() == "REWRITTEN"
    finally:
        quick_llm.ask = old


@test
def polite_send():
    io = FakeIO()
    _go("открой гугл и пиши погода", io)
    assert dictation.handle("отправь пожалуйста") == "Ищу." and io.pressed[-1] == "enter"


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
        finally:
            dictation._s.update(on=False, chunks=[])
    print(f"Тестов пройдено: {ok} из {len(TESTS)}")
    sys.exit(0 if ok == len(TESTS) else 1)


if __name__ == "__main__":
    main()
