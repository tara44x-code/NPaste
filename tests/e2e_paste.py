"""End-to-end checks on Windows, typing into real focused text boxes.

1. keyboard shortcut  Ctrl+1         -> snippet pasted
2. free shortcut      "sh1" + Space  -> word replaced by the snippet
3. {cursor} marker                   -> caret ends up at the marker
4. formatted paste                   -> bold survives into a rich editor
5. focus switching (quick palette)   -> another window can be brought to front

    python tests/e2e_paste.py
"""
import ctypes
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import npaste.qt  # noqa: E402,F401
import keyboard  # noqa: E402
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QTextEdit  # noqa: E402

from npaste.expander import Expander  # noqa: E402
from npaste.keys import to_scan_codes  # noqa: E402
from npaste.paster import paste  # noqa: E402
from npaste.storage import Snippet  # noqa: E402
from npaste.system import force_foreground, get_foreground  # noqa: E402

TEXT = "مديرية امن الافراد / القسم القانوني"
user32 = ctypes.windll.user32


def key(vk, scan, up=False):
    user32.keybd_event(vk, scan, 2 if up else 0, 0)
    time.sleep(0.03)


def tap(vk, scan):
    key(vk, scan)
    key(vk, scan, True)


def bg(fn, *a):
    threading.Thread(target=fn, args=a, daemon=True).start()


def main():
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
    keyboard.add_hotkey(to_scan_codes("ctrl+1"), lambda: bg(paste, TEXT), suppress=True)
    exp = Expander(lambda sid: paste(TEXT), ignore_own_window=False)
    exp.set_words([snip])
    exp.start()

    r = {}
    steps = [
        (500, lambda: focus(box)),
        (1500, lambda: bg(lambda: (key(0x11, 0x1D), tap(0x31, 0x02), key(0x11, 0x1D, True)))),
        (5000, lambda: (r.__setitem__("hotkey", box.text()), box.clear())),
        (5500, lambda: bg(lambda: (tap(0x53, 0x1F), tap(0x48, 0x23), tap(0x31, 0x02),
                                   tap(0x20, 0x39)))),
        (9500, lambda: (r.__setitem__("free", box.text()), box.clear())),
        (10000, lambda: bg(paste, "ab{cursor}cd")),
        (12500, lambda: (r.__setitem__("cursor", (box.text(), box.cursorPosition())))),
        (13000, lambda: focus(rich)),
        (13500, lambda: bg(paste, "x", "<html><body><p>normal <b>BOLD</b></p></body></html>")),
        (16000, lambda: r.__setitem__("rich", rich.toHtml())),
        (16200, lambda: focus(box)),
        (16800, lambda: (r.__setitem__("fg_before", get_foreground() == int(box.winId())),
                         force_foreground(int(rich.winId())))),
        (17400, lambda: (r.__setitem__("fg_after", get_foreground() == int(rich.winId())),
                         app.quit())),
    ]
    for ms, fn in steps:
        QTimer.singleShot(ms, fn)
    npaste.qt.qexec(app)

    checks = {
        "hotkey Ctrl+1": r.get("hotkey") == TEXT,
        "free shortcut": r.get("free") == TEXT,
        "cursor marker": r.get("cursor") == ("abcd", 2),
        "formatted paste": "BOLD" in r.get("rich", "") and "font-weight:" in r.get("rich", ""),
        "focus switch": bool(r.get("fg_after")),
    }
    print("results:", {k: (v if k != "rich" else v[-300:]) for k, v in r.items()})
    for name, ok in checks.items():
        print(f"E2E {name}:", "PASS" if ok else "FAIL")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
