"""
Базовое управление компьютером без модели — то, что раньше уходило в модель и ждало 2–4 с (логи октября–ноября):

    громкость:  «убавь громкость», «прибавь звук на 20», «громкость на максимум», «Atlas Bive громкость в Spotify на 50%»
    яркость:    «сделай ярче», «темнее», «яркость на максимум»
    окна:       «покажи рабочий стол», «переключись на хром»
    вкладки:    «открой новую вкладку (в хроме / в блокноте)», «закрой вкладку», «обнови страницу», «назад»
    правка:     «скопируй», «вставь», «выдели всё», «сохрани», «отмени последнее действие»
    папки:      «открой загрузки / документы / рабочий стол / папку изображения»
    сайты:      «открой карту Парижа», «покажи на карте Бишкек», «открой сайт википедия», «найди в википедии Эйнштейн»
    YouTube:    «включи lofi на ютубе»
    система:    «заблокируй компьютер», «проверь скорость интернета»

handle(t) → строка-результат или None (не наше). t — уже нормализованная фраза из fast_commands.
Клавиши уходят в окно, которое было активным до Atlas (верхнее окно, не Atlas), а не в интерфейс Atlas.
"""
import os
import re

_s = {"io": None}


class _Win:
    """Окна и клавиши Windows. В тестах подменяется через set_io."""

    def top_window(self):
        """Самое верхнее обычное окно, кроме Atlas: [hwnd, заголовок] или (0, "")."""
        import ctypes
        import ctypes.wintypes as wt
        from core import win_input
        u = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, _l):
            if u.IsWindowVisible(h) and not u.IsIconic(h):
                t = win_input.title_of(h)
                if t.strip() and t not in ("Program Manager",) and not win_input.is_atlas(h):
                    found.append((int(h), t))
                    return False
            return True
        u.EnumWindows(cb, 0)
        return found[0] if found else (0, "")

    def windows(self):
        import ctypes
        import ctypes.wintypes as wt
        from core import win_input
        u = ctypes.windll.user32
        out = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, _l):
            if u.IsWindowVisible(h):
                t = win_input.title_of(h)
                if t.strip() and not win_input.is_atlas(h):
                    out.append((int(h), t))
            return True
        u.EnumWindows(cb, 0)
        return out

    def focus(self, h):
        from core import win_input
        return win_input.focus(h)

    def keys(self, combo, times=1):
        from core import win_input
        win_input.keys(combo, times)

    def startfile(self, path):
        os.startfile(path)

    def layout(self) -> str:
        """Раскладка активного окна: "en" / "ru" / ""."""
        import ctypes
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        lid = u.GetKeyboardLayout(u.GetWindowThreadProcessId(h, None)) & 0xFFFF
        return {0x409: "en", 0x809: "en", 0x419: "ru"}.get(lid, "")

    def newest(self, folder: str) -> str:
        files = [os.path.join(folder, f) for f in os.listdir(folder) if not f.endswith((".crdownload", ".part", ".tmp"))]
        files = [f for f in files if os.path.isfile(f)]
        return max(files, key=os.path.getmtime) if files else ""


def set_io(io) -> None:
    _s["io"] = io


def _io():
    if _s["io"] is None:
        _s["io"] = _Win()
    return _s["io"]


# ---------------------------------------------------------------- числа словами («громкость пятьдесят»)

_UNITS = {"ноль": 0, "один": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5, "шесть": 6, "семь": 7,
          "восемь": 8, "девять": 9, "десять": 10, "одиннадцать": 11, "двенадцать": 12, "пятнадцать": 15, "двадцать": 20,
          "тридцать": 30, "сорок": 40, "пятьдесят": 50, "шестьдесят": 60, "семьдесят": 70, "восемьдесят": 80,
          "девяносто": 90, "сто": 100, "сотню": 100, "сотня": 100, "половину": 50, "половина": 50,
          "ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
          "ninety": 90, "hundred": 100, "five": 5}


