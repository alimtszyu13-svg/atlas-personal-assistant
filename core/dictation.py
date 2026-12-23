"""
Диктовка в любое окно: «Атлас, пиши за мной» — дальше всё сказанное печатается туда, где стоит курсор
(Word, Telegram, браузер, блокнот), с точками и запятыми. Имя звать не нужно, пока диктовка идёт.

Голосом во время диктовки:
    «сотри последнее»            — убрать последнюю фразу
    «новая строка» / «абзац»     — перенос строки (в мессенджерах не отправляет)
    «исправь ошибки», «сделай вежливее / короче / официальнее / проще», «переведи на английский»
                                 — переписать всё надиктованное и заменить в окне
    «прочитай, что написал»      — прочитать вслух
    «отправь»                    — Enter (в мессенджере — отправить) и закончить
    «хватит» / «готово» / «закончи диктовку» — закончить
"""
import re

from core import win_input

START = re.compile(
    r"(?:пиши|печатай|записывай|набирай)\s+(?:за\s+мной|под\s+(?:мою\s+)?диктовку|что\s+я\s+говорю)|"
    r"(?:режим|начни|начать|включи)\s+диктовк|^диктовка$|^диктуй$|"
    r"\b(?:dictation\s+mode|start\s+dictation|type\s+what\s+i\s+say|take\s+dictation)\b")

_STOP = {"хватит", "стоп", "готово", "всё", "все", "закончи диктовку", "закончить диктовку", "конец диктовки",
         "останови диктовку", "выключи диктовку", "хватит диктовки", "диктовка всё", "закончили",
         "stop", "stop dictation", "done", "end dictation", "that's it", "that is it"}
_UNDO = {"сотри последнее", "сотри", "удали последнее", "удали последнюю фразу", "сотри последнюю фразу",
         "отмени", "отмена", "убери последнее", "undo", "delete that", "scratch that", "delete last"}
_WORD_UNDO = {"сотри слово", "сотри последнее слово", "удали слово", "удали последнее слово", "убери слово",
              "убери последнее слово", "delete last word", "delete the last word"}
# Знаки препинания голосом: целой фразой («запятая») или в конце/середине фразы («привет запятая как дела»).
_PUNCT = {"точка": ".", "запятая": ",", "вопросительный знак": "?", "знак вопроса": "?", "восклицательный знак": "!",
          "двоеточие": ":", "точка с запятой": ";", "тире": " —", "многоточие": "…", "три точки": "…",
          "period": ".", "full stop": ".", "comma": ",", "question mark": "?", "exclamation mark": "!", "colon": ":"}
_PUNCT_END = re.compile(r"\s+(точка с запятой|точка|вопросительный знак|знак вопроса|восклицательный знак|двоеточие|"
                        r"многоточие|period|full stop|question mark|exclamation mark)[.!?]?$", re.I)
_PUNCT_MID = re.compile(r"(?<=\w)[,]?\s+(запятая|comma)[,]?\s+(?=\w)", re.I)
_NEWLINE = {"новая строка", "с новой строки", "перенос строки", "new line", "next line"}
_PARAGRAPH = {"абзац", "новый абзац", "new paragraph"}
_SEND = {"отправь", "отправить", "отправляй", "send", "send it", "жми enter", "нажми enter", "энтер", "enter",
         "нажми ввод", "ввод"}
_SEARCH = {"найди", "ищи", "поищи", "поиск", "искать", "search", "find", "go"}           # в строке поиска = отправить
_POST = {"опубликуй", "оставь комментарий", "запости", "комментируй", "post", "post it"}  # комментарий = отправить
_SAVE = {"сохрани", "сохрани файл", "сохранить", "save", "save it"}
_CLEAR = {"сотри все", "удали все", "очисти", "очисти все", "сотри всё", "удали всё", "clear", "clear all",
          "delete everything"}
_READ = {"прочитай что написал", "прочитай что я написал", "прочитай", "что я написал", "read it back",
         "read what i wrote"}
