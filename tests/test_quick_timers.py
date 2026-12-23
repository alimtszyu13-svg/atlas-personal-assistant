"""
Таймеры, будильники и напоминания без модели (core/quick_timers).

    python tests/test_quick_timers.py
"""
import os
import sys
import tempfile
import time
import traceback
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("ATLAS_TESTING", "1")
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import reminders as R  # noqa: E402
from core import quick_timers as Q  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def _fresh():
    R.FILE = os.path.join(tempfile.mkdtemp(), "reminders.json")


def _items():
    with R._lock:
        return [v for _k, v in R._active(R._load())]


@test
def timers():
    _fresh()
    assert Q.handle("поставь таймер на 5 минут") == "Таймер на 5 мин."
    assert Q.handle("таймер на пять минут") == "Таймер на 5 мин."
    assert Q.handle("таймер на 5 минут чай") == "Таймер на 5 мин: чай."
    assert Q.handle("засеки полчаса") == "Таймер на 30 мин."
    assert Q.handle("поставь таймер на 90 секунд") == "Таймер на 1 мин 30 сек."
    it = _items()
    assert len(it) == 5 and all(v["kind"] == "timer" for v in it)
    assert abs(min(float(v["due"]) for v in it) - (time.time() + 90)) < 5


@test
def reminders_in():
    _fresh()
    said = Q.handle("напомни через 10 минут выключить плиту")
    assert said.startswith("Напомню сегодня") or said.startswith("Напомню завтра"), said
    assert said.endswith(": выключить плиту."), said
    assert Q.handle("напомни мне через пять минут что надо выйти").endswith(": надо выйти.")
    assert Q.handle("через полчаса напомни про стирку").endswith(": стирку.")
    texts = sorted(v["text"] for v in _items())
    assert texts == ["выключить плиту", "надо выйти", "стирку"], texts


@test
def reminders_at_and_alarm():
    _fresh()
    said = Q.handle("напомни завтра в 9 позвонить маме")
    assert said == "Напомню завтра в 09:00: позвонить маме.", said
    assert "ставлю на 9 утра" in Q.handle("напомни мне завтра позвонить маме")
    said = Q.handle("разбуди меня в 7 утра")
    assert said.startswith("Будильник") and "07:00" in said, said
    assert "19:30" in Q.handle("поставь будильник на 7:30 вечера")
    assert "20:00" in Q.handle("напомни в 8 вечера полить цветы")
    hours = sorted(datetime.fromtimestamp(float(v["due"])).hour for v in _items())
    assert hours == [7, 9, 9, 19, 20], hours
    assert Q.handle("напомни в 25 часов") is None


@test
def cancel_and_list():
    _fresh()
    Q.handle("таймер на 10 минут")
    Q.handle("таймер на 3 минуты")
    Q.handle("разбуди меня в 7 утра")
    Q.handle("напомни в 8 вечера полить цветы")
    said = Q.handle("сколько осталось на таймере")
    assert said.count("Таймер!") == 2 and "3 мин" in said, said
    assert Q.handle("отмени таймер").startswith("Отменил таймер (через 3 мин")    # ближайший
    assert Q.handle("отмени будильник").startswith("Отменил будильник")
    assert "полить цветы" in Q.handle("отмени напоминание про цветы")
    assert Q.handle("отмени будильник") == "Будильников нет."
    assert len(_items()) == 1


@test
def english_and_half_past():
    _fresh()
    assert Q.handle("set a timer for 5 minutes") == "Timer set for 5 minutes."
    assert Q.handle("set timer for ten minutes for tea") == "Timer set for 10 minutes: tea."
    assert Q.handle("set a timer for half an hour") == "Timer set for 30 minutes."
    said = Q.handle("remind me in 10 minutes to call mom")
    assert said.startswith("I'll remind you") and said.endswith(": call mom."), said
    assert Q.handle("wake me up at 6:30 tomorrow") == "Alarm set for tomorrow at 06:30."
    said = Q.handle("set an alarm for 7:15 pm")
    assert said.endswith("at 19:15."), said
    said = Q.handle("remind me to call dad at 8 pm")
    assert said.endswith("at 20:00: call dad."), said
    assert Q.handle("cancel the alarm").startswith("Cancelled")
    assert Q.handle("разбуди меня завтра в половине седьмого") == "Будильник завтра в 06:30."
    for s in ("set the table", "timer is broken", "remind me what we did"):
        assert Q.handle(s) is None, s


@test
def not_ours():
    _fresh()
    for p in ("таймер", "напомни мне", "поставь таймер", "что такое таймер", "напомни, когда открою ворд, проверить отчёт"):
        assert Q.handle(p) is None, p
    assert _items() == []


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
    print(f"Тестов пройдено: {ok} из {len(TESTS)}")
    sys.exit(0 if ok == len(TESTS) else 1)


if __name__ == "__main__":
    main()
