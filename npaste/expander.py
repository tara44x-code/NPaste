"""Free shortcuts (text expansion): type a word such as «شعبة١», press Space,
and the word is replaced by the snippet text – in any app.

Safety first: the keyboard hook only *watches*. It never blocks, delays or
replays a key – it copies the key code into a queue and returns at once.
All the work happens in a separate thread. After a match, the word and the
space are removed with Backspace and the snippet is pasted.
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import os
import queue
import sys
import threading
import time

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

VK_BACK, VK_TAB, VK_RETURN, VK_SPACE = 0x08, 0x09, 0x0D, 0x20
VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN = 0x10, 0x11, 0x12, 0x5B, 0x5C
VK_IGNORE = {0x10, 0x14, 0x90, 0x91, 0xA0, 0xA1}        # shift, caps/num/scroll lock
VK_COMBO = {0x11, 0x12, 0x5B, 0x5C, 0xA2, 0xA3, 0xA4, 0xA5}  # ctrl, alt, win
TRIGGERS = {VK_SPACE, VK_RETURN, VK_TAB}


def norm(word: str) -> str:
    return word.strip().translate(ARABIC_DIGITS).lower()


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _u = ctypes.windll.user32
    _k = ctypes.windll.kernel32
    LRESULT = ctypes.c_ssize_t
    HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

    class KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t)]

    _u.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
    _u.SetWindowsHookExW.restype = wintypes.HHOOK
    _u.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    _u.CallNextHookEx.restype = LRESULT
    _u.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
    _k.GetModuleHandleW.restype = wintypes.HMODULE
    _u.GetForegroundWindow.restype = wintypes.HWND
    _u.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    _u.GetWindowThreadProcessId.restype = wintypes.DWORD
    _u.GetKeyboardLayout.argtypes = (wintypes.DWORD,)
    _u.GetKeyboardLayout.restype = ctypes.c_void_p
    _u.ToUnicodeEx.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte),
                               wintypes.LPWSTR, ctypes.c_int, wintypes.UINT, ctypes.c_void_p)
    _u.ToUnicodeEx.restype = ctypes.c_int
    _u.GetAsyncKeyState.restype = ctypes.c_short

    def _down(vk):
        return bool(_u.GetAsyncKeyState(vk) & 0x8000)

    # ---- Raw Input (mouse clicks). Windows *posts* these to us after the
    # click happened, so unlike a mouse hook it can never slow the mouse down.
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT,
                                 wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    class RAWINPUTDEVICE(ctypes.Structure):
        _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT),
                    ("dwFlags", wintypes.DWORD), ("hwndTarget", wintypes.HWND)]

    class RAWINPUTHEADER(ctypes.Structure):
        _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD),
                    ("hDevice", wintypes.HANDLE), ("wParam", wintypes.WPARAM)]

    _u.DefWindowProcW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    _u.DefWindowProcW.restype = LRESULT
    _u.RegisterClassW.argtypes = (ctypes.POINTER(WNDCLASSW),)
    _u.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                   wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID)
    _u.CreateWindowExW.restype = wintypes.HWND
    _u.DestroyWindow.argtypes = (wintypes.HWND,)
    _u.RegisterRawInputDevices.argtypes = (ctypes.POINTER(RAWINPUTDEVICE), wintypes.UINT,
                                           wintypes.UINT)
    _u.GetRawInputData.argtypes = (wintypes.HANDLE, wintypes.UINT, wintypes.LPVOID,
                                   ctypes.POINTER(wintypes.UINT), wintypes.UINT)
    _u.GetRawInputData.restype = wintypes.UINT
    WM_INPUT, RID_INPUT, RIM_TYPEMOUSE, RIDEV_INPUTSINK = 0x00FF, 0x10000003, 0, 0x00000100
    MOUSE_DOWN_FLAGS = 0x0001 | 0x0004 | 0x0010 | 0x0040 | 0x0100   # L, R, M, X1, X2 down
    HWND_MESSAGE = wintypes.HWND(-3)

    def _foreground():
        hwnd = _u.GetForegroundWindow()
        pid = wintypes.DWORD()
        tid = _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return hwnd, tid, pid.value

    def _char(vk: int, scan: int, tid: int, shift: bool, caps: bool) -> str:
        hkl = _u.GetKeyboardLayout(tid)
        state = (ctypes.c_ubyte * 256)()
        if shift:
            state[VK_SHIFT] = 0x80
        if caps:
            state[0x14] = 0x01
        buf = ctypes.create_unicode_buffer(8)
        n = _u.ToUnicodeEx(vk, scan, state, buf, 8, 0x4, hkl)  # 0x4: keep dead-key state
        return buf.value[:n] if n > 0 else ""

    def _backspace(times: int):
        for _ in range(times):
            _u.keybd_event(VK_BACK, 0x0E, 0, 0)
            _u.keybd_event(VK_BACK, 0x0E, 2, 0)
            time.sleep(0.004)
else:
    def _down(vk):
        return False

    def _foreground():
        return 0, 0, 0

    def _char(vk, scan, tid, shift, caps):
        return ""

    def _backspace(times):
        pass


class Expander:
    def __init__(self, on_fire, ignore_own_window: bool = True, accept_injected: bool = False):
        """on_fire(snippet_id) pastes the snippet (called in a worker thread).
        accept_injected is only for automated tests that type with keybd_event."""
        self.on_fire = on_fire
        self.ignore_own_window = ignore_own_window
        self.accept_injected = accept_injected
        self.words: dict[str, str] = {}   # normalized word -> snippet id
        self.word = ""
        self.busy = False
        self._hwnd = None
        self._own_pid = os.getpid()
        self._q: "queue.Queue" = queue.Queue(maxsize=500)
        self._hook_thread = None
        self._hook_tid = 0
        self._proc = None
        self._worker = None
        self.running = False

    def set_words(self, snippets) -> None:
        self.words = {norm(s.abbr): s.id for s in snippets if getattr(s, "abbr", "")}

    # ------------------------------------------------------------ start / stop
    def start(self) -> None:
        if self.running or sys.platform != "win32":
            return
        self.running = True
        if self._worker is None:
            self._worker = threading.Thread(target=self._work, name="expander", daemon=True)
            self._worker.start()
        ready = threading.Event()
        self._hook_thread = threading.Thread(target=self._hook_loop, args=(ready,),
                                             name="kbd-watch", daemon=True)
        self._hook_thread.start()
        ready.wait(3)

    def stop(self) -> None:
        if not self.running:
            return
        self.running = False
        self.word = ""
        if self._hook_tid:
            _u.PostThreadMessageW(self._hook_tid, 0x0012, 0, 0)   # WM_QUIT
            self._hook_tid = 0

    # ------------------------------------------------------------ hook thread
    def _hook_loop(self, ready):
        def proc(n_code, w_param, l_param):
            # keep this tiny: copy the key and pass it on immediately
            try:
                if n_code == 0 and w_param in (0x0100, 0x0104):      # WM_(SYS)KEYDOWN
                    k = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if not self.busy and (self.accept_injected or not k.flags & 0x10):
                        win = _down(VK_LWIN) or _down(VK_RWIN)
                        combo = _down(VK_CONTROL) or _down(VK_MENU) or win
                        self._q.put_nowait((k.vkCode, k.scanCode, _down(VK_SHIFT),
                                            bool(_u.GetKeyState(0x14) & 1), combo, win))
            except Exception:  # noqa: BLE001 - never let the hook fail
                pass
            return _u.CallNextHookEx(None, n_code, w_param, l_param)

        self._proc = HOOKPROC(proc)          # keep a reference or it gets collected
        hook = _u.SetWindowsHookExW(13, self._proc, _k.GetModuleHandleW(None), 0)  # WH_KEYBOARD_LL
        mouse_wnd = self._watch_clicks()
        msg = wintypes.MSG()
        _u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._hook_tid = _k.GetCurrentThreadId()
        ready.set()
        while _u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _u.TranslateMessage(ctypes.byref(msg))
            _u.DispatchMessageW(ctypes.byref(msg))
        if hook:
            _u.UnhookWindowsHookEx(hook)
        if mouse_wnd:
            _u.DestroyWindow(mouse_wnd)

    def _watch_clicks(self):
        """A mouse click moves the cursor inside the document, so the remembered
        word must start fresh. Uses Raw Input on a hidden message-only window."""
        try:
            hdr_size = ctypes.sizeof(RAWINPUTHEADER)

            def wndproc(hwnd, msg, w_param, l_param):
                if msg == WM_INPUT:
                    try:
                        size = wintypes.UINT(0)
                        _u.GetRawInputData(l_param, RID_INPUT, None, ctypes.byref(size), hdr_size)
                        buf = ctypes.create_string_buffer(size.value)
                        if _u.GetRawInputData(l_param, RID_INPUT, buf, ctypes.byref(size),
                                              hdr_size) == size.value:
                            hdr = RAWINPUTHEADER.from_buffer_copy(buf.raw[:hdr_size])
                            if hdr.dwType == RIM_TYPEMOUSE:
                                # RAWMOUSE: usFlags (2) + padding (2) + usButtonFlags (2)
                                flags = int.from_bytes(buf.raw[hdr_size + 4:hdr_size + 6], "little")
                                if flags & MOUSE_DOWN_FLAGS and not self.busy:
                                    self._q.put_nowait(("click",))
                    except Exception:  # noqa: BLE001
                        pass
                return _u.DefWindowProcW(hwnd, msg, w_param, l_param)

            self._wndproc = WNDPROC(wndproc)     # keep a reference
            inst = _k.GetModuleHandleW(None)
            wc = WNDCLASSW()
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = inst
            wc.lpszClassName = f"NPASTE_clicks_{id(self)}_{_k.GetCurrentThreadId()}"
            _u.RegisterClassW(ctypes.byref(wc))
            hwnd = _u.CreateWindowExW(0, wc.lpszClassName, None, 0, 0, 0, 0, 0,
                                      HWND_MESSAGE, None, inst, None)
            if not hwnd:
                return None
            rid = RAWINPUTDEVICE(1, 2, RIDEV_INPUTSINK, hwnd)     # generic desktop / mouse
            _u.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(rid))
            return hwnd
        except Exception:  # noqa: BLE001 - free shortcuts still work without it
            return None

    # ------------------------------------------------------------ worker thread
    def _work(self):
        while True:
            event = self._q.get()
            if event[0] == "click":
                self.word = ""               # the cursor moved: start a fresh word
                continue
            vk, scan, shift, caps, combo, win = event
            try:
                self._handle(vk, scan, shift, caps, combo, win)
            except Exception:  # noqa: BLE001
                self.word = ""

    def _handle(self, vk, scan, shift, caps, combo, win=False):
        """self.word holds the recent text of the current line (not just the
        current word), so that Backspace over a space brings the previous word
        back: typing «ادارية٢ », Backspace ×2, «١», Space still expands."""
        if not self.running or self.busy or not self.words:
            return
        hwnd, tid, pid = _foreground()
        if hwnd != self._hwnd:               # switched window: start fresh
            self._hwnd = hwnd
            self.word = ""
        if vk in VK_IGNORE or vk in VK_COMBO:
            # a modifier on its own (also Alt+Shift / Ctrl+Shift used to switch
            # the keyboard language in the middle of a word): keep the word
            return
        if win and vk == VK_SPACE:           # Win+Space: language switch too
            return
        if combo:                            # Ctrl/Alt/Win + a key: a shortcut, not typing
            self.word = ""
            return
        if vk in TRIGGERS:
            text = self.word
            word = text.split()[-1] if text and not text[-1].isspace() else ""
            sid = self.words.get(norm(word)) if word else None
            if sid is not None and not (self.ignore_own_window and pid == self._own_pid):
                self.word = ""
                self.busy = True
                try:
                    time.sleep(0.03)             # let the space reach the app first
                    _backspace(len(word) + 1)    # the word + the space/enter/tab
                    self.on_fire(sid)
                finally:
                    self.busy = False
                return
            sep = {VK_SPACE: " ", VK_TAB: "\t"}.get(vk)
            self.word = (text + sep)[-80:] if sep else ""   # Enter: new line, start fresh
            return
        if vk == VK_BACK:
            self.word = self.word[:-1]
            return
        ch = _char(vk, scan, tid, shift, caps)
        if ch and ch.isprintable():
            self.word = (self.word + ch)[-80:]
        else:                                # arrows, Esc, Home…: cursor moved
            self.word = ""
