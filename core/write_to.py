"""
«Открой X и пиши» — Atlas сам открывает нужное место, ставит туда курсор и печатает. Без модели, за 1–3 с.

    «открой блокнот и пиши привет, как дела»      → новый Блокнот, текст напечатан, диктовка продолжается
    «открой гугл и пиши рецепт плова»              → google.com, текст в строке поиска; «отправь» → Enter
    «найди в гугле погоду в Бишкеке»               → то же, но поиск сразу
    «загугли курс доллара»                         → поиск сразу
    «открой ютуб и пиши лофи музыка» / «найди на ютубе …» → строка поиска YouTube
    «открой комментарии на ютубе и пиши классное видео»  → поле комментария у открытого видео; «отправь» → опубликовать
    «напиши в блокноте список покупок»             → уже открытый Блокнот (или новый)
    «открой ворд и пиши …» / любое приложение     → открыть, дождаться окна, печатать

После этого включается диктовка (core/dictation) в это окно: дальше всё сказанное печатается без имени,
«отправь» / «найди» — отправить, «сохрани» — Ctrl+S, «сотри последнее», «хватит».

Разбор: сначала правила (быстро и предсказуемо). Если правило не узнало фразу, а в ней есть и «пиши/найди»,
и известное место — быстрая модель достаёт {место, текст} по смыслу (core/quick_llm). Выполняется только
то, что есть в списке мест: модель не может придумать новое действие.
"""
import json
import os
import re
import time

# место → (как узнать в речи, как узнать окно по заголовку)
TARGETS = {
    "yt_comment": (r"коммент\w*|comments?", r"- YouTube"),
    "youtube": (r"ютуб\w*|youtube|ю туб\w*", r"YouTube"),
    "google": (r"гугл\w*|google|хром\w*|chrome|браузер\w*|browser|поисковик\w*|интернет\w*", r"Google|Chrome"),
    "notepad": (r"блокнот\w*|notepad", r"Блокнот|Notepad|Безымянный|Untitled|\.txt"),
    "word": (r"ворд\w*|word|microsoft word", r"Word|Документ|Document"),
    "wps": (r"впс\w*|wps(?: office)?|вэпээс", r"WPS|Writer|Документ"),
}
APP_NAME = {"notepad": "блокнот", "word": "ворд", "wps": "wps office"}
URL = {"google": "https://www.google.com/", "youtube": "https://www.youtube.com/"}

_TYPE = r"(?:начни|начинай|давай)\s+(?:писать|печатать|набирать)|пиши|напиши|печатай|напечатай|введи|вбей|набери|набирай|впиши|запиши|записывай|вводи|type|write"
_FIND = r"найди|поищи|ищи|искать|search|find|look up"
_VERB = rf"(?:{_TYPE}|{_FIND})"
_OPEN = r"(?:открой|запусти|зайди|перейди|включи|вруби|покажи|open|launch|go)(?:\s+(?:в|на|во|to))?"
_JOIN = r"(?:\s*[,.;—-]\s*|\s+)(?:(?:и|а|потом|затем|там|и там|и сразу|сразу|and|then)\s+)*"
_ME = r"(?:\s+(?:мне|туда|там|тут|здесь|сюда|за мной|следующее|вот это|вот что|текст|фразу|запрос))*"

_RX_OPEN = re.compile(rf"^{_OPEN}\s+(?P<tgt>.+?){_JOIN}(?P<verb>{_VERB}){_ME}(?:\s*[:,—-]?\s*(?P<text>.+))?$", re.I)
_RX_IN = re.compile(rf"^(?P<verb>{_VERB})(?:\s+(?:мне|пожалуйста))?\s+(?:в|во|на|in|on)\s+(?P<tgt>\S+(?:\s+(?:комментари\w*|comments?))?)"
                    rf"(?:\s*[:,—-]?\s*(?P<text>.+))?$", re.I)
_RX_IN2 = re.compile(rf"^(?:в|во|на|in|on)\s+(?P<tgt>\S+)\s+(?P<verb>{_VERB}){_ME}(?:\s*[:,—-]?\s*(?P<text>.+))?$", re.I)
_RX_GOOGLE = re.compile(r"^(?:за|по)гугли(?:ть)?\s+(?P<text>.+)$|^google\s+(?P<text2>.+)$", re.I)

_s = {"io": None, "llm": None}