def _num_words(t: str) -> str:
    """«семьдесят пять» → «75». Только для громкости/яркости — в тексты сообщений не лезем."""
    words = t.split()
    out, acc = [], None
    for w in words + [""]:
        v = _UNITS.get(w)
        if v is not None and (acc is None or (acc >= 20 and acc % 10 == 0 and v < 10)):
            acc = v if acc is None else acc + v
            continue
        if acc is not None:
            out.append(str(acc))
            acc = None
        if w:
            out.append(w)
    return " ".join(out)


# ---------------------------------------------------------------- громкость и яркость

_N = r"(?P<n>\d{1,3})"
_DOWN = r"(?:убавь|уменьши|понизь|снизь|опусти|сбавь|сделай меньше|понизить|убавить|уменьшить|lower|decrease|turn down)"
_UP = r"(?:прибавь|увеличь|повысь|подними|добавь|сделай больше|повысить|прибавить|увеличить|raise|increase|turn up)"
_VOL = r"(?:громкость|звук|громкости|звука|volume|sound)"
_MORE = r"(?:\s+(?:ещё|еще|чуть|немного|чуть-чуть))*"
_BY = rf"(?:\s+(?:на|by)\s+{_N}\s*(?:%|процент\w*|единиц\w*|пункт\w*|делени\w*)?)?"


def _volume(t: str):
    import system_advanced as A
    t = _num_words(t)
    if re.fullmatch(rf"(?:какая|сколько)\s+(?:сейчас\s+)?{_VOL}(?:\s+сейчас)?|{_VOL}\s+какая(?:\s+сейчас)?|"
                    r"на сколько (?:сейчас )?громко|what(?:'s| is) the volume", t):
        return A.get_volume()
    m = re.fullmatch(rf"(?:сделай\s+)?(?:намного|гораздо|сильно|сильнее|куда)\s+(?P<d>тише|громче)", t)
    if m:
        return A.volume_down(30) if m.group("d") == "тише" else A.volume_up(30)
    m = re.fullmatch(rf"(?:(?:поставь|сделай|установи|выставь)\s+)?{_VOL}\s+(?:на\s+)?(?:минус|minus)\s+{_N}\s*(?:%|процент\w*)?", t)
    if m:                                             # «громкость минус 10» — тише на 10, а не «громкость −10»
        return A.volume_down(int(m.group("n")))
    m = re.fullmatch(rf"(?:(?:поставь|сделай|установи|выставь)\s+)?{_VOL}\s+(?:на\s+)?{_N}\s*(?:%|процент\w*)?", t)
    if m:
        n = int(m.group("n"))
        if n > 100:
            A.set_volume(100)
            return "Громкость бывает от 0 до 100 — поставил максимум, 100."
        return A.set_volume(n)
    m = re.fullmatch(rf"(?:turn|put)\s+(?:the\s+)?(?:volume|sound|it)\s+(?P<d>up|down)(?:\s+(?:a\s+(?:bit|little)|more))?"
                     rf"(?:\s+by\s+{_N}\s*(?:%|percent)?)?|volume\s+(?P<d2>up|down)(?:\s+by\s+(?P<n2>\d{{1,3}}))?"
                     rf"|(?:make it|a bit)\s+(?P<d3>louder|quieter)", t)
    if m:
        d = m.group("d") or m.group("d2") or ("up" if m.group("d3") == "louder" else "down")
        n = int(m.group("n") or m.group("n2") or 10)
        return A.volume_up(n) if d == "up" else A.volume_down(n)
    if re.fullmatch(r"(?:set\s+(?:the\s+)?volume\s+to\s+)?(?:max(?:imum)?\s+volume|full volume)|(?:turn|set)\s+(?:the\s+)?"
                    r"volume\s+(?:all the way\s+)?(?:up\s+)?to\s+(?:max(?:imum)?|100)", t):
        return A.set_volume(100)
    m = re.fullmatch(rf"{_DOWN}{_MORE}(?:\s+(?:мне\s+|the\s+)?{_VOL})?{_MORE}{_BY}", t)
    if m and (re.search(_VOL, t) or m.group("n")):
        return A.volume_down(int(m.group("n") or 10))
    m = re.fullmatch(rf"{_UP}{_MORE}(?:\s+(?:мне\s+|the\s+)?{_VOL})?{_MORE}{_BY}", t)
    if m and (re.search(_VOL, t) or m.group("n")):
        return A.volume_up(int(m.group("n") or 10))
    if re.fullmatch(rf"(?:(?:поставь|сделай|выкрути)\s+)?{_VOL}\s+(?:на\s+)?(?:максимум|максимальн\w*|полную|100%?)"
                    rf"|(?:выкрути|сделай)\s+(?:звук|громкость)\s+на\s+полную", t):
        return A.set_volume(100)
    if re.fullmatch(rf"(?:(?:поставь|сделай)\s+)?{_VOL}\s+(?:на\s+)?(?:минимум|минимальн\w*)", t):
        return A.set_volume(10)
    # «Atlas Bive громкость в Spotify на 50%» — лишнее слово распознавания в начале
    m = re.search(rf"(?:^|\s){_VOL}\s+(?:в|на|у)\s+(?:spotify|спотифа[йеяю])\s+(?:на\s+)?{_N}\s*(?:%|процент\w*)?$", t)
    if m:
        from system_control import spotify_volume
        return spotify_volume("set", int(m.group("n")))
    return None


