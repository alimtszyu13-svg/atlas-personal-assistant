"""
Как Atlas понимает фразы про сообщения (core/messengers.intent, core/msg_watch.intent) — каверзные случаи из тестирования.

    python tests/test_messenger_phrases.py
"""
import os
import sys
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("ATLAS_TESTING", "1")
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from core import contacts as C  # noqa: E402
C.FILE = os.path.join(tempfile.mkdtemp(), "contacts.json")       # пустая телефонная книга — не трогаем настоящую
from core import messengers as M, msg_watch as W  # noqa: E402
M.FILE = os.path.join(tempfile.mkdtemp(), "messengers.json")   # память «кто в каком мессенджере» — тоже пустая, не настоящая

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


@test
def comma_inside_the_message():
    """«напиши маме привет, как дела?» — запятая разрезала «маме привет» как имя, и фраза уходила в модель."""
    assert M.intent("напиши маме привет, как дела?") == ("reply", None, "маме", "привет, как дела?", None)
    assert M.intent("напиши Назару привет, это Атлас") == ("reply", None, "Назару", "привет, это Атлас", None)
    assert M.intent("напиши маме, что я буду в 7") == ("reply", None, "маме", "я буду в 7", None)
    assert M.intent("напиши маме привет") == ("reply", None, "маме", "привет", None)


@test
def first_and_last_name():
    r = M.intent("напиши Назару Алиеву привет")
    assert r[2] == "Назару Алиеву" and r[3] == "привет", r


@test
def read_from_a_person():
    assert M.intent("прочитай сообщения от мамы") == ("read", "whatsapp", "мамы")
    assert M.intent("что написал Назар") == ("read", "whatsapp", "Назар")


@test
def read_all_new():
    for p in ("прочитай мои сообщения", "прочитай новые сообщения", "покажи последние сообщения"):
        assert W.intent(p) == ("recent",), p


@test
def not_messages():
    for p in ("напиши письмо", "напиши эссе про лето", "открой видео с Витей на YouTube", "скажи что-нибудь"):
        r = M.intent(p)
        assert r is None or r[0] != "reply", (p, r)


@test
def wrong_person_or_extra_command_never_sent():
    """Раунд 19.12: «Назару и маме» уходило Назару с текстом «и маме…», вторая команда попадала в текст."""
    for p in ("напиши Назару и маме что я дома", "напиши маме привет и позвони папе", "напиши что-нибудь маме"):
        assert M.intent(p) is None, (p, M.intent(p))
    assert M.intent("send mom a message saying I'm home")[2:4] == ("mom", "I'm home")
    for p, msg in (("напиши маме: купи хлеб и молоко", "купи хлеб и молоко"),
                   ("напиши маме что я и Назар дома", "я и Назар дома")):
        assert M.intent(p)[3] == msg, (p, M.intent(p))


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