def _norm(text: str) -> str:
    t = " ".join((text or "").split()).strip(" «»\"'“”„")
    t = re.sub(r"^(?:атлас|atlas)[,!\s]+", "", t, flags=re.I)
    t = re.sub(r"^(?:(?:а|ну|так|пожалуйста|давай|можешь|ну-ка|а ну-ка|ану-ка)[,\s]+)+", "", t, flags=re.I)
    return t.strip()


def _target(words: str):
    """«ютуб видео комментарии» → yt_comment; «гугл хром» → google. Порядок TARGETS = приоритет."""
    w = (words or "").lower()
    for key, (said, _title) in TARGETS.items():
        if re.search(rf"(?<!\w)(?:{said})(?!\w)", w):
            return key
    return None


def _clean_text(text: str) -> str:
    t = (text or "").strip(" ,.:;—-«»\"'“”„")
    t = re.sub(r"^(?:в\s+н[её]м|в\s+нее|в\s+него|туда|там|следующее)[,:\s]+", "", t, flags=re.I)
    t = re.sub(r"[,\s]+(?:пожалуйста|please)$", "", t, flags=re.I)
    return t.strip(" ,.:;—-")


def _plan(tgt: str, verb: str, text: str):
    if re.search(r"гугл\w*\s+(?:док\w*|диск\w*|переводчик\w*|карт\w*|таблиц\w*)|google\s+(?:docs?|drive|translate|maps|sheets)"
                 r"|(?:док\w*|диск\w*|переводчик\w*|карт\w*|таблиц\w*)", tgt or "", re.I):
        return None                                 # Google Документы / Диск / Переводчик — не поисковая строка
    key = _target(tgt)
    if not key:
        return None
    if key in ("google", "youtube") and not re.search(r"гугл|google|ютуб|youtube|ю туб", tgt, re.I):
        key = "google"                              # «открой браузер и пиши» — поиск в Google
    find = bool(re.fullmatch(_FIND, verb or "", re.I))
    text = _clean_text(text)
    return {"target": key, "text": text, "submit": bool(find and text and key in ("google", "youtube"))}


def parse(text: str, llm=None):
    """Фраза → {"target", "text", "submit"} или None (не наше)."""
    t = _norm(text)
    if not t or len(t) > 400:
        return None
    m = _RX_GOOGLE.match(t)
    if m:
        q = _clean_text(m.group("text") or m.group("text2"))
        return {"target": "google", "text": q, "submit": True} if q else None
    for rx in (_RX_OPEN, _RX_IN, _RX_IN2):
        m = rx.match(t)
        if m:
            tgt = m.group("tgt")
            # «открой гугл и пиши» — в tgt не должно быть второго глагола («открой ватсап, найди маму» — не наше)
            if re.match(r"\S*гугл\w*\s+(?:док|диск|переводчик|карт|таблиц)|google\s+(?:doc|drive|translate|map|sheet)",
                        f"{tgt} {m.group('text') or ''}", re.I):
                return None                         # «напиши в гугл документ …» — это не строка поиска
            plan = _plan(tgt, m.group("verb"), m.group("text") or "")
            if plan and len(tgt.split()) <= 6:
                plan["reuse"] = rx is not _RX_OPEN           # «напиши в блокноте …» — в уже открытый, если есть
                return plan
            return None
    return _by_meaning(t, llm)


_HAS_VERB = re.compile(rf"(?<!\w)(?:{_VERB})", re.I)


def _by_meaning(t: str, llm=None):
    """Правила не узнали, но есть и глагол «писать/искать», и известное место → модель достаёт части по смыслу."""
    if not _HAS_VERB.search(t) or not _target(t):
        return None
    if re.search(r"ватсап|whatsapp|телеграм|telegram|дискорд|discord|маме|папе|сообщени", t, re.I):
        return None                                 # сообщения людям — это core/messengers
    ask = llm or _s["llm"]
    if ask is None:
        if os.getenv("ATLAS_TESTING") == "1":
            return None
        from core import quick_llm
        ask = quick_llm.ask
    system = ("The user speaks to a voice assistant. Decide if they want it to open a place and type text there. "
              "Places: notepad, word, wps, google (web search box), youtube (YouTube search box), "
              "yt_comment (comment box under the YouTube video that is open). "
              'Reply ONLY with JSON: {"target": one of the places or "none", "text": exact text to type '
              '(in the user\'s words, without the command part, may be empty), "search_now": true if they asked '
              "to search/find right away}.")
    try:
        raw = ask(system, t, max_tokens=150)
        data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
    except Exception as e:
        print(f"[пиши] смысл не разобрал: {e}")
        return None
    key = str(data.get("target") or "").strip().lower()
    if key not in TARGETS:
        return None
    text = _clean_text(str(data.get("text") or ""))
    if text and text.lower() not in t.lower():      # модель не должна сочинять текст за пользователя
        return None
    return {"target": key, "text": text, "submit": bool(data.get("search_now")) and bool(text)
            and key in ("google", "youtube")}