def _brightness(t: str):
    import system_advanced as A
    t = _num_words(t)
    m = re.fullmatch(r"(?:(?:поставь|сделай|установи)\s+)?яркость\s+(?:экрана\s+)?(?:на\s+)?(?P<n>\d{1,3})\s*(?:%|процент\w*)?", t)
    if m:
        n = int(m.group("n"))
        if n > 100:                                   # «яркость на 150» — раньше уходило в систему как 150 %
            A.set_brightness(100)
            return "Яркость бывает от 0 до 100 — поставил максимум, 100."
        return A.set_brightness(n)
    up = re.fullmatch(r"(?:сделай\s+)?(?:экран\s+)?(?:по)?ярче(?:\s+экран)?|прибавь яркость|увеличь яркость|brighter", t)
    down = re.fullmatch(r"(?:сделай\s+)?(?:экран\s+)?(?:по)?темнее(?:\s+экран)?|убавь яркость|уменьши яркость|dimmer|darker", t)
    if up or down:
        try:
            cur = int(re.search(r"\d+", A.get_brightness() or "").group(0))
        except Exception:
            cur = 50
        return A.set_brightness(max(5, min(100, cur + (20 if up else -20))))
    if re.fullmatch(r"(?:поставь\s+)?яркость\s+(?:на\s+)?(?:максимум|полную|100%?)", t):
        return A.set_brightness(100)
    if re.fullmatch(r"(?:поставь\s+)?яркость\s+(?:на\s+)?минимум", t):
        return A.set_brightness(10)
    return None


# ---------------------------------------------------------------- окна, вкладки, правка

_BROWSERS = r"Chrome|Edge|Firefox|Opera|Яндекс|Yandex|Brave"
_APP_TITLE = {"хром": r"Chrome", "браузер": _BROWSERS, "браузере": _BROWSERS, "хроме": r"Chrome", "гугле": r"Chrome",
              "блокнот": r"Блокнот|Notepad", "блокноте": r"Блокнот|Notepad", "эдже": r"Edge", "edge": r"Edge",
              "ворд": r"Word", "ворде": r"Word", "проводник": r"Проводник|Explorer", "проводнике": r"Проводник|Explorer",
              "телеграм": r"Telegram", "ватсап": r"WhatsApp", "whatsapp": r"WhatsApp", "дискорд": r"Discord",
              "спотифай": r"Spotify", "spotify": r"Spotify", "vs code": r"Visual Studio Code", "вс код": r"Visual Studio Code"}