_OBJ = r"(?:\s+(?:это|его|текст|всё|все|сообщение|it|this|the text))?"
_REWRITE = (                                          # только вся фраза целиком: «он говорит по-английски» — это текст
    (re.compile(rf"(?:исправь|поправь) (?:ошибки|опечатки|текст)(?:\s+в\s+тексте)?|проверь{_OBJ} на ошибки|"
                rf"проверь (?:ошибки|текст)|fix (?:the )?(?:mistakes|errors|typos)"),
     "Fix spelling, grammar and punctuation. Keep the wording, language and meaning."),
    (re.compile(rf"(?:сделай|перепиши){_OBJ} (?:по)?вежлив\w*|make it (?:more polite|politer)"),
     "Rewrite it more politely and warmly. Same language, same meaning."),
    (re.compile(rf"(?:сделай|перепиши){_OBJ} (?:по)?короче|сократи{_OBJ}|make it shorter|shorten it"),
     "Make it shorter and clearer, keep the key points. Same language."),
    (re.compile(rf"(?:сделай|перепиши){_OBJ} (?:по)?официальн\w*|(?:сделай|перепиши){_OBJ} деловым(?: языком)?|"
                rf"make it (?:more )?formal"),
     "Rewrite it in a formal, business tone. Same language."),
    (re.compile(rf"(?:сделай|перепиши){_OBJ} (?:по)?проще|перепиши{_OBJ} простыми словами|make it simpler"),
     "Rewrite it in simpler words. Same language."),
    (re.compile(rf"переведи{_OBJ} на английский|(?:перепиши|сделай){_OBJ} по-английски|"
                rf"translate (?:it |this )?(?:to|into) english"),
     "Translate it into natural English."),
    (re.compile(rf"переведи{_OBJ} на русский|(?:перепиши|сделай){_OBJ} по-русски|"
                rf"translate (?:it |this )?(?:to|into) russian"),
     "Translate it into natural Russian."),
)

_s = {"on": False, "hwnd": 0, "title": "", "chunks": [], "io": None, "lang": "ru",
      "submit": "enter", "kind": "text", "submit_fn": None}


def _io():
    return _s["io"] or win_input


def _ru() -> bool:
    return _s["lang"] == "ru"


def norm(text: str) -> str:
    t = (text or "").lower().replace("ё", "е").strip()
    t = re.sub(r"^(?:атлас|atlas)[,\s]+", "", t)
    return re.sub(r"[^\w\s'-]", "", t).strip()


def is_start(text: str) -> bool:
    return bool(START.search(norm(text)))


def active() -> bool:
    return _s["on"]


def typed() -> str:
    return "".join(_s["chunks"])


def start(io=None, lang: str = None) -> str:
    if io is not None:
        _s["io"] = io
    try:
        from voice import get_response_language
        _s["lang"] = lang or get_response_language()
    except Exception:
        _s["lang"] = lang or "ru"
    io = _io()
    h = io.foreground()
    if not h or io.is_atlas(h):
        h = _s["hwnd"] if _s["hwnd"] and not io.is_atlas(_s["hwnd"]) else 0
    if not h:
        return ("Поставь курсор туда, где печатать — в документ или чат, — и скажи «пиши за мной» ещё раз."
                if _ru() else "Put the cursor where I should type — a document or a chat — and say it again.")
    _s.update(on=True, hwnd=h, title=io.title_of(h), chunks=[], submit="enter", kind="text", submit_fn=None)
    where = _s["title"][:60] or ("это окно" if _ru() else "this window")
    return (f"Пишу в «{where}». Говорите — имя звать не нужно. «Хватит» — закончу."
            if _ru() else f"Typing into “{where}”. Just talk — say “done” to finish.")


def start_in(hwnd: int, title: str = "", io=None, submit: str = "enter", kind: str = "text", submit_fn=None,
             lang: str = None) -> None:
    """Диктовка в окно, которое Atlas сам открыл (core/write_to): «открой гугл и пиши …».
    submit: "enter" — Enter отправляет; "none" — документ, Enter не нужен; "yt_comment" — кнопка комментария."""
    if io is not None:
        _s["io"] = io
    try:
        from voice import get_response_language
        _s["lang"] = lang or get_response_language()
    except Exception:
        _s["lang"] = lang or "ru"
    _s.update(on=True, hwnd=hwnd, title=title or "", chunks=[], submit=submit, kind=kind, submit_fn=submit_fn)


def type_text(text: str) -> None:
    if text and text.strip():
        _type(text)


def submit() -> str:
    """Отправить то, что напечатано: Enter, кнопка комментария; документ — просто закончить."""
    io = _io()
    how = _s.get("submit")
    if how == "none":
        return stop()
    if how == "yt_comment" and _s.get("submit_fn"):
        ok = _s["submit_fn"](io, _s["hwnd"])
        _s.update(on=False, chunks=[])
        return ("Опубликовал комментарий." if ok else "Не нашёл кнопку — комментарий остался в поле.") if _ru() \
            else ("Comment posted." if ok else "Couldn't find the button — the comment is still in the box.")
    io.keys("enter")
    kind = _s.get("kind")
    _s.update(on=False, chunks=[])
    if kind == "search":
        return "Ищу." if _ru() else "Searching."
    return "Отправил." if _ru() else "Sent."


def stop() -> str:
    n = len(typed().split())
    _s.update(on=False, chunks=[])
    return (f"Диктовка закончена: {n} {_words(n)}." if _ru() else f"Dictation finished: {n} words.")


def _words(n: int) -> str:
    n100, n10 = n % 100, n % 10
    return "слов" if 11 <= n100 <= 14 else "слово" if n10 == 1 else "слова" if 2 <= n10 <= 4 else "слов"


