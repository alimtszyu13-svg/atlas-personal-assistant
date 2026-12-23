"""
Ввод в чужие окна Windows: вставить текст, нажать клавиши, стереть, вернуть фокус.

Текст вставляется через буфер обмена (Ctrl+V): так работают русские буквы, эмодзи и любые программы —
Word, Telegram, браузер. Прежнее содержимое буфера сразу возвращается, а история буфера Atlas
свою вставку не записывает.
"""
import ctypes
import time

_u = None


def _user32():
    global _u
    if _u is None:
        _u = ctypes.windll.user32
    return _u


def foreground() -> int:
    try:
        return int(_user32().GetForegroundWindow() or 0)
    except Exception:
        return 0


def title_of(hwnd: int) -> str:
    try:
        u = _user32()
        n = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value
    except Exception:
        return ""


def is_atlas(hwnd: int) -> bool:
    """Окно самого Atlas (интерфейс, мини-окно, консоль python) — туда не печатаем."""
    try:
        import psutil
        import ctypes.wintypes as wt
        pid = wt.DWORD()
        _user32().GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = psutil.Process(pid.value).name().lower()
    except Exception:
        return False
    t = title_of(hwnd).strip().lower()
    return exe in ("python.exe", "pythonw.exe") or t in ("atlas", "atlas mini") or \
        (exe in ("windowsterminal.exe", "cmd.exe", "powershell.exe") and "atlas" in t)


def focus(hwnd: int) -> bool:
    """Вернуть фокус окну (Windows не всегда разрешает — тогда пробуем через Alt)."""
    if not hwnd:
        return False
    u = _user32()
    if foreground() == hwnd:
        return True
    try:
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)                      # SW_RESTORE
        u.keybd_event(0x12, 0, 0, 0)                   # Alt вниз-вверх: Windows отдаёт фокус
        u.keybd_event(0x12, 0, 2, 0)
        u.SetForegroundWindow(hwnd)
        time.sleep(0.08)
    except Exception:
        pass
    return foreground() == hwnd


def minimize(hwnd: int) -> None:
    try:
        _user32().ShowWindow(hwnd, 6)                  # SW_MINIMIZE
    except Exception:
        pass


# Коды клавиш Windows (VK). Не зависят от раскладки: Ctrl+V работает и при русской раскладке, где библиотека
# keyboard ищет букву «v» в текущей раскладке и не находит (вероятная причина «вставка не доходит до поля»).
_VK_NAMED = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "windows": 0x5B, "win": 0x5B, "left windows": 0x5B,
    "enter": 0x0D, "return": 0x0D, "backspace": 0x08, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "page up": 0x21, "pageup": 0x21, "page down": 0x22, "pagedown": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "delete": 0x2E, "del": 0x2E, "insert": 0x2D,
    "=": 0xBB, "plus": 0xBB, "-": 0xBD, "minus": 0xBD, "/": 0xBF, ".": 0xBE, ",": 0xBC,
}
_EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B}


def vk_codes(combo: str):
    """«ctrl+shift+t» → [0x11, 0x10, 0x54]; неизвестная клавиша → None (тогда — библиотека keyboard)."""
    parts = [p.strip().lower() for p in combo.replace("++", "+plus").split("+")]
    out = []
    for p in parts:
        if p in _VK_NAMED:
            out.append(_VK_NAMED[p])
        elif len(p) == 1 and "a" <= p <= "z":
            out.append(ord(p.upper()))
        elif len(p) == 1 and p.isdigit():
            out.append(ord(p))
        elif p.startswith("f") and p[1:].isdigit() and 1 <= int(p[1:]) <= 24:
            out.append(0x6F + int(p[1:]))
        else:
            return None
    return out or None


def _press_vk(codes) -> None:
    u = _user32()
    for c in codes:
        u.keybd_event(c, 0, 1 if c in _EXTENDED else 0, 0)
    time.sleep(0.01)
    for c in reversed(codes):
        u.keybd_event(c, 0, (1 if c in _EXTENDED else 0) | 2, 0)


def keys(combo: str, times: int = 1) -> None:
    codes = vk_codes(combo)
    for i in range(times):
        if codes:
            _press_vk(codes)
        else:
            import keyboard
            keyboard.send(combo)
        if i % 40 == 39:
            time.sleep(0.02)


def paste(text: str) -> None:
    """Вставить текст в активное окно через буфер, буфер вернуть как был."""
    import pyperclip
    try:
        from core import clipboard_history
        clipboard_history.ignore(text)
    except Exception:
        pass
    try:
        before = pyperclip.paste()
    except Exception:
        before = None
    pyperclip.copy(text)
    time.sleep(0.03)
    keys("ctrl+v")
    time.sleep(0.15)                                   # программа успевает забрать текст
    if before is not None:
        try:
            from core import clipboard_history
            clipboard_history.ignore(before)
        except Exception:
            pass
        pyperclip.copy(before)