def _window(name: str = ""):
    """Окно по имени программы («хром», «блокноте») или верхнее окно. → (hwnd, заголовок)."""
    io = _io()
    if name:
        rx = _APP_TITLE.get(name.strip().lower()) or re.escape(name.strip())
        for h, title in io.windows():
            if re.search(rx, title, re.I):
                return h, title
        return 0, ""
    return io.top_window()


def _press(combo: str, where: str = "", what: str = ""):
    h, title = _window(where)
    if not h:
        return f"Не вижу окна «{where}»." if where else "Не вижу окна, куда нажать."
    _io().focus(h)
    _io().keys(combo)
    return f"{what} — «{title[:50]}»." if what else f"Нажал {combo} в «{title[:50]}»."


_IN = r"(?:\s+(?:в|во)\s+(?P<app>[\wё ]+?))?"
_HOTKEYS = (
    (rf"(?:открой|создай|сделай|добавь)\s+(?:мне\s+)?новую\s+вкладку{_IN}(?:[,\s]+нажми на плюсик(?:\s+сверху)?)?", "ctrl+t",
     "Новая вкладка"),
    (rf"(?:новая вкладка){_IN}", "ctrl+t", "Новая вкладка"),
    (rf"закрой\s+(?:эту\s+|текущую\s+)?вкладку{_IN}", "ctrl+w", "Закрыл вкладку"),
    (rf"(?:верни|открой\s+снова|восстанови)\s+(?:закрытую\s+)?вкладку{_IN}", "ctrl+shift+t", "Вернул вкладку"),
    (rf"(?:обнови|перезагрузи)\s+(?:эту\s+)?страницу{_IN}", "f5", "Обновил страницу"),
    (rf"(?:следующая|переключи на следующую)\s+вкладк[ауи]{_IN}", "ctrl+tab", "Следующая вкладка"),
    (rf"(?:предыдущая|прошлая)\s+вкладк[ауи]{_IN}", "ctrl+shift+tab", "Предыдущая вкладка"),
    (r"(?:вернись\s+)?назад\s+(?:на\s+)?(?:страниц[уе]|в браузере)|(?:на\s+)?предыдущую страницу|go back", "alt+left",
     "Назад"),
    (r"скопируй(?:\s+(?:это|текст|выделенное))?|copy(?: that)?", "ctrl+c", "Скопировал"),
    (r"вставь(?:\s+(?:это|текст|из буфера))?|paste(?: it)?", "ctrl+v", "Вставил"),
    (r"выдели\s+вс[её](?:\s+текст)?|select all", "ctrl+a", "Выделил всё"),
    (r"сохрани(?:\s+(?:файл|документ|изменения|это))?|save(?: it| the file)?", "ctrl+s", "Сохраняю"),
    (r"отмени\s+(?:последнее\s+)?(?:действие|изменение)|ctrl\s*z|undo(?: that)?", "ctrl+z", "Отменил"),
    (r"верни\s+(?:отмен[её]нное|обратно)|повтори\s+действие|redo", "ctrl+y", "Вернул"),
    (r"найди на странице|поиск на странице", "ctrl+f", "Поиск на странице"),
    (r"new tab|open (?:a )?new tab", "ctrl+t", "Новая вкладка"),
    (r"close (?:the |this )?tab", "ctrl+w", "Закрыл вкладку"),
    (r"(?:reopen|restore) (?:the )?(?:closed )?tab", "ctrl+shift+t", "Вернул вкладку"),
    (r"refresh(?: the page)?|reload(?: the page)?", "f5", "Обновил страницу"),
    (r"(?:сделай\s+)?(?:покрупнее|крупнее|увеличь масштаб|приблизь)", "ctrl+=", "Крупнее"),
    (r"(?:сделай\s+)?(?:помельче|мельче|уменьши масштаб|отдали)", "ctrl+-", "Мельче"),
)