def _target() -> bool:
    io = _io()
    return io.foreground() == _s["hwnd"] or io.focus(_s["hwnd"])


def _punctuate(t: str) -> str:
    """«привет запятая как дела вопросительный знак» → «привет, как дела?»"""
    t = _PUNCT_MID.sub(", ", t)
    m = _PUNCT_END.search(t)
    if m:
        t = t[:m.start()].rstrip(" ,.") + _PUNCT[m.group(1).lower()]
    return t


def _type(text: str) -> None:
    prev = typed()
    lead = "" if not prev or prev.endswith(("\n", " ")) else " "
    t = _punctuate(text.strip())
    if prev and not prev.endswith("\n") and not prev.rstrip().endswith((".", "!", "?", "…", ":")) \
            and t[:1].isupper() and not t[:2].isupper():
        t = t[0].lower() + t[1:]                        # продолжение фразы после паузы — с маленькой буквы
    chunk = lead + t
    _io().paste(chunk)
    _s["chunks"].append(chunk)


def _erase(n: int) -> None:
    if n > 0:
        _io().keys("backspace", n)


def _rewrite(rule: str) -> str:
    text = typed().strip()
    if not text:
        return "Пока нечего переписывать." if _ru() else "Nothing to rewrite yet."
    from core import quick_llm
    try:
        new = quick_llm.ask("You edit text the user dictated. " + rule +
                            " Return ONLY the resulting text, no quotes, no comments.", text,
                            max_tokens=min(2000, len(text) // 2 + 300))
    except Exception as e:
        return (f"Не получилось переписать: {e}" if _ru() else f"Couldn't rewrite it: {e}")
    if not _target():
        return "Не могу вернуться в окно — оно закрыто?" if _ru() else "Can't get back to that window."
    _erase(len(typed()))
    _s["chunks"] = []
    _io().paste(new)
    _s["chunks"].append(new)
    return "Переписал." if _ru() else "Rewritten."


def handle(text: str):
    """Фраза во время диктовки → что сказать вслух (или None — просто напечатал)."""
    if not _s["on"]:
        return None
    cmd = norm(text)
    cmd = re.sub(r"\s+(?:пожалуйста|please|атлас|atlas)$", "", cmd)          # «отправь пожалуйста», «хватит, атлас»
    if not cmd:
        return None
    if cmd in _STOP:
        return stop()
    if not _target():
        _s["on"] = False
        return ("Окно, куда я печатал, закрыто или недоступно — диктовку закончил."
                if _ru() else "The window I was typing into is gone — dictation stopped.")
    short = len(cmd.split()) <= 5
    if short and cmd in _UNDO:
        if not _s["chunks"]:
            return "Стирать нечего." if _ru() else "Nothing to delete."
        _erase(len(_s["chunks"].pop()))
        return None
    if short and cmd in _WORD_UNDO:
        text_now = typed()
        m = re.search(r"\s*\S+\s*$", text_now)
        if not m:
            return "Стирать нечего." if _ru() else "Nothing to delete."
        _erase(len(m.group(0)))
        _s["chunks"] = [text_now[:m.start()]] if m.start() else []
        return None
    if short and cmd in _PUNCT:
        mark = _PUNCT[cmd]
        prev = typed()
        if prev.endswith((" ", "\n")) or not prev:
            mark = mark.lstrip()
        _io().paste(mark)
        _s["chunks"].append(mark)
        return None
    if short and cmd in _NEWLINE:
        _io().keys("shift+enter")
        _s["chunks"].append("\n")
        return None
    if short and cmd in _PARAGRAPH:
        _io().keys("shift+enter", 2)
        _s["chunks"].append("\n\n")
        return None
    if short and (cmd in _SEND or (_s.get("kind") == "search" and cmd in _SEARCH)
                  or (_s.get("kind") == "comment" and cmd in _POST)):
        return submit()
    if short and cmd in _SAVE and _s.get("kind") == "text":
        _io().keys("ctrl+s")
        return "Сохраняю — выбери имя файла, если спросит." if _ru() else "Saving."
    if short and cmd in _CLEAR:
        n = len(typed())
        if not n:
            return "Стирать нечего." if _ru() else "Nothing to delete."
        _erase(n)
        _s["chunks"] = []
        return None
    if short and cmd in _READ:
        return typed().strip() or ("Пока ничего." if _ru() else "Nothing yet.")
    if re.match(r"(?:открой|зайди|перейди|загугли|погугли|найди (?:в|на)|open)\s", cmd):
        try:                                            # «открой ютуб и пиши …» посреди диктовки — новое место
            from core import write_to
            plan = write_to.parse(text)
        except Exception:
            plan = None
        if plan:
            _s.update(on=False, chunks=[])
            return write_to.run(plan)
    if len(cmd.split()) <= 6:
        for rx, rule in _REWRITE:
            if rx.fullmatch(cmd):
                return _rewrite(rule)
    _type(text)
    return None
