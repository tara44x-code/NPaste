"""NPASTE – entry point.

    python main.py                    normal run
    python main.py --selftest out.jpg builds the window, saves a screenshot, exits
"""
import os
import sys
import tempfile


def _app():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    app.setApplicationName("NPASTE")
    app.setLayoutDirection(Qt.RightToLeft)   # Arabic UI
    return app


def selftest(out_path: str) -> int:
    os.environ["APPDATA"] = tempfile.mkdtemp()      # never touch real data
    app = _app()
    import keyboard
    from npaste.keys import normalize, to_scan_codes, validate
    from npaste.storage import Snippet, Store
    from npaste.ui import MainWindow

    assert normalize("Alt + CTRL + 1") == "ctrl+alt+1"
    assert to_scan_codes("ctrl+alt+1") == (29, 56, 2)
    # keyboard must see ONE combination of three keys held together
    parsed = keyboard.parse_hotkey_combinations(to_scan_codes("ctrl+alt+1"))
    print("hotkey parse:", parsed)
    assert parsed == (((2, 29, 56),),), parsed
    assert keyboard.parse_hotkey_combinations(to_scan_codes("ctrl+1")) == (((2, 29),),)
    assert validate("shift+a") and validate("ctrl+v") and not validate("ctrl+alt+5")

    store = Store()
    from npaste.expander import norm
    assert norm("شعبة١") == norm("شعبة1") == "شعبة1"
    assert store.snippets == []                      # starts empty
    store.upsert(Snippet("القسم القانوني", "مديرية امن الافراد / القسم القانوني", "ctrl+1", "شعبة١"))
    win = MainWindow(store, live=False)
    win.show()
    win.select(store.snippets[-1].id)
    for _ in range(20):
        app.processEvents()
    ok = win.grab().save(out_path, quality=85)
    print("selftest:", "OK" if ok else "screenshot failed")
    return 0 if ok else 1


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        return selftest(sys.argv[2])

    from npaste.system import acquire_single_instance
    app = _app()
    if not acquire_single_instance():
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(None, "NPASTE", "البرنامج شغال من قبل – شوف الأيقونة جنب الساعة.")
        return 0

    from npaste.storage import Store
    from npaste.ui import MainWindow
    app.setQuitOnLastWindowClosed(False)    # keep running in the tray
    win = MainWindow(Store())
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
