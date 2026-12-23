"""End-to-end checks on Windows, typing into real focused text boxes.

1. keyboard shortcut  Ctrl+1         -> snippet pasted
2. free shortcut      "sh1" + Space  -> word replaced by the snippet
3. {cursor} marker                   -> caret ends up at the marker
4. formatted paste                   -> bold survives into a rich editor
5. focus switching (quick palette)   -> another window can be brought to front
6. keyboard health                   -> 300 fast keys arrive unchanged, no key stuck

    python tests/e2e_paste.py
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import ctypes
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import npaste.qt  # noqa: E402,F401
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QTextEdit  # noqa: E402

from npaste.expander import Expander  # noqa: E402
from npaste.hotkeys import HotkeyManager  # noqa: E402
from npaste.paster import paste, paste_clip  # noqa: E402
from npaste.storage import Snippet  # noqa: E402
from npaste.system import ensure_foreground, force_foreground, get_foreground  # noqa: E402

TEXT = "مديرية امن الافراد / القسم القانوني"
user32 = ctypes.windll.user32


def key(vk, scan, up=False):
    user32.keybd_event(vk, scan, 2 if up else 0, 0)
    time.sleep(0.03)


def tap(vk, scan):
    key(vk, scan)
    key(vk, scan, True)


def title(hwnd):
    buf = ctypes.create_unicode_buffer(200)
    user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 200)
    return buf.value


_notepad = {}


def start_notepad():
    import subprocess
    _notepad["p"] = subprocess.Popen(["notepad.exe"])


def notepad_hwnd():
    if "hwnd" not in _notepad:
        found = []
        proc_t = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def cb(hwnd, _):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
            if pid.value == _notepad["p"].pid and user32.IsWindowVisible(ctypes.c_void_p(hwnd)):
                found.append(hwnd)
            return True
        user32.EnumWindows(proc_t(cb), 0)
        _notepad["hwnd"] = found[0] if found else 0
    return _notepad["hwnd"]


_samples = []


def sample_fg():
    t0 = time.time()
    last = None
    while time.time() - t0 < 0.6:
        w = title(get_foreground()) or str(get_foreground())
        if w != last:
            _samples.append((round(time.time() - t0, 3), w))
            last = w
        time.sleep(0.01)


def click(widget):
    """Real left click (injected) in the middle of a Qt widget."""
    p = widget.mapToGlobal(widget.rect().center())
    ratio = widget.devicePixelRatioF()
    user32.SetCursorPos(int(p.x() * ratio), int(p.y() * ratio))
    time.sleep(0.05)
    user32.mouse_event(0x0002, 0, 0, 0, 0)   # left down
    user32.mouse_event(0x0004, 0, 0, 0, 0)   # left up
    time.sleep(0.15)


def bg(fn, *a):
    threading.Thread(target=fn, args=a, daemon=True).start()


def _thread_error(args):
    print("THREAD ERROR:", args.exc_type.__name__, args.exc_value, flush=True)


threading.excepthook = _thread_error
os.environ["NPASTE_DEBUG"] = "1"


def main():
    # old (non-Unicode) programs read CF_TEXT: Arabic must be there in cp1256
    from npaste.clipboard import set_clipboard
    set_clipboard(TEXT)
    user32.OpenClipboard(None)
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalLock.argtypes = (ctypes.c_void_p,)
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = (ctypes.c_void_p,)
    h = user32.GetClipboardData(1)
    ansi = ctypes.string_at(kernel32.GlobalLock(h)); kernel32.GlobalUnlock(h)
    h = user32.GetClipboardData(16)
    lcid = int.from_bytes(ctypes.string_at(kernel32.GlobalLock(h), 4), "little")
    kernel32.GlobalUnlock(h)
    user32.CloseClipboard()
    ansi_ok = ansi == TEXT.encode("cp1256") and lcid == 0x0801

    # exact copy: every format (also custom ones) must survive capture/restore
    from npaste.clipboard import capture_clipboard, cf_html, restore_clipboard
    original = [("", 13, "CLIPTEXT\0".encode("utf-16-le")),
                ("HTML Format", 0, cf_html("<p>x <b>BOLDCLIP</b></p>") + b"\0"),
                ("NPASTE Test Format", 0, bytes(range(256)) * 4)]
    restore_clipboard(original)
    clip_cap = capture_clipboard()
    names = {n or str(f): d for n, f, d in clip_cap}
    clip_roundtrip = (names.get("NPASTE Test Format") == bytes(range(256)) * 4
                      and "HTML Format" in names and "13" in names)
    print("captured formats:", [n or f for n, f, _ in clip_cap])
    print("CF_TEXT bytes ok:", ansi == TEXT.encode("cp1256"), "| CF_LOCALE:", hex(lcid))

    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    box = QLineEdit()
    box.setWindowTitle("box")
    box.resize(500, 40)
    rich = QTextEdit()
    rich.setWindowTitle("rich")
    rich.resize(500, 200)
    rich.move(0, 300)
    rich.show()
    box.show()

    def focus(w):
        w.raise_()
        w.activateWindow()
        force_foreground(int(w.winId()))
        w.setFocus()

    snip = Snippet("t", TEXT, "ctrl+1", "sh1")
    hk = HotkeyManager(lambda sid: paste(TEXT))
    failed = hk.register_all([snip])
    print("hotkey registration failed for:", failed)
    exp = Expander(lambda sid: paste(TEXT), ignore_own_window=False, accept_injected=True)
    exp.set_words([snip])
    exp.start()

    letters = "abcdefghijklmnopqrstuvwxyz" * 12   # 312 keys, typed fast
    def type_fast():
        for ch in letters[:300]:
            vk = ord(ch.upper())
            sc = user32.MapVirtualKeyW(vk, 0)
            user32.keybd_event(vk, sc, 0, 0)
            user32.keybd_event(vk, sc, 2, 0)
            time.sleep(0.002)

    r = {}
    start_notepad()
    steps = [
        (500, lambda: focus(box)),
        (1500, lambda: bg(lambda: (key(0x11, 0x1D), tap(0x31, 0x02), key(0x11, 0x1D, True)))),
        (5000, lambda: (r.__setitem__("hotkey", box.text()), box.clear())),
        (5500, lambda: bg(lambda: (tap(0x53, 0x1F), tap(0x48, 0x23), tap(0x31, 0x02),
                                   tap(0x20, 0x39)))),
        (9500, lambda: (r.__setitem__("free", box.text()), box.clear())),
        # typo fix: "sh2" Space, Backspace x2, "1", Space -> still expands
        (9700, lambda: bg(lambda: (tap(0x53, 0x1F), tap(0x48, 0x23), tap(0x32, 0x03),
                                   tap(0x20, 0x39), tap(0x08, 0x0E), tap(0x08, 0x0E),
                                   tap(0x31, 0x02), tap(0x20, 0x39)))),
        (13300, lambda: (r.__setitem__("typo", box.text()), box.clear())),
        # switching the keyboard language mid-word (Alt+Shift) must not lose the word
        (13350, lambda: bg(lambda: (tap(0x53, 0x1F), tap(0x48, 0x23),
                                    key(0xA4, 0x38), key(0xA0, 0x2A), key(0xA0, 0x2A, True),
                                    key(0xA4, 0x38, True),
                                    tap(0x31, 0x02), tap(0x20, 0x39)))),
        (16000, lambda: (r.__setitem__("layout", box.text()), box.clear())),
        # "abc" (no space) -> mouse click inside the box -> "sh1" Space: must expand
        (16050, lambda: bg(lambda: (tap(0x41, 0x1E), tap(0x42, 0x30), tap(0x43, 0x2E),
                                    click(box), tap(0x53, 0x1F), tap(0x48, 0x23),
                                    tap(0x31, 0x02), tap(0x20, 0x39)))),
        (19000, lambda: (r.__setitem__("click", box.text()), box.clear())),
        (19100, lambda: bg(paste, "ab{cursor}cd")),
        (21600, lambda: (r.__setitem__("cursor", (box.text(), box.cursorPosition())))),
        (22100, lambda: focus(rich)),
        (22600, lambda: bg(paste, "x", "<html><body><p>normal <b>BOLD</b></p></body></html>")),
        (25100, lambda: r.__setitem__("rich", rich.toHtml())),
        (25300, lambda: focus(box)),
        # quick-search palette case: bring ANOTHER program (Notepad) to the front
        (25900, lambda: (r.__setitem__("fg_call", force_foreground(notepad_hwnd())),
                         bg(sample_fg))),
        (26500, lambda: bg(lambda: r.__setitem__("fg_ensure", ensure_foreground(notepad_hwnd())))),
        (27700, lambda: (r.__setitem__("fg_after", get_foreground() == notepad_hwnd()),
                         r.__setitem__("fg_who", title(get_foreground())))),
        (28300, lambda: (focus(box), box.clear())),
        (28900, lambda: bg(type_fast)),
        (33700, lambda: (r.__setitem__("typed", box.text()),
                         r.__setitem__("stuck", [n for n, vk in (("Ctrl", 0x11), ("Alt", 0x12),
                                                ("Shift", 0x10), ("Win", 0x5B))
                                                 if user32.GetAsyncKeyState(vk) & 0x8000]))),
        # exact copy («نسخة طبق الأصل»): capture -> clipboard changes -> paste the copy
        (33900, lambda: (set_clipboard("something else"), focus(rich), rich.clear())),
        (34500, lambda: bg(paste_clip, clip_cap)),
        (37000, lambda: (r.__setitem__("clip", rich.toHtml()), app.quit())),
    ]
    # PreciseTimer: by default Qt lets timers over 2 s drift by up to 5 %,
    # which can run neighbouring steps out of order
    timers = []
    for ms, fn in steps:
        t = QTimer(app)
        t.setTimerType(Qt.PreciseTimer)
        t.setSingleShot(True)
        t.timeout.connect(fn)
        t.start(ms)
        timers.append(t)
    npaste.qt.qexec(app)

    checks = {
        "hotkey Ctrl+1": r.get("hotkey") == TEXT,
        "free shortcut": r.get("free") == TEXT,
        "free shortcut after fixing a typo": r.get("typo") == TEXT,
        "free shortcut across a language switch": r.get("layout") == TEXT,
        "free shortcut after a mouse click": TEXT in r.get("click", "")
        and "sh1" not in r.get("click", ""),
        "cursor marker": r.get("cursor") == ("abcd", 2),
        "formatted paste": "BOLD" in r.get("rich", "") and "font-weight:" in r.get("rich", ""),
        "focus switch to another program": bool(r.get("fg_after")),
        "300 fast keys unchanged": r.get("typed") == letters[:300],
        "no stuck keys": r.get("stuck") == [],
        "Arabic for old programs (CF_TEXT)": ansi_ok,
        "exact copy keeps every format": clip_roundtrip,
        "exact copy pastes (bold kept)": "BOLDCLIP" in r.get("clip", "")
        and "font-weight:" in r.get("clip", "").split("BOLDCLIP")[0][-120:],
    }
    print("results:", {k: (v if k not in ("rich", "typed", "clip") else v[-160:]) for k, v in r.items()})
    print("focus timeline after switch:", _samples)
    if "p" in _notepad:
        _notepad["p"].kill()
    for name, ok in checks.items():
        print(f"E2E {name}:", "PASS" if ok else "FAIL")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
