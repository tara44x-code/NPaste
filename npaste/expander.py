"""Free shortcuts (text expansion): type a word such as «شعبة١», press Space,
and the word is replaced by the snippet text – in any app.

Characters are read with ToUnicodeEx using the *focused window's* keyboard
layout, so Arabic and English typing both work.
"""
import os
import sys
import threading
import time


ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

SC_BACKSPACE, SC_TAB, SC_ENTER, SC_SPACE = 14, 15, 28, 57
SC_MODIFIERS = {42, 54, 58, 69}          # shifts, caps lock, num lock: ignore
SC_COMBO = (29, 56, 91, 92)              # ctrl, alt, wins: user is doing a shortcut
SC_SHIFTS = (42, 54)


def norm(word: str) -> str:
    return word.strip().translate(ARABIC_DIGITS).lower()


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _u = ctypes.windll.user32
    _u.GetForegroundWindow.restype = wintypes.HWND
    _u.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    _u.GetWindowThreadProcessId.restype = wintypes.DWORD
    _u.GetKeyboardLayout.argtypes = (wintypes.DWORD,)
    _u.GetKeyboardLayout.restype = ctypes.c_void_p
    _u.MapVirtualKeyExW.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.c_void_p)
    _u.MapVirtualKeyExW.restype = wintypes.UINT
    _u.ToUnicodeEx.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte),
                               wintypes.LPWSTR, ctypes.c_int, wintypes.UINT, ctypes.c_void_p)
    _u.ToUnicodeEx.restype = ctypes.c_int

    def _foreground():
        hwnd = _u.GetForegroundWindow()
        pid = wintypes.DWORD()
        tid = _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return hwnd, tid, pid.value

    def _char(scan: int, tid: int, shift: bool) -> str:
        hkl = _u.GetKeyboardLayout(tid)
        vk = _u.MapVirtualKeyExW(scan, 3, hkl)      # MAPVK_VSC_TO_VK_EX
        if not vk:
            return ""
        state = (ctypes.c_ubyte * 256)()
        if shift:
            state[0x10] = 0x80
        if _u.GetKeyState(0x14) & 1:
            state[0x14] = 0x01
        buf = ctypes.create_unicode_buffer(8)
        n = _u.ToUnicodeEx(vk, scan, state, buf, 8, 0x4, hkl)  # 0x4: keep dead-key state
        return buf.value[:n] if n > 0 else ""

    def _backspace(times: int):
        for _ in range(times):
            _u.keybd_event(0x08, 0x0E, 0, 0)
            _u.keybd_event(0x08, 0x0E, 2, 0)
            time.sleep(0.004)
else:
    def _foreground():
        return 0, 0, 0

    def _char(scan, tid, shift):
        return ""

    def _backspace(times):
        pass


class Expander:
    def __init__(self, on_fire, ignore_own_window: bool = True):
        """on_fire(snippet_id) pastes the snippet (called in a worker thread)."""
        self.on_fire = on_fire
        self.ignore_own_window = ignore_own_window
        self.words: dict[str, str] = {}   # normalized word -> snippet id
        self.word = ""
        self.busy = False
        self._hook = None
        self._hwnd = None
        self._own_pid = os.getpid()

    def set_words(self, snippets) -> None:
        self.words = {norm(s.abbr): s.id for s in snippets if getattr(s, "abbr", "")}

    def start(self) -> None:
        if self._hook is None and sys.platform == "win32":
            import keyboard
            self._hook = keyboard.hook(self._on_event, suppress=True)

    def stop(self) -> None:
        if self._hook is not None:
            import keyboard
            try:
                keyboard.unhook(self._hook)
            except Exception:  # noqa: BLE001
                pass
            self._hook = None
        self.word = ""

    # ------------------------------------------------------------ hook
    def _on_event(self, e) -> bool:
        """Return True to let the key through, False to swallow it."""
        try:
            return self._handle(e)
        except Exception:  # noqa: BLE001 - never break the user's keyboard
            self.word = ""
            return True

    def _handle(self, e) -> bool:
        import keyboard
        if self.busy or e.event_type != "down" or not self.words:
            return True
        hwnd, tid, pid = _foreground()
        if hwnd != self._hwnd:           # switched window: start a fresh word
            self._hwnd = hwnd
            self.word = ""
        sc = e.scan_code
        if sc in SC_MODIFIERS:
            return True
        if sc in SC_COMBO or any(keyboard.is_pressed(c) for c in SC_COMBO):
            self.word = ""
            return True

        if sc in (SC_SPACE, SC_ENTER, SC_TAB):
            word, self.word = self.word, ""
            sid = self.words.get(norm(word)) if word else None
            if sid is not None and not (self.ignore_own_window and pid == self._own_pid):
                self.busy = True
                threading.Thread(target=self._expand, args=(len(word), sid), daemon=True).start()
                return False                 # swallow the space
            return True
        if sc == SC_BACKSPACE:
            self.word = self.word[:-1]
            return True

        ch = _char(sc, tid, any(keyboard.is_pressed(c) for c in SC_SHIFTS))
        if ch and ch.isprintable():
            self.word = (self.word + ch)[-40:]
        else:                                # arrows, Esc, Home…: cursor moved
            self.word = ""
        return True

    def _expand(self, length: int, sid: str) -> None:
        try:
            time.sleep(0.02)
            _backspace(length)
            self.on_fire(sid)
        finally:
            self.busy = False
