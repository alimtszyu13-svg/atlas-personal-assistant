"""
Таймеры, будильники и напоминания без модели (раньше каждая такая фраза ждала модель 2–4 с и без интернета не работала).

    «поставь таймер на 5 минут», «таймер на пять минут чай», «засеки полчаса»
    «напомни через 10 минут выключить плиту», «через час напомни позвонить»
    «напомни в 8 вечера полить цветы», «напомни завтра в 9 позвонить маме», «напомни мне завтра позвонить маме»
    «разбуди меня в 7 утра», «поставь будильник на 7:30»
    «отмени таймер», «отмени будильник», «отмени напоминание про плиту»
    «сколько осталось на таймере», «какие у меня напоминания»

handle(t) → что сказать или None. t — нормализованная фраза (нижний регистр, без «Атлас»).
"""
import re
import time
from datetime import datetime, timedelta

_UNIT = r"(?P<u>секунд\w*|сек|минут\w*|мин|час\w*|ч)"
_NUM = r"(?P<n>\d+(?:[.,]\d+)?)"
_SPECIAL = {"полчаса": 30, "пол часа": 30, "час": 60, "часик": 60, "полтора часа": 90, "минуту": 1, "минутку": 1,
            "пару минут": 2, "четверть часа": 15}


def _minutes(n: str, u: str) -> float:
    v = float(n.replace(",", "."))
    u = (u or "мин").lower()
    if u.startswith("сек"):
        return v / 60
    if u.startswith("ч"):
        return v * 60
    return v


def _duration(s: str):
    """«5 минут» / «полчаса» / «час» / «90 секунд» → минуты или None."""
    s = s.strip()
    if s in _SPECIAL:
        return float(_SPECIAL[s])
    m = re.fullmatch(rf"{_NUM}\s*{_UNIT}?", s)
    if m:
        return _minutes(m.group("n"), m.group("u"))
    m = re.fullmatch(r"(?P<n>\d+)\s*час\w*\s+(?P<m>\d+)\s*мин\w*", s)
    if m:
        return int(m.group("n")) * 60 + int(m.group("m"))
    return None


def _say_minutes(mins: float) -> str:
    sec = round(mins * 60)
    if sec < 60:
        return f"{sec} сек"
    if sec < 600 and sec % 60:
        return f"{sec // 60} мин {sec % 60} сек"
    mins = round(sec / 60)
    if mins >= 60:
        h, m = divmod(mins, 60)
        return f"{h} ч" + (f" {m} мин" if m else "")
    return f"{mins} мин"


def _clock(h: int, m: int, ap: str, day: str):
    """Час/минуты + «утра/вечера» + «сегодня/завтра» → 'YYYY-MM-DD HH:MM' или 'HH:MM' (ближайшее)."""
    ap = ap or ""
    if ap.startswith(("вечер", "дня", "днём", "днем")) and h < 12:
        h += 12
    if ap.startswith("ноч") and h == 12:
        h = 0
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    if day == "завтра":
        d = datetime.now() + timedelta(days=1)
        return f"{d:%Y-%m-%d} {h:02d}:{m:02d}"
    if day == "послезавтра":
        d = datetime.now() + timedelta(days=2)
        return f"{d:%Y-%m-%d} {h:02d}:{m:02d}"
    return f"{h:02d}:{m:02d}"


_AT = (r"(?:(?P<day>сегодня|завтра|послезавтра)\s+)?(?:в|на)\s+(?P<h>\d{1,2})(?:[:.\s](?P<m>\d{2}))?"
       r"(?:\s+(?:час\w*))?(?:\s+(?P<ap>утра|вечера|дня|ночи))?")


def _r():
    import reminders
    return reminders


def _set_timer(mins: float, msg: str) -> str:
    _r().set_timer(mins, msg or "Таймер!")
    return f"Таймер на {_say_minutes(mins)}" + (f": {msg}." if msg else ".")


def _set_at(text: str, when: str, what: str) -> str:
    res = _r().set_reminder(text, when)
    if res.startswith(("Couldn't", "That time")):
        return "Это время уже прошло — назови время в будущем." if res.startswith("That") else None
    due = _r()._parse_time(when)
    d = datetime.fromtimestamp(due)
    day = "сегодня" if d.date() == datetime.now().date() else "завтра" \
        if d.date() == (datetime.now() + timedelta(days=1)).date() else d.strftime("%d.%m")
    return f"{what} {day} в {d:%H:%M}" + (f": {text}." if text and what == "Напомню" else ".")


