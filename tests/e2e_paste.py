"""End-to-end checks on Windows, typing into a real focused text box:

1. keyboard shortcut  Ctrl+1         -> snippet pasted
2. free shortcut      "sh1" + Space  -> word replaced by the snippet

    python tests/e2e_paste.py
"""
import ctypes
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import keyboard  # noqa: E402
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

from npaste.expander import Expander  # noqa: E402
from npaste.keys import to_scan_codes  # noqa: E402
from npaste.paster import paste_text  # noqa: E402
from npaste.storage import Snippet  # noqa: E402

TEXT = "مديرية امن الافراد / القسم القانوني"
user32 = ctypes.windll.user32


def key(vk, scan, up=False):
    user32.keybd_event(vk, scan, 2 if up else 0, 0)
    time.sleep(0.03)


def tap(vk, scan):
    key(vk, scan)
    key(vk, scan, True)


def press_ctrl_1():
    key(0x11, 0x1D); tap(0x31, 0x02); key(0x11, 0x1D, True)


def type_sh1_space():
    tap(0x53, 0x1F); tap(0x48, 0x23); tap(0x31, 0x02); tap(0x20, 0x39)


def main():
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    box = QLineEdit()
    box.resize(500, 40)
    box.show()
    box.raise_()
    box.activateWindow()
    box.setFocus()

    fired = threading.Event()

    def on_hotkey():
        fired.set()
        threading.Thread(target=paste_text, args=(TEXT,), daemon=True).start()

    keyboard.add_hotkey(to_scan_codes("ctrl+1"), on_hotkey, suppress=True)
    exp = Expander(ignore_own_window=False)
    exp.set_words([Snippet("t", TEXT, "", "sh1")])
    exp.start()

    results = {}
    steps = [
        (1500, lambda: threading.Thread(target=press_ctrl_1, daemon=True).start()),
        (5000, lambda: (results.__setitem__("hotkey", box.text()), box.clear())),
        (5500, lambda: threading.Thread(target=type_sh1_space, daemon=True).start()),
        (9500, lambda: (results.__setitem__("free", box.text()), app.quit())),
    ]
    for ms, fn in steps:
        QTimer.singleShot(ms, fn)
    app.exec()

    ok1 = fired.is_set() and results.get("hotkey") == TEXT
    ok2 = results.get("free") == TEXT
    print("hotkey fired:", fired.is_set(), "| text:", repr(results.get("hotkey")))
    print("free shortcut text:", repr(results.get("free")))
    print("E2E hotkey:", "PASS" if ok1 else "FAIL")
    print("E2E free shortcut:", "PASS" if ok2 else "FAIL")
    return 0 if ok1 and ok2 else 1


if __name__ == "__main__":
    sys.exit(main())
