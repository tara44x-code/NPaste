"""End-to-end check on Windows: press Ctrl+Alt+1 and expect the snippet to be
pasted into a focused text box (with the Arabic keyboard layout loaded too).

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

from npaste.keys import to_scan_codes  # noqa: E402
from npaste.paster import paste_text  # noqa: E402

TEXT = "مديرية امن الافراد / القسم القانوني"
user32 = ctypes.windll.user32


def key(vk, scan, up=False):
    user32.keybd_event(vk, scan, 2 if up else 0, 0)
    time.sleep(0.03)


def press_ctrl_alt_1():
    time.sleep(1.5)
    key(0x11, 0x1D); key(0x12, 0x38); key(0x31, 0x02)
    key(0x31, 0x02, True); key(0x12, 0x38, True); key(0x11, 0x1D, True)


def main():
    # load + activate Arabic (Iraq) layout to prove layout independence
    hkl = user32.LoadKeyboardLayoutW("00000801", 1)
    print("arabic layout handle:", hex(hkl or 0))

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

    keyboard.add_hotkey(to_scan_codes("ctrl+alt+1"), on_hotkey, suppress=True)
    threading.Thread(target=press_ctrl_alt_1, daemon=True).start()

    result = {}

    def check():
        result["text"] = box.text()
        app.quit()

    QTimer.singleShot(6000, check)
    app.exec()

    print("hotkey fired:", fired.is_set())
    print("box text:", repr(result.get("text")))
    ok = fired.is_set() and result.get("text") == TEXT
    print("E2E:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