def _active(kind: str = ""):
    r = _r()
    with r._lock:
        items = r._active(r._load())
    if kind:
        items = [(k, v) for k, v in items if (v.get("kind") == "timer") == (kind == "timer")
                 and (kind != "alarm" or v.get("text", "").lower().startswith("будильник"))]
    return sorted(items, key=lambda kv: float(kv[1]["due"]))


def _left(v) -> str:
    left = float(v["due"]) - time.time()
    if left < 3 * 3600:
        return f"через {_say_minutes(max(left, 0) / 60)}" if left >= 60 else f"через {max(int(left), 0)} сек"
    d = datetime.fromtimestamp(float(v["due"]))
    return d.strftime("%d.%m в %H:%M")


_HALF = {"первого": 0, "второго": 1, "третьего": 2, "четвёртого": 3, "четвертого": 3, "пятого": 4, "шестого": 5,
         "седьмого": 6, "восьмого": 7, "девятого": 8, "десятого": 9, "одиннадцатого": 10, "двенадцатого": 11}


def _half_past(t: str) -> str:
    """«в половине восьмого» → «в 7:30» (раньше такая фраза уходила к модели)."""
    return re.sub(r"в\s+половин[еу]\s+(" + "|".join(_HALF) + r")",
                  lambda m: f"в {_HALF[m.group(1)]}:30", t)


# ---- английский: те же действия, ответ по-английски --------------------------------------------------
_EN_UNIT = {"s": 1 / 60, "sec": 1 / 60, "second": 1 / 60, "m": 1, "min": 1, "minute": 1, "h": 60, "hr": 60, "hour": 60}
_EN_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
             "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
             "forty five": 45, "fifty": 50, "sixty": 60, "ninety": 90}


def _en_duration(s: str):
    s = s.strip()
    if s in ("half an hour", "half hour", "30 mins"):
        return 30.0
    if s in ("an hour and a half", "one and a half hours", "1.5 hours"):
        return 90.0
    if s in ("a quarter of an hour", "quarter of an hour", "quarter hour"):
        return 15.0
    m = re.fullmatch(r"(?P<n>\d+(?:\.\d+)?|" + "|".join(sorted(_EN_WORDS, key=len, reverse=True)) +
                     r")\s*(?P<u>seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)", s)
    if not m:
        return None
    n = m.group("n")
    v = float(n) if n[0].isdigit() else float(_EN_WORDS[n])
    u = re.sub(r"s$", "", m.group("u")) if len(m.group("u")) > 1 else m.group("u")
    return v * _EN_UNIT.get(u, 1)


def _en_minutes(mins: float) -> str:
    sec = round(mins * 60)
    if sec < 60:
        return f"{sec} seconds"
    mins = round(sec / 60)
    if mins >= 60:
        h, m = divmod(mins, 60)
        return f"{h} hour{'s' if h > 1 else ''}" + (f" {m} min" if m else "")
    return f"{mins} minute{'s' if mins > 1 else ''}"


def _en_clock(h: int, m: int, ap: str, day: str):
    ap = (ap or "").replace(".", "")
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    return _clock(h, m, "", "завтра" if day == "tomorrow" else "")


def _en_at(text: str, when: str, what: str) -> str:
    res = _r().set_reminder(text, when)
    if res.startswith("That"):
        return "That time has already passed — give me a time in the future."
    if res.startswith("Couldn't"):
        return None
    d = datetime.fromtimestamp(_r()._parse_time(when))
    day = "today" if d.date() == datetime.now().date() else "tomorrow"
    return f"{what} {day} at {d:%H:%M}" + (f": {text}." if what == "I'll remind you" else ".")


_EN_AT = (r"(?:(?P<day>today|tomorrow)\s+)?at\s+(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm|a\.m\.|p\.m\.)?"
          r"(?:\s+(?P<day2>today|tomorrow))?")