def _hotkey(t: str):
    for rx, combo, what in _HOTKEYS:
        m = re.fullmatch(rx, t)
        if m:
            app = (m.groupdict().get("app") or "").strip()
            if combo.startswith("ctrl+") and combo in ("ctrl+t", "ctrl+w", "ctrl+shift+t", "ctrl+tab", "ctrl+shift+tab") \
                    and not app:
                h, title = _io().top_window()
                if not re.search(_BROWSERS + r"|Блокнот|Notepad|Проводник|Explorer|Visual Studio Code", title or "", re.I):
                    app = "браузер"                     # вкладки — по умолчанию в браузере
            return _press(combo, app, what)
    return None


_SITE_TITLE = {r"ютуб\w*|youtube|ютюб\w*": ("YouTube", "YouTube"), r"вк|вконтакте": (r"VK|ВКонтакте", "ВКонтакте"),
               r"инстаграм\w*|instagram": ("Instagram", "Instagram"), r"википеди\w*|wikipedia": ("Википедия|Wikipedia", "Википедию"),
               r"твич\w*|twitch": ("Twitch", "Twitch"), r"почт\w*|gmail|гмейл": ("Gmail|Почта|Входящие|Inbox", "почту"),
               r"тикток\w*|tiktok": ("TikTok", "TikTok"), r"чатгпт|chatgpt": ("ChatGPT", "ChatGPT")}


def _close_site(t: str):
    """«закрой ютуб» — закрыть вкладку, а не весь Chrome со всеми вкладками."""
    m = re.fullmatch(r"(?:закрой|close)\s+(?:вкладку\s+(?:с|со)\s+|вкладку\s+)?(?P<s>[\wё]+)(?:\s+вкладку)?", t)
    if not m:
        return None
    for said, (title_rx, name) in _SITE_TITLE.items():
        if re.fullmatch(said, m.group("s")):
            for h, title in _io().windows():
                if re.search(title_rx, title, re.I) and re.search(_BROWSERS, title, re.I):
                    _io().focus(h)
                    _io().keys("ctrl+w")
                    return f"Закрыл вкладку {name}."
            return f"Не вижу открытой вкладки {name} — если она в фоне, переключись на неё, и я закрою."
    return None


def _windows(t: str):
    r = _close_site(t)
    if r:
        return r
    m = re.fullmatch(r"закрой\s+(?P<a>.+?)\s+без\s+сохранени\w*", t)
    if m:
        from system_control import close_app
        return close_app(m.group("a"))
    if re.fullmatch(r"(?:переключи(?:сь)?|смени|поменяй)\s+(?:на\s+)?(?P<l>английск\w*|русск\w*|язык|раскладку)"
                    r"(?:\s+(?:язык|раскладку))?|switch (?:to )?(?:english|russian|layout)", t):
        want = "en" if re.search(r"англ|english", t) else "ru" if re.search(r"русск|russian", t) else ""
        io = _io()
        h, _title = io.top_window()
        if h:
            io.focus(h)
        cur = getattr(io, "layout", lambda: "")()
        if want and cur == want:
            return "Раскладка и так " + ("английская." if want == "en" else "русская.")
        io.keys("windows+space")
        return "Переключил раскладку." if not want else ("Английская раскладка." if want == "en" else "Русская раскладка.")
    if re.fullmatch(r"закрой\s+вс[её](?:\s+окна)?|закрой\s+все\s+(?:программы|приложения)", t):
        _io().keys("windows+d")
        return "Свернул все окна. Закрывать всё сразу не стану — вдруг там что-то не сохранено."
    if re.fullmatch(r"(?:покажи|открой)\s+рабочий\s+стол|сверни\s+вс[её](?:\s+окна)?|show (?:the )?desktop", t):
        _io().keys("windows+d")
        return "Рабочий стол."
    m = re.fullmatch(r"(?:переключись|перейди|переключи(?:сь)?)\s+(?:на|в)\s+(?:окно\s+)?(?P<app>.+)|switch to (?P<app2>.+)", t)
    if m:
        name = (m.group("app") or m.group("app2") or "").strip()
        h, title = _window(name)
        if not h:
            return None                                  # не нашли — пусть разбирается дальше (может, это вкладка)
        _io().focus(h)
        return f"Переключился на «{title[:60]}»."
    return None


