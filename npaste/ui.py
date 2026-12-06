"""Main window (PySide6 / Qt – full Arabic RTL support)."""
import os

import pyperclip
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout,
                               QMessageBox, QMenu, QScrollArea, QStackedWidget,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

from . import APP_NAME, REPO_URL, __version__
from . import theme as T
from .expander import Expander, norm
from .hotkeys import HotkeyManager
from .keys import pretty, validate
from .paster import paste_text
from .storage import Snippet, Store, data_dir
from .system import is_autostart_enabled, resource_path, set_autostart
from .widgets import (HotkeyBox, LineEdit, Segmented, SettingRow, SnippetItem, TextEdit,
                      button, label)


class MainWindow(QWidget):
    def __init__(self, store: Store, live: bool = True):
        """live=False: no global hotkeys / tray (used by the self-test)."""
        super().__init__()
        self.store = store
        self.live = live
        self.current_id: str | None = None
        self.pending_hotkey = ""
        self.items: dict[str, SnippetItem] = {}

        T.use(store.settings.get("theme", "neon"))
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setWindowTitle(f"{APP_NAME}  ·  لصق سريع")
        self.setWindowIcon(QIcon(resource_path("assets", "icon.ico")))
        self.resize(1080, 680)
        self.setMinimumSize(900, 580)

        self.hotkeys = HotkeyManager(self._on_hotkey)
        self.hotkeys.paused = bool(store.settings.get("paused"))
        self.expander = Expander()

        self._build()
        self.apply_theme()
        self.refresh_list()
        self.select(store.snippets[0].id if store.snippets else None)
        self.apply_hotkeys()

        self.tray = self._make_tray() if live else None
        for keys, slot in (("Ctrl+S", self.save), ("Ctrl+N", self.new)):
            QShortcut(QKeySequence(keys), self).activated.connect(slot)

    # ================================================================ layout
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 8)
        root.setSpacing(10)
        root.addLayout(self._header())
        line = QFrame()
        line.setObjectName("accentLine")
        line.setFixedHeight(2)
        root.addWidget(line)

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self._sidebar())        # RTL: first widget sits on the right
        body.addWidget(self._main_panel(), 1)
        root.addLayout(body, 1)

        foot = QHBoxLayout()
        self.status = label("", "status")
        foot.addWidget(self.status, 1)
        foot.addWidget(button("⚑  الإبلاغ عن مشكلة", "",
                              lambda: QDesktopServices.openUrl(QUrl(REPO_URL + "/issues"))))
        root.addLayout(foot)
        self._status_timer = QTimer(self, singleShot=True, timeout=lambda: self.status.setText(""))

    def _header(self):
        h = QHBoxLayout()
        logo = QWidget()
        logo.setLayoutDirection(Qt.LeftToRight)  # keep "N" + "PASTE" in Latin order
        lh = QHBoxLayout(logo)
        lh.setContentsMargins(0, 0, 0, 0)
        lh.setSpacing(0)
        lh.addWidget(label("N", "logoA"))
        lh.addWidget(label("PASTE", "logoB"))
        lh.addSpacing(8)
        lh.addWidget(label(f"v{__version__}", "version"), 0, Qt.AlignBottom)
        h.addWidget(logo)
        h.addStretch(1)
        h.addWidget(label("الاختصارات", "label"))
        self.state_seg = Segmented(["شغالة", "متوقفة"])
        self.state_seg.set_index(1 if self.hotkeys.paused else 0)
        self.state_seg.changed.connect(lambda i: self.set_paused(i == 1))
        h.addWidget(self.state_seg)
        return h

    def _sidebar(self):
        side = QFrame()
        side.setObjectName("panel")
        side.setFixedWidth(330)
        v = QVBoxLayout(side)
        v.setContentsMargins(14, 16, 14, 14)
        v.setSpacing(10)
        v.addWidget(label("المواضيع", "h2"))

        self.search = LineEdit()
        self.search.setPlaceholderText("🔍  بحث…")
        self.search.textChanged.connect(self.refresh_list)
        v.addWidget(self.search)

        self.list_host = QWidget()
        self.list_host.setAttribute(Qt.WA_StyledBackground, True)
        self.list_host.setStyleSheet("background: transparent;")
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 4, 0)
        self.list_lay.setSpacing(2)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.list_host)
        scroll.viewport().setAutoFillBackground(False)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(scroll, 1)

        v.addWidget(button("＋  موضوع جديد", "primary", self.new))
        self.item_group = QButtonGroup(self)
        self.item_group.setExclusive(True)
        return side

    def _main_panel(self):
        panel = QFrame()
        panel.setObjectName("panel")
        v = QVBoxLayout(panel)
        v.setContentsMargins(22, 14, 22, 18)
        v.setSpacing(8)

        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        self.tab_group = QButtonGroup(self)
        for i, name in enumerate(["الموضوع", "الإعدادات", "حول"]):
            b = button(name, "tab")
            b.setCheckable(True)
            self.tab_group.addButton(b, i)
            tabs.addWidget(b)
        tabs.addStretch(1)
        v.addLayout(tabs)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._editor_page())
        self.stack.addWidget(self._settings_page())
        self.stack.addWidget(self._about_page())
        self.tab_group.idClicked.connect(self.stack.setCurrentIndex)
        self.tab_group.button(0).setChecked(True)
        v.addWidget(self.stack, 1)
        return panel

    def _editor_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(6)

        v.addWidget(label("العنوان", "label"))
        self.title_edit = LineEdit()
        self.title_edit.setPlaceholderText("مثلاً: القسم القانوني")
        v.addWidget(self.title_edit)

        v.addSpacing(4)
        v.addWidget(label("النص اللي ينلصق", "label"))
        self.text_edit = TextEdit()
        self.text_edit.setPlaceholderText("اكتب أو الصق النص هنا (Ctrl+V أو كلك يمين ← لصق)")
        v.addWidget(self.text_edit, 1)

        v.addSpacing(4)
        v.addWidget(label("الاختصار الحر – تكتب الكلمة بأي برنامج وتضغط مسافة", "label"))
        self.abbr_edit = LineEdit()
        self.abbr_edit.setPlaceholderText("مثلاً: شعبة١")
        v.addWidget(self.abbr_edit)

        v.addSpacing(4)
        v.addWidget(label("اختصار الكيبورد (اختياري) – مثل Ctrl + 1", "label"))
        hk_row = QHBoxLayout()
        self.hotkey_box = HotkeyBox()
        self.hotkey_box.recording_changed.connect(self._on_recording)
        self.hotkey_box.captured.connect(self._on_captured)
        self.hotkey_box.rejected.connect(lambda m: self.flash(m, "DANGER"))
        hk_row.addWidget(self.hotkey_box, 1)
        hk_row.addWidget(button("مسح الاختصار", "", self._clear_hotkey))
        v.addLayout(hk_row)

        v.addSpacing(8)
        actions = QHBoxLayout()
        actions.addWidget(button("💾  حفظ", "primary", self.save))
        actions.addWidget(button("نسخ للحافظة", "second", self._copy_current))
        actions.addStretch(1)
        self.delete_btn = button("🗑  حذف", "danger", self.delete)
        actions.addWidget(self.delete_btn)
        v.addLayout(actions)
        return page

    def _settings_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(0)

        self.autostart_seg = Segmented(["لا", "نعم"])
        self.autostart_seg.set_index(1 if is_autostart_enabled() else 0)
        self.autostart_seg.changed.connect(self._set_autostart)
        v.addWidget(SettingRow("التشغيل وية الويندوز",
                               "البرنامج يفتح لحاله جنب الساعة من تشغل الجهاز", self.autostart_seg))

        self.theme_seg = Segmented(["نيون", "ذهبي"])
        self.theme_seg.set_index(1 if self.store.settings.get("theme") == "gold" else 0)
        self.theme_seg.changed.connect(lambda i: self.set_theme("gold" if i else "neon"))
        v.addWidget(SettingRow("الثيم", "ألوان الواجهة", self.theme_seg))

        v.addWidget(SettingRow("ملف المواضيع", data_dir(),
                               button("فتح المجلد", "", lambda: os.startfile(data_dir())
                                      if hasattr(os, "startfile") else None)))
        v.addStretch(1)
        return page

    def _about_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(0)
        v.addWidget(SettingRow("الإصدار", f"{APP_NAME} {__version__}", label("", "hint")))
        v.addWidget(SettingRow(
            "طريقة الاستخدام",
            "١- اكتب النص، واكتب له كلمة اختصار حر (مثل شعبة١) أو سجّل اختصار كيبورد.\n"
            "٢- اضغط حفظ.\n"
            "٣- بأي برنامج: اكتب الكلمة واضغط مسافة، أو اضغط اختصار الكيبورد.",
            label("", "hint")))
        v.addWidget(SettingRow("المشروع على GitHub", REPO_URL,
                               button("فتح", "", lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))))
        v.addStretch(1)
        return page

    # ================================================================ theme
    def apply_theme(self):
        QApplication.instance().setStyleSheet(T.qss())
        for w in self.findChildren(QWidget):
            w.update()

    def set_theme(self, name: str):
        T.use(name)
        self.store.settings["theme"] = name
        self.store.save()
        self.apply_theme()

    # ================================================================ list
    def refresh_list(self):
        for item in list(self.items.values()):
            self.item_group.removeButton(item)
            item.deleteLater()
        self.items.clear()
        while self.list_lay.count():
            it = self.list_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        q = self.search.text().strip().lower()
        shown = [s for s in self.store.snippets
                 if not q or q in s.title.lower() or q in s.text.lower()]
        for s in shown:
            item = SnippetItem(s)
            item.clicked.connect(lambda _=False, sid=s.id: self.select(sid))
            self.item_group.addButton(item)
            self.list_lay.addWidget(item)
            self.items[s.id] = item
        if not shown:
            empty = label("ماكو مواضيع" if not q else "ماكو نتائج", "hint")
            empty.setAlignment(Qt.AlignCenter)
            self.list_lay.addWidget(empty)
        self.list_lay.addStretch(1)
        self._mark_selected()

    def _mark_selected(self):
        item = self.items.get(self.current_id)
        if item:
            item.setChecked(True)
        else:  # nothing selected: uncheck all
            self.item_group.setExclusive(False)
            for b in self.item_group.buttons():
                b.setChecked(False)
            self.item_group.setExclusive(True)

    # ================================================================ editor
    def select(self, sid: str | None):
        s = self.store.get(sid)
        self.current_id = s.id if s else None
        self.title_edit.setText(s.title if s else "")
        self.text_edit.setPlainText(s.text if s else "")
        self.abbr_edit.setText(s.abbr if s else "")
        self.pending_hotkey = s.hotkey if s else ""
        self.hotkey_box.set_hotkey(self.pending_hotkey)
        self.delete_btn.setEnabled(bool(s))
        self.tab_group.button(0).setChecked(True)
        self.stack.setCurrentIndex(0)
        self._mark_selected()

    def new(self):
        self.select(None)
        self.title_edit.setFocus()
        self.flash("موضوع جديد – اكتب العنوان والنص واضغط حفظ", "ACCENT")

    def save(self):
        title = self.title_edit.text().strip()
        text = self.text_edit.toPlainText()
        if not text.strip():
            self.flash("النص فارغ، اكتب شي أولاً", "DANGER")
            return
        if not title:
            title = text.strip().splitlines()[0][:40]
        if self.pending_hotkey:
            other = self.store.find_by_hotkey(self.pending_hotkey, exclude_id=self.current_id)
            if other:
                self.flash(f"الاختصار مستخدم بموضوع «{other.title}»", "DANGER")
                return
        abbr = self.abbr_edit.text().strip()
        if abbr:
            if any(ch.isspace() for ch in abbr):
                self.flash("الاختصار الحر لازم يكون كلمة وحدة بدون مسافات", "DANGER")
                return
            other = self.store.find_by_abbr(abbr, exclude_id=self.current_id)
            if other:
                self.flash(f"الكلمة «{abbr}» مستخدمة بموضوع «{other.title}»", "DANGER")
                return
        s = Snippet(title, text, self.pending_hotkey, abbr)
        if self.current_id:
            s.id = self.current_id
        self.store.upsert(s)
        self.current_id = s.id
        self.refresh_list()
        self.delete_btn.setEnabled(True)
        self.apply_hotkeys()
        how = "   ".join(x for x in (f"«{abbr}» + مسافة" if abbr else "", pretty(s.hotkey)) if x)
        self.flash(f"✓ تم الحفظ   {how}", "GOOD")

    def delete(self):
        s = self.store.get(self.current_id)
        if not s:
            return
        box = QMessageBox(self)
        box.setWindowTitle("تأكيد الحذف")
        box.setText(f"متأكد تريد تحذف «{s.title}»؟")
        yes = box.addButton("حذف", QMessageBox.DestructiveRole)
        box.addButton("إلغاء", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not yes:
            return
        self.store.delete(s.id)
        self.apply_hotkeys()
        self.current_id = None
        self.refresh_list()
        self.select(self.store.snippets[0].id if self.store.snippets else None)
        self.flash("تم الحذف", "MUTED")

    def _copy_current(self):
        pyperclip.copy(self.text_edit.toPlainText())
        self.flash("انسخ للحافظة ✓", "ACCENT3")

    def _clear_hotkey(self):
        self.pending_hotkey = ""
        self.hotkey_box.set_hotkey("")

    # ================================================================ hotkeys
    def _on_recording(self, on: bool):
        if on:
            self.hotkeys.clear()   # so existing hotkeys don't fire while recording
        else:
            QTimer.singleShot(0, self.apply_hotkeys)

    def _on_captured(self, hk: str):
        err = validate(hk)
        other = self.store.find_by_hotkey(hk, exclude_id=self.current_id)
        if err:
            self.flash(err, "DANGER")
        elif other:
            self.flash(f"«{pretty(hk)}» مستخدم بموضوع «{other.title}»", "DANGER")
        else:
            self.pending_hotkey = hk
            self.hotkey_box.set_hotkey(hk)
            self.flash(f"الاختصار {pretty(hk)} – اضغط حفظ", "ACCENT2")

    def apply_hotkeys(self):
        if not self.live:
            return
        self.expander.set_words(self.store.snippets)
        if self.hotkeys.paused:
            self.expander.stop()
        else:
            self.expander.start()
        failed = self.hotkeys.register_all(self.store.snippets)
        if failed:
            self.flash("ما كدرت أسجل: " + "، ".join(s.title for s in failed), "DANGER")

    def _on_hotkey(self, sid: str):  # worker thread – no Qt calls here
        s = self.store.get(sid)
        if s:
            paste_text(s.text)

    def set_paused(self, paused: bool):
        self.hotkeys.paused = paused
        self.store.settings["paused"] = paused
        self.store.save()
        self.apply_hotkeys()
        self.state_seg.set_index(1 if paused else 0)
        if self.tray:
            self.pause_action.setChecked(paused)
        self.flash("⏸  الاختصارات متوقفة" if paused else "▶  الاختصارات شغالة",
                   "MUTED" if paused else "GOOD")

    def _set_autostart(self, i: int):
        try:
            set_autostart(i == 1)
            self.flash("تم ✓", "GOOD")
        except OSError as e:
            self.flash(f"ما كدرت أغير الإعداد: {e}", "DANGER")

    # ================================================================ status
    def flash(self, msg: str, color: str = "MUTED", ms: int = 4000):
        self.status.setText(msg)
        self.status.setStyleSheet(f"color: {T.C.get(color, color)};")
        self._status_timer.start(ms)

    # ================================================================ tray
    def _make_tray(self):
        tray = QSystemTrayIcon(QIcon(resource_path("assets", "icon.png")), self)
        tray.setToolTip(APP_NAME)
        menu = QMenu()
        menu.setLayoutDirection(Qt.RightToLeft)
        open_a = QAction("فتح NPASTE", menu, triggered=self.show_window)
        self.pause_action = QAction("إيقاف مؤقت", menu, checkable=True)
        self.pause_action.setChecked(self.hotkeys.paused)
        self.pause_action.toggled.connect(
            lambda on: on != self.hotkeys.paused and self.set_paused(on))
        quit_a = QAction("خروج", menu, triggered=self.quit_app)
        menu.addAction(open_a)
        menu.addAction(self.pause_action)
        menu.addSeparator()
        menu.addAction(quit_a)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: self.show_window()
                               if reason in (QSystemTrayIcon.Trigger,
                                             QSystemTrayIcon.DoubleClick) else None)
        tray.show()
        self._tray_menu = menu
        return tray

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        if not self.tray:
            return super().closeEvent(e)
        e.ignore()
        self.hide()
        if not self.store.settings.get("tray_hint_shown"):
            self.tray.showMessage(APP_NAME, "البرنامج بعده شغال جنب الساعة، والاختصارات تشتغل.",
                                  QSystemTrayIcon.Information, 4000)
            self.store.settings["tray_hint_shown"] = True
            self.store.save()

    def quit_app(self):
        self.hotkeys.clear()
        self.expander.stop()
        if self.tray:
            self.tray.hide()
        QApplication.instance().quit()