def handle_en(t: str):
    t = re.sub(r"[.!?]+$", "", t.lower()).strip()
    t = re.sub(r"^(?:please\s+|can you\s+|could you\s+)", "", t)
    m = re.fullmatch(r"(?:set|start|put on)\s+(?:a\s+|an\s+|the\s+)?timer\s+(?:for\s+)?(?P<d>.+?)"
                     r"(?:\s+(?:for|to|called)\s+(?P<msg>.+))?", t) \
        or re.fullmatch(r"(?:a\s+)?timer\s+(?:for\s+)?(?P<d>.+?)(?:\s+(?:for|to)\s+(?P<msg>.+))?", t)
    if m:
        mins = _en_duration(m.group("d"))
        if mins is None:
            return None
        _r().set_timer(mins, m.group("msg") or "Timer!")
        return f"Timer set for {_en_minutes(mins)}" + (f": {m.group('msg')}." if m.group("msg") else ".")
    m = re.fullmatch(r"remind me\s+in\s+(?P<d>.+?)\s+(?:to|that|about)\s+(?P<msg>.+)", t) \
        or re.fullmatch(r"in\s+(?P<d>.+?)\s+remind me\s+(?:to|that|about)\s+(?P<msg>.+)", t)
    if m:
        mins = _en_duration(m.group("d"))
        return _en_at(m.group("msg"), f"in {mins:g} minutes", "I'll remind you") if mins else None
    m = re.fullmatch(rf"(?:wake me up|set (?:an |the |my )?alarm(?: for)?|alarm(?: for)?)\s+(?:for\s+)?{_EN_AT}", t) \
        or re.fullmatch(rf"(?:wake me up|set (?:an |the |my )?alarm)\s+(?:for\s+)?(?P<h>\d{{1,2}})(?::(?P<m>\d{{2}}))?\s*"
                        rf"(?P<ap>am|pm)(?:\s+(?P<day>tomorrow))?(?P<day2>)", t)
    if m:
        when = _en_clock(int(m.group("h")), int(m.group("m") or 0), m.group("ap"), m.group("day") or m.group("day2") or "")
        return _en_at("Будильник", when, "Alarm set for") if when else None
    m = re.fullmatch(rf"remind me\s+{_EN_AT}\s+(?:to|that|about)\s+(?P<msg>.+)", t) \
        or re.fullmatch(rf"remind me\s+(?:to|that|about)\s+(?P<msg>.+?)\s+{_EN_AT}", t)
    if m:
        when = _en_clock(int(m.group("h")), int(m.group("m") or 0), m.group("ap"), m.group("day") or m.group("day2") or "")
        return _en_at(m.group("msg"), when, "I'll remind you") if when else None
    m = re.fullmatch(r"(?:cancel|stop|delete|remove|turn off)\s+(?:the\s+|my\s+)?(?P<k>timer|alarm|reminder)", t)
    if m:
        kind = {"timer": "timer", "alarm": "alarm"}.get(m.group("k"), "reminder")
        items = _active(kind)
        if not items:
            return {"timer": "No active timers.", "alarm": "No alarms set."}.get(kind, "No reminders.")
        _r().delete(items[0][0])
        return f"Cancelled the {m.group('k')}."
    if re.fullmatch(r"how much time is left(?: on the timer)?|what timers do i have|(?:show|list) (?:my )?(?:timers|reminders)", t):
        items = _active("timer" if "timer" in t or t.startswith("how") else "")
        if not items:
            return "No active timers." if "timer" in t or t.startswith("how") else "No reminders."
        return "; ".join(f"“{v['text']}” — {_en_minutes(max(float(v['due']) - time.time(), 0) / 60)} left"
                         for _k, v in items[:5]) + "."
    return None