# ---------------------------------------------------------------- папки и сайты

_FOLDERS = {
    "загрузки": "Downloads", "загрузок": "Downloads", "скачанное": "Downloads", "downloads": "Downloads",
    "документы": "Documents", "документов": "Documents", "мои документы": "Documents", "documents": "Documents",
    "рабочий стол": "Desktop", "рабочего стола": "Desktop", "desktop": "Desktop",
    "изображения": "Pictures", "картинки": "Pictures", "фото": "Pictures", "pictures": "Pictures",
    "музыка": "Music", "музыку": "Music", "видео": "Videos",
}
_SITES = {
    "википедия": "https://ru.wikipedia.org", "википедию": "https://ru.wikipedia.org", "wikipedia": "https://wikipedia.org",
    "вк": "https://vk.com", "вконтакте": "https://vk.com", "инстаграм": "https://instagram.com",
    "instagram": "https://instagram.com", "гитхаб": "https://github.com", "github": "https://github.com",
    "чатгпт": "https://chatgpt.com", "chatgpt": "https://chatgpt.com", "клод": "https://claude.ai", "claude": "https://claude.ai",
    "почту": "https://mail.google.com", "почта": "https://mail.google.com", "gmail": "https://mail.google.com",
    "гугл диск": "https://drive.google.com", "google диск": "https://drive.google.com",
    "переводчик": "https://translate.google.com", "гугл переводчик": "https://translate.google.com",
    "гугл": "https://www.google.com", "google": "https://www.google.com", "гугле": "https://www.google.com",
    "ютуб": "https://www.youtube.com", "youtube": "https://www.youtube.com", "ютюб": "https://www.youtube.com",
    "кинопоиск": "https://www.kinopoisk.ru", "твич": "https://twitch.tv", "twitch": "https://twitch.tv",
    "нетфликс": "https://netflix.com", "netflix": "https://netflix.com", "тикток": "https://tiktok.com",
}


_SETTINGS = {
    "звука": "ms-settings:sound", "звук": "ms-settings:sound", "bluetooth": "ms-settings:bluetooth",
    "блютуз": "ms-settings:bluetooth", "блютуза": "ms-settings:bluetooth", "wi-fi": "ms-settings:network-wifi",
    "вайфай": "ms-settings:network-wifi", "wifi": "ms-settings:network-wifi", "сети": "ms-settings:network",
    "интернета": "ms-settings:network", "экрана": "ms-settings:display", "дисплея": "ms-settings:display",
    "обновлений": "ms-settings:windowsupdate", "обновления": "ms-settings:windowsupdate",
    "батареи": "ms-settings:batterysaver", "питания": "ms-settings:powersleep", "приложений": "ms-settings:appsfeatures",
    "мыши": "ms-settings:mousetouchpad", "языка": "ms-settings:regionlanguage", "клавиатуры": "ms-settings:typing",
    "персонализации": "ms-settings:personalization", "обоев": "ms-settings:personalization-background",
    "микрофона": "ms-settings:privacy-microphone", "уведомлений": "ms-settings:notifications",
}