def is_mine(text: str) -> bool:
    """Без модели — для маршрутизатора."""
    try:
        return parse(text, llm=lambda *a, **k: "{}") is not None
    except Exception:
        return False


# ---------------------------------------------------------------- окна Windows

class WinIO:
    """Настоящий Windows. В тестах подменяется (set_io)."""

    def __init__(self):
        from core import win_input
        self.w = win_input

    def foreground(self) -> int:
        return self.w.foreground()

    def title_of(self, h: int) -> str:
        return self.w.title_of(h)

    def focus(self, h: int) -> bool:
        return self.w.focus(h)

    def keys(self, combo: str, times: int = 1) -> None:
        self.w.keys(combo, times)

    def paste(self, text: str) -> None:
        self.w.paste(text)

    def windows(self) -> list:
        """Видимые окна верхнего уровня: [(hwnd, заголовок)]."""
        import ctypes
        import ctypes.wintypes as wt
        u = ctypes.windll.user32
        out = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, _l):
            if u.IsWindowVisible(h):
                t = self.w.title_of(h)
                if t.strip():
                    out.append((int(h), t))
            return True
        u.EnumWindows(cb, 0)
        return out

    def open_url(self, url: str) -> None:
        os.startfile(url)

    def open_app(self, name: str) -> str:
        if name == "блокнот":
            import subprocess
            subprocess.Popen(["notepad.exe"])
            return "ok"
        from system_control import open_app
        return open_app(name)

    def new_note(self) -> str:
        """Пустой файл «Заметка Atlas …txt» в Документы\\Atlas и открыть его в Блокноте → имя файла (для заголовка)."""
        import subprocess
        docs = os.path.join(os.path.expanduser("~"), "Documents")
        folder = os.path.join(docs if os.path.isdir(docs) else os.path.expanduser("~"), "Atlas")
        os.makedirs(folder, exist_ok=True)
        stem = time.strftime(f"{NOTE_PREFIX} %Y-%m-%d %H-%M-%S")
        path = os.path.join(folder, stem + ".txt")
        open(path, "w", encoding="utf-8").close()
        subprocess.Popen(["notepad.exe", path])
        return stem

    def focus_editor(self, h: int) -> bool:
        import uiautomation as auto
        root = auto.ControlFromHandle(h)
        if not root:
            return False
        c = auto.Control(searchFromControl=root, searchDepth=30,
                         Compare=lambda c, d: c.ControlTypeName in ("DocumentControl", "EditControl")
                         and (c.ClassName or "").startswith("RichEdit"))
        if not c.Exists(1.5, 0.2):
            c = auto.Control(searchFromControl=root, searchDepth=30,
                             Compare=lambda c, d: c.ControlTypeName == "DocumentControl")
            if not c.Exists(0.5, 0.2):
                return False
        c.SetFocus()
        return True

    def sleep(self, s: float) -> None:
        time.sleep(s)

    def now(self) -> float:
        return time.monotonic()

    # --- UI Automation: найти поле в окне браузера и встать в него
    def _find(self, hwnd: int, name_rx: str, kinds=("EditControl", "ComboBoxControl", "GroupControl", "TextControl",
                                                     "DocumentControl", "ButtonControl"), depth: int = 40):
        import uiautomation as auto
        rx = re.compile(name_rx, re.I)
        root = auto.ControlFromHandle(hwnd)
        if not root:
            return None
        c = auto.Control(searchFromControl=root, searchDepth=depth,
                         Compare=lambda c, d: c.ControlTypeName in kinds and bool(rx.search(c.Name or "")))
        return c if c.Exists(0.8, 0.2) else None

    def click_field(self, hwnd: int, name_rx: str, kinds=None) -> bool:
        try:
            c = self._find(hwnd, name_rx, kinds) if kinds else self._find(hwnd, name_rx)
            if c is None:
                return False
            try:
                c.Click(simulateMove=False, waitTime=0.2)
            except Exception:
                c.SetFocus()
            return True
        except Exception as e:
            print(f"[пиши] UIA: {e}")
            return False

    def focused_text(self) -> str:
        """Текст поля, где сейчас курсор (для проверки «правда ли напечаталось»)."""
        try:
            import uiautomation as auto
            c = auto.GetFocusedControl()
            try:
                return c.GetValuePattern().Value or ""
            except Exception:
                return c.Name or ""
        except Exception:
            return ""


