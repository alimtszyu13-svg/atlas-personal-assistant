"""
Живая проверка «открой блокнот и пиши» на этом ПК (только Блокнот — браузер не трогает).
Atlas создаёт новую заметку «Заметка Atlas …txt» в Документы\\Atlas и пишет только в неё.

    venv\\Scripts\\python tests\\live_write_to.py
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from core import dictation, write_to as W  # noqa: E402

out = []


def field():
    io = W._io()
    try:
        import uiautomation as auto
        c = auto.GetFocusedControl()
        kind = f"{c.ControlTypeName}/{c.ClassName}"
    except Exception as e:
        kind = f"? ({e})"
    return f"окно={io.title_of(io.foreground())!r} элемент={kind} текст={io.focused_text()!r}"


PHRASE = "Проверка Atlas: привет, как дела"
plan = W.parse("открой блокнот и напиши " + PHRASE)
out.append(f"plan: {plan}")
t0 = time.time()
said = W.run(plan)
out.append(f"run: {said!r} за {time.time() - t0:.1f} с")
time.sleep(0.5)
out.append("после run: " + field())
r = dictation.handle("и ещё одна фраза")
time.sleep(0.4)
out.append(f"диктовка: {r!r}; " + field())
r = dictation.handle("сотри последнее слово")
time.sleep(0.4)
out.append("сотри последнее слово: " + field())
out.append(f"хватит: {dictation.handle('хватит')!r}")
txt = W._io().focused_text()
ok = PHRASE.lower()[:20] in txt.lower() and not txt.lower().endswith("фраза")
out.append("ИТОГ: " + ("OK — текст в новой заметке, последнее слово стёрто" if ok else "ПРОБЛЕМА — см. строки выше"))
with open(os.path.join(ROOT, "logs", "live_write_to_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))