def _places(t: str):
    m = re.fullmatch(r"(?:открой|покажи)\s+(?:мне\s+)?(?:проводник\s+(?:на\s+)?)?диск(?:е)?\s+(?P<d>[a-zа-яё])", t)
    if m:
        d = {"д": "D", "с": "C", "ц": "C", "е": "E", "ф": "F", "г": "G", "де": "D"}.get(m.group("d"), m.group("d").upper())
        if re.fullmatch(r"[A-Z]", d):
            _io().startfile(f"{d}:\\")
            return f"Открыл диск {d}."
    if re.fullmatch(r"(?:открой|покажи)\s+(?:мне\s+)?(?:последн\w+\s+(?:загрузк\w+|скачанн\w+(?:\s+файл)?|загруженн\w+ файл)"
                    r"|то,? что я (?:только что )?скачал)|open (?:the )?last download", t):
        folder = os.path.join(os.path.expanduser("~"), "Downloads")
        f = _io().newest(folder)
        if not f:
            return "В загрузках пусто."
        _io().startfile(f)
        return f"Открыл «{os.path.basename(f)}»."
    m = re.fullmatch(r"open (?:the |my )?(?P<f>downloads|documents|desktop|pictures)(?: folder)?", t)
    if m:
        _io().startfile(os.path.join(os.path.expanduser("~"), m.group("f").capitalize()))
        return f"Открыл папку {m.group('f')}."
    if re.fullmatch(r"(?:открой|покажи)\s+(?:мне\s+)?корзину|open (?:the )?(?:recycle bin|trash|bin)", t):
        _io().startfile("shell:RecycleBinFolder")
        return "Открыл корзину."
    m = re.fullmatch(r"open (?:the )?(?:windows )?(?P<what>bluetooth|wi-?fi|sound|display|network|update|battery|mouse|"
                     r"keyboard|notification|language|microphone)?\s*settings", t)
    if m:
        en = {"wi-fi": "wifi", "update": "обновлений", "battery": "батареи", "mouse": "мыши", "keyboard": "клавиатуры",
              "notification": "уведомлений", "language": "языка", "microphone": "микрофона", "display": "экрана",
              "network": "сети", "sound": "звука"}
        what = m.group("what")
        _io().startfile(_SETTINGS.get(en.get(what, what), "ms-settings:") if what else "ms-settings:")
        return f"Opened {what + ' ' if what else ''}settings."
    m = re.fullmatch(r"(?:открой|покажи)\s+(?:мне\s+)?(?:настройки|параметры)(?:\s+(?P<what>[\w-]+))?", t)
    if m:
        what = m.group("what")
        uri = _SETTINGS.get(what) if what else "ms-settings:"
        if uri:
            _io().startfile(uri)
            return f"Открыл настройки{' ' + what if what else ''}."
    m = re.fullmatch(r"(?:открой|покажи)\s+(?:мне\s+)?(?:папку\s+)?(?P<f>[\wё ]+?)(?:\s+папку)?", t)
    if m and m.group("f") in _FOLDERS and ("папк" in t or m.group("f") not in ("музыку", "видео", "фото")):
        path = os.path.join(os.path.expanduser("~"), _FOLDERS[m.group("f")])
        _io().startfile(path)
        return f"Открыл папку «{m.group('f')}»."
    m = re.fullmatch(r"(?:открой|покажи)\s+(?:мне\s+)?карт[уы]\s+(?P<q>.+?)(?:\s+(?:в|на)\s+(?:гугле|гугл картах|google))?"
                     r"|(?:покажи|найди)\s+(?:мне\s+)?(?:на|в)\s+карт(?:е|ах)\s+(?P<q2>.+)"
                     r"|(?:где\s+находится|как\s+доехать\s+до)\s+(?P<q3>.+?)\s+на карте", t)
    if m:
        from deep_links import open_deep_link
        return open_deep_link("maps", (m.group("q") or m.group("q2") or m.group("q3")).strip())
    m = re.fullmatch(r"(?:открой|зайди на|зайди в|перейди на|open|go to)\s+(?:сайт\s+|the site\s+)?(?P<s>[\wё .-]+)", t)
    if m:
        s = m.group("s").strip()
        url = _SITES.get(s)
        if not url and re.fullmatch(r"[\w-]+(?:\.[\w-]+)*\.(?:com|ru|kg|org|net|io|ai|dev|app|me|tv)", s):
            url = "https://" + s
        if url:
            from system_control import open_url
            open_url(url)
            return f"Открыл {s}."
    m = re.fullmatch(r"(?:найди|поищи|открой)\s+(?:в|на)\s+(?P<svc>википедии|вики|wikipedia|гитхабе|github|твиче|twitch)"
                     r"\s+(?P<q>.+)", t)
    if m:
        from deep_links import open_deep_link
        svc = {"википедии": "wikipedia", "вики": "wikipedia", "гитхабе": "github", "твиче": "twitch"}.get(
            m.group("svc"), m.group("svc"))
        return open_deep_link(svc, m.group("q").strip())
    m = re.fullmatch(r"(?:включи|поставь|запусти|покажи)\s+(?:мне\s+)?(?P<q>.+?)\s+(?:на|в)\s+(?:ютубе|youtube|ютуб)"
                     r"|(?:play|put on|search|find)\s+(?P<q2>.+?)\s+on\s+youtube|search\s+youtube\s+for\s+(?P<q3>.+)", t)
    if m and not m.group("q"):
        q = (m.group("q2") or m.group("q3")).strip()
        from system_control import open_youtube
        open_youtube(q)
        return f"Opened YouTube: “{q}”."
    if m and len(m.group("q").split()) <= 8:
        from system_control import open_youtube
        open_youtube(m.group("q").strip())
        return f"Открыл YouTube: «{m.group('q').strip()}»."
    return None