def set_io(io) -> None:
    _s["io"] = io


def _io():
    if _s["io"] is None:
        _s["io"] = WinIO()
    return _s["io"]


def _find_window(io, title_rx: str, exclude=()) -> int:
    rx = re.compile(title_rx, re.I)
    for h, t in io.windows():
        if h not in exclude and rx.search(t) and not re.search(r"^Atlas", t):
            return h
    return 0


def _wait_window(io, title_rx: str, before: set, timeout: float = 8.0) -> int:
    """Ждём, пока нужное окно станет активным (или хотя бы появится) — не печатаем в пустоту."""
    rx = re.compile(title_rx, re.I)
    end = io.now() + timeout
    while io.now() < end:
        fg = io.foreground()
        if fg and rx.search(io.title_of(fg) or ""):
            return fg
        io.sleep(0.25)
    h = _find_window(io, title_rx)
    if h and io.focus(h):
        return h
    return 0


_COMMENT_BOX = r"^(?:Добавьте комментарий|Введите комментарий|Оставьте комментарий|Add a comment|Add a public comment)"
_COMMENT_BTN = r"^(?:Оставить комментарий|Комментировать|Comment)$"
_YT_SEARCH = r"^(?:Введите запрос|Поиск|Search)$"
_G_SEARCH = r"^(?:Найти|Поиск|Search)$"


