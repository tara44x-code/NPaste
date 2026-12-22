"""NPASTE – entry point.

    python main.py                    normal run
    python main.py --tray             start hidden next to the clock (used at Windows startup)
    python main.py --selftest DIR     builds the UI, checks the logic, saves screenshots
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import os
import sys
import tempfile


import npaste.qt  # noqa: E402,F401  - picks PySide6 (64-bit) or PySide2 (32-bit)


def _app():
    import glob

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from npaste.system import resource_path
    app = QApplication(sys.argv)
    app.setApplicationName("NPASTE")
    app.setLayoutDirection(Qt.RightToLeft)   # Arabic UI
    for f in glob.glob(resource_path("assets", "fonts", "*.ttf")):
        QFontDatabase.addApplicationFont(f)  # bundled fonts (e.g. Aref Ruqaa)
    return app


def _logic_checks():
    from datetime import datetime

    from npaste.clipboard import cf_html, qt_html_to_fragment
    from npaste.expander import norm
    from npaste.keys import normalize, to_vk_mods, validate
    from npaste.textvars import render

    assert normalize("Alt + CTRL + 1") == "ctrl+alt+1"
    assert to_vk_mods("ctrl+alt+1") == (0x3, 0x31)
    assert to_vk_mods("ctrl+alt+space") == (0x3, 0x20)
    assert to_vk_mods("ctrl+shift+f5") == (0x6, 0x74)
    assert to_vk_mods("ctrl+a") == (0x2, 0x41)
    assert validate("shift+a") and validate("ctrl+v") and not validate("ctrl+alt+5")
    assert norm("شعبة١") == norm("شعبة1") == "شعبة1"

    now = datetime(2026, 12, 7, 14, 5)
    t, h, back, rtl = render("الى / {هنا}\nبتاريخ {التاريخ} {الوقت} {اليوم}", None, now)
    assert t == "الى / \nبتاريخ 7/12/2026 2:05 م الاثنين", t
    assert back == len("\nبتاريخ 7/12/2026 2:05 م الاثنين") and rtl
    t, h, back, rtl = render("ab{cursor}cd", "<b>ab{cursor}cd</b>", now)
    assert (t, h, back, rtl) == ("abcd", "<b>abcd</b>", 2, False)

    frag = qt_html_to_fragment("<html><body style='x'><p><b>نص</b></p></body></html>")
    assert frag == '<div dir="rtl"><p><b>نص</b></p></div>', frag
    raw = cf_html(frag)
    head = raw.decode("utf-8")
    sf = int(head.split("StartFragment:")[1][:10])
    ef = int(head.split("EndFragment:")[1][:10])
    assert raw[sf:ef].decode("utf-8") == frag
    # exact copies + templates
    import zipfile

    from npaste.clipboard import clip_html, clip_text, deserialize_clip, serialize_clip
    from npaste.templates import fill_docx
    items = [("", 13, "نص\0".encode("utf-16-le")),
             ("HTML Format", 0, cf_html("<b>عريض</b>") + b"\0"), ("X", 49999, b"\x00\x01")]
    assert deserialize_clip(serialize_clip(items)) == items
    assert clip_text(items) == "نص" and clip_html(items) == "<b>عريض</b>"
    tmp = tempfile.mkdtemp()
    src, dst = os.path.join(tmp, "t.docx"), os.path.join(tmp, "o.dotx")
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("[Content_Types].xml", '<Types><Override ContentType="application/vnd.'
                   'openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("word/document.xml", "<w:p><w:r><w:t>{التا</w:t></w:r><w:r><w:t>ريخ}</w:t>"
                   "</w:r></w:p>")
    assert fill_docx(src, dst, {"{التاريخ}": "7/12/2026"}) == 1
    with zipfile.ZipFile(dst) as z:
        assert "7/12/2026" in z.read("word/document.xml").decode()
        assert b"template.main" in z.read("[Content_Types].xml")

    from npaste.system import _launch_command
    assert _launch_command().endswith("--tray"), _launch_command()
    from npaste.qt import QT6
    print("Qt binding:", "PySide6 / Qt 6" if QT6 else "PySide2 / Qt 5", "| 64-bit" if sys.maxsize > 2**32 else "| 32-bit")
    print("logic checks: OK")


def selftest(out_dir: str) -> int:
    os.environ["APPDATA"] = tempfile.mkdtemp()      # never touch real data
    os.makedirs(out_dir, exist_ok=True)
    app = _app()
    _logic_checks()

    from npaste.storage import Snippet, Store
    from npaste.ui import MainWindow

    store = Store()
    assert store.snippets == []                      # starts empty
    assert store.settings["cursor_keys"] == "right"
    a = Snippet("القسم القانوني", "مديرية امن الافراد / القسم القانوني\nبتاريخ {التاريخ}",
                "ctrl+1", "شعبة١", group="الكتب الرسمية")
    a.uses = 12
    a.last_used = 1765000000.0
    store.upsert(a)
    store.upsert(Snippet("ختام", "مع التقدير.", "", "ختام١", group="الكتب الرسمية"))
    store.upsert(Snippet("رقم الهاتف", "0770 000 0000", "ctrl+alt+9", "هاتف١"))

    # export / import / backup round trip
    exp = os.path.join(os.environ["APPDATA"], "export.json")
    assert store.export_to(exp) == 3
    other = Store(os.path.join(os.environ["APPDATA"], "other.json"))
    other.upsert(Snippet("x", "y", "ctrl+1", "شعبة1"))
    added, conflicts = other.import_from(exp)
    assert (added, conflicts) == (3, 2), (added, conflicts)
    store.daily_backup()
    assert store.list_backups(), "no backup made"
    print("storage checks: OK")

    win = MainWindow(store, live=False)
    win.show()
    win.select(a.id)
    win.text_edit.set_content(a.text, "", False)
    win.rich_seg.set_index(1)
    win._set_rich(True)
    cur = win.text_edit.textCursor()
    cur.setPosition(0)
    from PySide6.QtGui import QTextCursor
    cur.setPosition(6, QTextCursor.KeepAnchor)
    win.text_edit.setTextCursor(cur)
    win._fmt_bold()
    for _ in range(20):
        app.processEvents()
    ok = win.grab().save(os.path.join(out_dir, "1-editor.jpg"), quality=85)

    # exact-copy snippet
    from npaste.clipboard import cf_html as _cf, serialize_clip as _ser
    clip_items = [("", 13, "كتاب رسمي\0".encode("utf-16-le")),
                  ("HTML Format", 0, _cf('<p dir="rtl" align="center"><b>جمهورية العراق</b></p>'
                                         '<table border="1" dir="rtl"><tr><td>العدد</td>'
                                         '<td>التاريخ</td></tr></table>') + b"\0")]
    c = Snippet("كتاب رسمي", "كتاب رسمي", "", "كتاب١", group="الكتب الرسمية", kind="clip")
    c.clip = store.write_clip(c.id, _ser(clip_items))
    store.upsert(c)
    tpl = os.path.join(os.environ["APPDATA"], "قالب الكتاب.docx")
    with open(tpl, "wb") as fh:
        fh.write(b"PK")
    t = Snippet("قالب الكتاب", "", "", "قالب١", kind="template", template=tpl)
    store.upsert(t)
    win.refresh_list()
    win.select(c.id)
    for _ in range(20):
        app.processEvents()
    ok &= win.grab().save(os.path.join(out_dir, "5-clip.jpg"), quality=85)
    win.select(t.id)
    win.abbr_edit.setText("شعبة1")          # duplicate on purpose -> red warning
    for _ in range(20):
        app.processEvents()
    assert "مستخدمة" in win.abbr_warn.text()
    ok &= win.grab().save(os.path.join(out_dir, "6-template-dup.jpg"), quality=85)

    win.tab_group.button(1).click()
    for _ in range(10):
        app.processEvents()
    ok &= win.grab().save(os.path.join(out_dir, "2-settings.jpg"), quality=85)

    win.tab_group.button(2).click()
    for _ in range(30):
        app.processEvents()
    print("developer logo frames:", len(win.dev_logo.frames))
    assert len(win.dev_logo.frames) == 30
    ok &= win.grab().save(os.path.join(out_dir, "4-about.jpg"), quality=85)

    win.palette.open_for(0)
    win.palette.search.setText("شعبة")
    for _ in range(10):
        app.processEvents()
    ok &= win.palette.grab().save(os.path.join(out_dir, "3-palette.jpg"), quality=85)
    assert win.palette.list.count() == 1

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
    from npaste.system import refresh_autostart
    from npaste.ui import MainWindow
    app.setQuitOnLastWindowClosed(False)    # keep running in the tray
    refresh_autostart()
    win = MainWindow(Store())
    if "--tray" not in sys.argv:            # started by Windows: stay hidden in the tray
        win.show()
    from npaste.qt import qexec
    return qexec(app)


if __name__ == "__main__":
    sys.exit(main())