# ---------------------------------------------------------------- система

def _system(t: str):
    if re.fullmatch(r"(?:сделай|сними|сфоткай|сохрани)\s+(?:мне\s+)?(?:скрин\w*|снимок\s+экрана|экран)(?:\s+экрана)?|"
                    r"(?:take a )?screenshot", t):
        import system_advanced as A
        return A.take_screenshot()
    if re.fullmatch(r"заблокируй\s+(?:компьютер|комп|пк|экран|ноутбук|windows)|заблокируйся|lock (?:the )?(?:pc|computer)", t):
        import system_advanced as A
        return A.lock_screen()
    if re.fullmatch(r"(?:проверь|измерь|какая|узнай)\s+(?:мне\s+)?скорость\s+(?:интернета|инета|сети)|speed ?test|"
                    r"(?:какой|как)\s+(?:у меня\s+)?интернет(?:\s+быстрый)?", t):
        from network_utils import check_internet_speed
        return check_internet_speed()
    return None


def compound(t: str):
    """Составные фразы, которые fast_commands считает «несколькими командами», но это одно действие."""
    m = re.fullmatch(r"(?:открой|запусти)\s+(?:хром|браузер|гугл хром|chrome)\s*(?:,|и)\s*(?:зайди|перейди|открой)\s+(?:на|в)?\s*"
                     r"(?:сайт\s+)?(?P<s>.+)|open\s+(?:chrome|the browser)\s*(?:,|and)\s*(?:go to|open)\s+(?P<s2>.+)", t)
    if m:
        s = (m.group("s") or m.group("s2")).strip()
        from system_control import open_url, search_google
        url = _SITES.get(s)
        if url or re.fullmatch(r"[\w-]+(?:\.[\w-]+)*\.[a-z]{2,4}", s):
            open_url(url or "https://" + s)
            return f"Открыл {s}."
        search_google(s)
        return f"Ищу «{s}» в Google."
    return None


def handle(t: str):
    """Фраза уже в нижнем регистре, без «Атлас» и точки. → результат или None."""
    for fn in (_volume, _brightness, _hotkey, _windows, _places, _system):
        try:
            r = fn(t)
        except Exception as e:
            print(f"[pc] {fn.__name__}: {e}")
            r = None
        if r:
            return r
    return None