def run(plan: dict) -> str:
    """Открыть место, поставить курсор, напечатать, включить диктовку в это окно. → что сказать."""
    io = _io()
    key, text = plan["target"], plan.get("text") or ""
    before = {h for h, _ in io.windows()}
    title_rx = TARGETS[key][1]
    submit = "enter"
    kind = "text"

    if key in ("google", "youtube") and plan.get("submit") and text:
        from urllib.parse import quote_plus            # искать сразу — прямая ссылка на результаты, без печати
        io.open_url(("https://www.youtube.com/results?search_query=" if key == "youtube"
                     else "https://www.google.com/search?q=") + quote_plus(text))
        return f"Ищу «{text}» {'на YouTube' if key == 'youtube' else 'в Google'}."
    if key in ("google", "youtube"):
        io.open_url(URL[key])
        h = _wait_window(io, r"YouTube" if key == "youtube" else r"^Google|Google -|Google$", before, timeout=10)
        if not h:
            return f"Открыл {'YouTube' if key == 'youtube' else 'Google'}, но окно браузера не появилось — попробуй ещё раз."
        io.sleep(1.2 if key == "youtube" else 0.6)      # страница дорисовывается
        if key == "youtube":
            if not io.click_field(h, _YT_SEARCH, kinds=("EditControl", "ComboBoxControl")):
                io.keys("/")                            # горячая клавиша YouTube: курсор в поиск
                io.sleep(0.2)
        else:
            io.click_field(h, _G_SEARCH, kinds=("EditControl", "ComboBoxControl"))   # обычно и так в поиске
        kind = "search"
    elif key == "yt_comment":
        h = _find_window(io, r".+ - YouTube")
        if not h:
            return "Сначала открой видео на YouTube, потом скажи «открой комментарии и пиши»."
        io.focus(h)
        found = False
        for _ in range(8):                              # комментарии ниже видео — листаем, пока не появится поле
            if io.click_field(h, _COMMENT_BOX):
                found = True
                break
            io.keys("page down")
            io.sleep(0.7)
        if not found:
            return ("Не нашёл поле комментария — возможно, комментарии отключены или ты не вошёл в аккаунт YouTube.")
        io.sleep(0.4)
        submit, kind = "yt_comment", "comment"
    elif key == "notepad":
        # Блокнот Windows 11 восстанавливает старые вкладки — печатать в «какой-то открытый» нельзя (там может быть
        # чужой файл или эссе). Продолжаем только свою заметку Atlas, иначе создаём новую и ждём именно её окно.
        h = _find_window(io, NOTE_RX) if plan.get("reuse") else 0
        if h and NOTE_RX_TITLE.search(io.title_of(h) or ""):
            io.focus(h)
        else:
            name = io.new_note()
            if not name:
                return "Не смог создать новую заметку в Блокноте."
            h = _wait_window(io, re.escape(name), before, timeout=12)
            if not h:
                return "Открыл Блокнот, но не дождался новой заметки — печатать не стал, чтобы не попасть в чужой файл."
            io.sleep(0.5)
        _to_editor(io, h)
        submit = "none"
    else:
        name = APP_NAME[key]
        h = _find_window(io, title_rx) if plan.get("reuse") else 0
        if h:
            io.focus(h)
        else:
            res = io.open_app(name)
            if res and re.search(r"не знаю|не найд|не удалось|не смог", str(res), re.I):
                return res
            h = _wait_window(io, title_rx, before, timeout=12)
            if not h:
                return f"Открыл {name}, но не дождался окна. Поставь курсор в документ и скажи «пиши за мной»."
            if h in before:
                # открылся уже существующий документ, а не новый — печатать в него без спроса нельзя
                return (f"{name.capitalize()} уже открыт с другим документом. Открой пустой документ, поставь туда "
                        "курсор и скажи «пиши за мной».")
            io.sleep(0.5)
        submit = "none"

    from core import dictation
    dictation.start_in(h, io.title_of(h), io=io, submit=submit, kind=kind, submit_fn=_submit_comment)
    where = {"google": "в поиск Google", "youtube": "в поиск YouTube", "yt_comment": "в комментарий",
             "notepad": "в Блокнот", "word": "в Word", "wps": "в WPS"}[key]
    if text:
        dictation.type_text(text)
        if kind == "search" and not _landed(io, text):
            # текст не попал в строку поиска (страница ещё грузилась) — встать в поле ещё раз и перепечатать
            io.sleep(0.8)
            io.click_field(h, _YT_SEARCH if key == "youtube" else _G_SEARCH, kinds=("EditControl", "ComboBoxControl"))
            dictation._s["chunks"] = []
            dictation.type_text(text)
            if not _landed(io, text):
                return (f"Открыл {'YouTube' if key == 'youtube' else 'Google'}, но не уверен, что текст попал в поиск — "
                        "посмотри на экран. Говори дальше или скажи «хватит».")
        if kind == "text" and not _landed(io, text):
            return (f"Открыл {where.replace('в ', '', 1)}, но текст, похоже, не попал в поле — посмотри на экран. "
                    "Поставь курсор в документ и скажи «пиши за мной».")
        if plan.get("submit"):
            return dictation.submit()
        if kind == "search":
            return f"Написал {where}. Скажи «найди» или «отправь» — запущу поиск, или говори дальше."
        if kind == "comment":
            return "Написал в комментарий. «Отправь» — опубликую, «хватит» — оставлю как есть."
        return f"Пишу {where}. Говори дальше, «хватит» — закончу."
    return f"Готово, курсор {where}. Говори — напечатаю. «Хватит» — закончу."


NOTE_PREFIX = "Заметка Atlas"
NOTE_RX = re.escape(NOTE_PREFIX)
NOTE_RX_TITLE = re.compile(r"^" + re.escape(NOTE_PREFIX))


def _to_editor(io, h) -> None:
    """Курсор — в текст документа, а не в кнопку/диалог (живая проверка 10.12: фокус был на «ОК»)."""
    fn = getattr(io, "focus_editor", None)
    if fn:
        try:
            fn(h)
        except Exception:
            pass


def _landed(io, text: str) -> bool:
    """Правда ли текст в поле с курсором. Поле не читается (пусто) — не спорим, считаем, что попал."""
    try:
        got = io.focused_text() or ""
    except Exception:
        return True
    return not got.strip() or text.strip().lower()[:30] in got.lower()


def _submit_comment(io, hwnd) -> bool:
    """Комментарий YouTube: кнопка «Оставить комментарий»; не нашлась — Ctrl+Enter."""
    if io.click_field(hwnd, _COMMENT_BTN, kinds=("ButtonControl",)):
        return True
    io.keys("ctrl+enter")
    return True