def handle(t: str):
    if not re.search(r"[а-яё]", t or "", re.I):
        return handle_en(t)
    t = _half_past(t)
    try:
        from core.pc_basics import _num_words
        t = _num_words(t)
    except Exception:
        pass
    t = re.sub(r"[.!?]+$", "", t).strip()

    # ---- таймер
    m = re.fullmatch(r"(?:(?:поставь|заведи|запусти|включи|сделай|установи)\s+)?(?:мне\s+)?таймер\s+на\s+(?P<d>.+?)"
                     r"(?:\s+(?:для|на|про|чтобы)\s+(?P<msg>.+))?", t) \
        or re.fullmatch(r"засеки\s+(?P<d>.+?)(?:\s+(?:для|на|про)\s+(?P<msg>.+))?", t)
    if m:
        mins = _duration(m.group("d"))
        if mins is None:                             # «таймер на 5 минут чай» — сообщение без предлога
            mm = re.fullmatch(rf"(?P<d>{_NUM}\s*{_UNIT}|полчаса|час|минуту)\s+(?P<msg>.+)", m.group("d"))
            if mm:
                return _set_timer(_duration(mm.group("d")), mm.group("msg"))
            return None
        return _set_timer(mins, m.group("msg") or "")

    # ---- напомни через N …
    _D = r"(?P<d>\d+(?:[.,]\d+)?\s*(?:секунд\w*|сек|минут\w*|мин|час\w*)|полчаса|пол часа|полтора часа|час|часик|минуту|пару минут)"
    _ABOUT = r"(?:о том,? что\s+|что\s+|чтобы\s+|про\s+)?"
    m = re.fullmatch(rf"напомни(?:\s+мне)?\s+через\s+{_D}\s+{_ABOUT}(?P<msg>.+)", t) \
        or re.fullmatch(rf"через\s+{_D}\s+напомни(?:\s+мне)?\s+{_ABOUT}(?P<msg>.+)", t)
    if m:
        mins = _duration(m.group("d"))
        if mins is None:
            return None
        return _set_at(m.group("msg"), f"in {mins:g} minutes", "Напомню")

    # ---- будильник
    m = re.fullmatch(rf"(?:разбуди(?:\s+меня)?|(?:поставь|заведи|установи)\s+(?:мне\s+)?будильник|будильник)\s+{_AT}", t)
    if m:
        when = _clock(int(m.group("h")), int(m.group("m") or 0), m.group("ap"), m.group("day") or "")
        return _set_at("Будильник", when, "Будильник") if when else None

    # ---- напомни в … / завтра в … / завтра (без времени — в 9:00)
    m = re.fullmatch(rf"напомни(?:\s+мне)?\s+{_AT}\s+(?:о том,? что\s+|что\s+|про\s+)?(?P<msg>.+)", t)
    if m:
        when = _clock(int(m.group("h")), int(m.group("m") or 0), m.group("ap"), m.group("day") or "")
        return _set_at(m.group("msg"), when, "Напомню") if when else None
    m = re.fullmatch(r"напомни(?:\s+мне)?\s+(?P<day>завтра|послезавтра)\s+(?:утром\s+)?(?:о том,? что\s+|что\s+|про\s+)?(?P<msg>.+)", t)
    if m and not re.match(r"в\s+\d", m.group("msg")):
        return _set_at(m.group("msg"), _clock(9, 0, "", m.group("day")), "Напомню") + " Время не назвал — ставлю на 9 утра."

    # ---- отменить
    m = re.fullmatch(r"(?:отмени|удали|убери|выключи|сними)\s+(?P<k>таймер|будильник|напоминание)(?:\s+(?:про|о|на)\s+(?P<q>.+))?", t)
    if m:
        kind = {"таймер": "timer", "будильник": "alarm"}.get(m.group("k"), "reminder")
        items = _active(kind)
        if m.group("q"):
            items = [kv for kv in items if m.group("q") in kv[1].get("text", "").lower()] or items[:0]
        if not items:
            return {"timer": "Активных таймеров нет.", "alarm": "Будильников нет."}.get(kind, "Таких напоминаний нет.")
        k, v = items[0]
        _r().delete(k)
        return f"Отменил {m.group('k')}" + (f" «{v['text']}»" if kind == "reminder" else "") + f" ({_left(v)})."

    # ---- сколько осталось / список
    if re.fullmatch(r"сколько (?:ещё |еще )?осталось(?:\s+(?:на|у)\s+таймер\w*)?|сколько на таймере|"
                    r"какие у меня (?:таймеры|напоминания|будильники)|(?:покажи|скажи)\s+(?:мои\s+)?(?:таймеры|напоминания)", t):
        items = _active("timer" if "таймер" in t or t.startswith("сколько") else "")
        if not items:
            return "Таймеров нет." if "таймер" in t or t.startswith("сколько") else "Активных напоминаний нет."
        parts = [f"«{v['text']}» — {_left(v)}" for _k, v in items[:5]]
        return "; ".join(parts) + "."
    return None
