"""Main window (PySide6 / Qt – full Arabic RTL support)."""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import os
import threading
import time

from .qt import WEIGHT_BOLD, WEIGHT_NORMAL, qexec  # noqa: I001 - before PySide6

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QIcon, QKeySequence,
                           QShortcut, QTextCharFormat)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QColorDialog, QComboBox,
                               QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog,
                               QMenu, QMessageBox, QScrollArea, QStackedWidget,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

from . import APP_NAME, DEVELOPER, REPO_URL, __version__
from . import theme as T
from .clipboard import (capture_clipboard, clip_html, clip_text, deserialize_clip, get_text,
                        qt_html_to_fragment, restore_clipboard, serialize_clip, set_clipboard)
from .expander import Expander
from .hotkeys import HotkeyManager
from .keys import pretty, validate
from .palette import Palette
from .paster import paste, paste_clip
from .storage import Snippet, Store, data_dir
from .system import (ensure_foreground, force_foreground, get_foreground, is_autostart_enabled, resource_path,
                     set_autostart)
from .templates import TEMPLATE_EXTS, open_template
from .textvars import MENU as VAR_MENU
from .widgets import (DeveloperLogo, HotkeyBox, LineEdit, Segmented, SettingRow, SnippetItem, TextEdit,
                      button, label)

SORTS = [("usage", "الأكثر استخدام"), ("title", "الأبجدي"), ("new", "الأحدث")]
ALL_GROUPS = "كل المجموعات"
NO_GROUP = "بدون مجموعة"


class Bridge(QObject):
    """Signals let worker threads (hotkeys / typing) talk to the Qt thread safely."""
    used = Signal(str)
    open_palette = Signal(int)
    error = Signal(str)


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
        self.resize(1120, 720)
        self.setMinimumSize(940, 620)

        self.bridge = Bridge()
        self.bridge.used.connect(self._on_used)
        self.bridge.open_palette.connect(self.open_palette)
        self.bridge.error.connect(lambda m: self.flash(m, "DANGER", 8000))
        self.hotkeys = HotkeyManager(self._paste_snippet)
        self.hotkeys.paused = bool(store.settings.get("paused"))
        self.expander = Expander(self._paste_snippet)
        self.palette = Palette(store)
        self.palette.chosen.connect(self._palette_chosen)

        self._build()
        self.apply_theme()
        self.refresh_groups()
        self.refresh_list()
        self.select(self._visible_ids()[0] if self._visible_ids() else None)
        self.apply_hotkeys()

        self.tray = self._make_tray() if live else None
        if live:
            # Windows silently drops a keyboard hook that was ever too slow;
            # re-installing it now and then keeps free shortcuts reliable.
            self._hook_refresh = QTimer(self, interval=10 * 60 * 1000,
                                        timeout=self._refresh_hook)
            self._hook_refresh.start()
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
        self.palette_btn = button("", "second", lambda: self.open_palette(0))
        h.addWidget(self.palette_btn)
        h.addSpacing(10)
        h.addWidget(label("الاختصارات", "label"))
        self.state_seg = Segmented(["شغالة", "متوقفة"])
        self.state_seg.set_index(1 if self.hotkeys.paused else 0)
        self.state_seg.changed.connect(lambda i: self.set_paused(i == 1))
        h.addWidget(self.state_seg)
        return h

    def _sidebar(self):
        side = QFrame()
        side.setObjectName("panel")
        side.setFixedWidth(340)
        v = QVBoxLayout(side)
        v.setContentsMargins(14, 16, 14, 14)
        v.setSpacing(8)
        v.addWidget(label("المواضيع", "h2"))

        self.search = LineEdit()
        self.search.setPlaceholderText("🔍  بحث…")
        self.search.textChanged.connect(self.refresh_list)
        v.addWidget(self.search)

        filters = QHBoxLayout()
        self.group_filter = QComboBox()
        self.group_filter.currentIndexChanged.connect(self.refresh_list)
        self.sort_combo = QComboBox()
        for key, name in SORTS:
            self.sort_combo.addItem(name, key)
        self.sort_combo.setCurrentIndex(
            max(0, [k for k, _ in SORTS].index(self.store.settings.get("sort", "usage"))))
        self.sort_combo.currentIndexChanged.connect(self._sort_changed)
        filters.addWidget(self.group_filter, 1)
        filters.addWidget(self.sort_combo, 1)
        v.addLayout(filters)

        self.list_host = QWidget()
        self.list_host.setAttribute(Qt.WA_StyledBackground, True)
        self.list_host.setObjectName("listHost")
        self.list_host.setStyleSheet("#listHost { background: transparent; }")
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
        self.stack.addWidget(self._scroll(self._settings_page()))
        self.stack.addWidget(self._scroll(self._about_page()))
        self.tab_group.idClicked.connect(self.stack.setCurrentIndex)
        self.tab_group.button(0).setChecked(True)
        v.addWidget(self.stack, 1)
        return panel

    @staticmethod
    def _scroll(page):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page.setObjectName("scrollPage")
        page.setAttribute(Qt.WA_StyledBackground, True)
        page.setStyleSheet("#scrollPage { background: transparent; }")
        area.setWidget(page)
        area.viewport().setAutoFillBackground(False)
        return area

    def _editor_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(6)

        top = QGridLayout()
        top.setHorizontalSpacing(12)
        top.setVerticalSpacing(4)
        top.addWidget(label("العنوان", "label"), 0, 0)
        top.addWidget(label("المجموعة", "label"), 0, 1)
        self.title_edit = LineEdit()
        self.title_edit.setPlaceholderText("مثلاً: القسم القانوني")
        top.addWidget(self.title_edit, 1, 0)
        self.group_edit = QComboBox()
        self.group_edit.setEditable(True)
        self.group_edit.setInsertPolicy(QComboBox.NoInsert)
        self.group_edit.lineEdit().setPlaceholderText(NO_GROUP)
        self.group_edit.setMinimumWidth(200)
        top.addWidget(self.group_edit, 1, 1)
        top.setColumnStretch(0, 1)
        v.addLayout(top)

        v.addSpacing(4)
        kind_row = QHBoxLayout()
        kind_row.addWidget(label("نوع الموضوع", "label"))
        self.kind_seg = Segmented(["نص", "نسخة طبق الأصل", "قالب وورد"])
        self.kind_seg.changed.connect(self._kind_changed)
        kind_row.addWidget(self.kind_seg)
        kind_row.addStretch(1)
        v.addLayout(kind_row)

        self.kind_stack = QStackedWidget()
        # --- page 0: text
        text_page = QWidget()
        tv = QVBoxLayout(text_page)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(6)
        tv.addWidget(label("النص اللي ينلصق", "label"))
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.rich_seg = Segmented(["نص عادي", "مع التنسيق"])
        self.rich_seg.changed.connect(lambda i: self._set_rich(i == 1))
        bar.addWidget(self.rich_seg)
        self.fmt_buttons = []
        for text, tip, fn, bold in (("B", "عريض", self._fmt_bold, True),
                                    ("I", "مائل", self._fmt_italic, False),
                                    ("U", "تحته خط", self._fmt_underline, False),
                                    ("🎨", "لون", self._fmt_color, False),
                                    ("⇥", "يمين", lambda: self._fmt_align(Qt.AlignRight), False),
                                    ("↔", "وسط", lambda: self._fmt_align(Qt.AlignHCenter), False),
                                    ("⇤", "يسار", lambda: self._fmt_align(Qt.AlignLeft), False)):
            b = button(text, "tool", fn)
            b.setToolTip(tip)
            if bold:
                f = b.font()
                f.setBold(True)
                b.setFont(f)
            bar.addWidget(b)
            self.fmt_buttons.append(b)
        var_btn = button("{ }  إدراج", "tool")
        var_menu = QMenu(var_btn)
        for name, token in VAR_MENU:
            a = var_menu.addAction(f"{name}    {token}")
            a.triggered.connect(lambda _=False, t=token: self.text_edit.insertPlainText(t))
        var_btn.setMenu(var_menu)
        var_btn.setMinimumWidth(var_btn.sizeHint().width() + 18)  # Qt 5 reserves room for the arrow
        bar.addStretch(1)
        bar.addWidget(var_btn)
        tv.addLayout(bar)

        self.text_edit = TextEdit()
        self.text_edit.setPlaceholderText(
            "اكتب أو الصق النص هنا. تگدر تستخدم {التاريخ} و {الوقت}، و {هنا} حتى يرجع المؤشر لهذا المكان.")
        tv.addWidget(self.text_edit, 1)
        self.kind_stack.addWidget(text_page)
        self.kind_stack.addWidget(self._clip_page())
        self.kind_stack.addWidget(self._template_page())
        v.addWidget(self.kind_stack, 1)

        v.addSpacing(4)
        keys = QGridLayout()
        keys.setHorizontalSpacing(12)
        keys.setVerticalSpacing(4)
        keys.addWidget(label("الاختصار الحر – تكتب الكلمة وتضغط مسافة", "label"), 0, 0)
        keys.addWidget(label("اختصار الكيبورد (اختياري)", "label"), 0, 1)
        self.abbr_edit = LineEdit()
        self.abbr_edit.setPlaceholderText("مثلاً: شعبة١")
        self.abbr_edit.setMinimumHeight(48)
        keys.addWidget(self.abbr_edit, 1, 0)
        hk_row = QHBoxLayout()
        self.hotkey_box = HotkeyBox()
        self.hotkey_box.setMinimumWidth(230)
        self.hotkey_box.recording_changed.connect(self._on_recording)
        self.hotkey_box.captured.connect(self._on_captured)
        self.hotkey_box.rejected.connect(lambda m: self.flash(m, "DANGER"))
        hk_row.addWidget(self.hotkey_box, 1)
        clear = button("✕", "tool", self._clear_hotkey)
        clear.setToolTip("مسح الاختصار")
        hk_row.addWidget(clear)
        keys.addLayout(hk_row, 1, 1)
        self.abbr_warn = label("", "warn")
        self.hk_warn = label("", "warn")
        keys.addWidget(self.abbr_warn, 2, 0)
        keys.addWidget(self.hk_warn, 2, 1)
        self.abbr_edit.textChanged.connect(self._check_abbr)
        keys.setColumnStretch(0, 1)
        keys.setColumnStretch(1, 1)
        v.addLayout(keys)

        v.addSpacing(8)
        actions = QHBoxLayout()
        actions.addWidget(button("💾  حفظ", "primary", self.save))
        self.copy_btn = button("نسخ للحافظة", "second", self._copy_current)
        actions.addWidget(self.copy_btn)
        actions.addSpacing(10)
        self.usage_label = label("", "usage")
        actions.addWidget(self.usage_label)
        actions.addStretch(1)
        self.delete_btn = button("🗑  حذف", "danger", self.delete)
        actions.addWidget(self.delete_btn)
        v.addLayout(actions)
        return page

    def _clip_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        hint = label("حدد الكتاب أو الجزء بالوورد واضغط Ctrl+C، بعدين اضغط «التقاط». "
                     "ينحفظ مثل ما هو بالضبط (مربعات النص، الجداول، الصور، الخطوط) "
                     "وينلصق بالوورد نفس الأصل. للتعديل: عدّله بالوورد، انسخه، والتقطه من جديد.",
                     "hint")
        hint.setWordWrap(True)
        v.addWidget(hint)
        row = QHBoxLayout()
        row.addWidget(button("📋  التقاط من الحافظة", "primary", self._capture_clip))
        self.clip_info = label("", "usage")
        row.addWidget(self.clip_info)
        row.addStretch(1)
        v.addLayout(row)
        self.clip_preview = TextEdit()
        self.clip_preview.setReadOnly(True)
        self.clip_preview.setPlaceholderText("هنا تطلع معاينة للنسخة بعد الالتقاط")
        v.addWidget(self.clip_preview, 1)
        self.pending_clip = None       # captured items not saved yet
        return page

    def _template_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        hint = label("اختار ملف وورد (‎.docx أو ‎.dotx). من تضغط الاختصار ينفتح كتاب جديد منه، "
                     "والملف الأصلي ما يتغير. اكتب داخل الملف {التاريخ} {اليوم} {الشهر} {السنة} "
                     "{الوقت} حتى تتعبى تلقائياً، حتى بالترويسة ومربعات النص.", "hint")
        hint.setWordWrap(True)
        v.addWidget(hint)
        row = QHBoxLayout()
        self.template_edit = LineEdit()
        self.template_edit.setReadOnly(True)
        self.template_edit.setPlaceholderText("ما اخترت ملف بعد")
        row.addWidget(self.template_edit, 1)
        row.addWidget(button("📂  اختيار ملف…", "", self._choose_template))
        v.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(button("▶  تجربة (كتاب جديد)", "second", self._try_template))
        row2.addWidget(button("✎  فتح الأصل للتعديل", "", self._edit_template))
        row2.addStretch(1)
        v.addLayout(row2)
        v.addStretch(1)
        return page

    def _settings_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 8, 8, 0)
        v.setSpacing(0)

        self.autostart_seg = Segmented(["لا", "نعم"])
        self.autostart_seg.set_index(1 if is_autostart_enabled() else 0)
        self.autostart_seg.changed.connect(self._set_autostart)
        v.addWidget(SettingRow("التشغيل وية الويندوز",
                               "البرنامج يفتح لحاله جنب الساعة من تشغل الجهاز", self.autostart_seg))

        self.palette_box = HotkeyBox()
        self.palette_box.setMinimumWidth(240)
        self.palette_box.set_hotkey(self.store.settings.get("palette_hotkey", ""))
        self.palette_box.recording_changed.connect(self._on_recording)
        self.palette_box.captured.connect(self._palette_hotkey_captured)
        self.palette_box.rejected.connect(lambda m: self.flash(m, "DANGER"))
        v.addWidget(SettingRow("لوحة البحث السريع",
                               "اختصار يفتح نافذة بحث بنص الشاشة: تكتب اسم الموضوع وتضغط Enter",
                               self.palette_box))

        self.cursor_seg = Segmented(["تلقائي", "يمين", "يسار"])
        self.cursor_seg.set_index({"auto": 0, "right": 1, "left": 2}[
            self.store.settings.get("cursor_keys", "right")])
        self.cursor_seg.changed.connect(self._set_cursor_keys)
        v.addWidget(SettingRow("رجوع المؤشر إلى {هنا}",
                               "إذا المؤشر يروح للمكان الغلط بعد اللصق، جرّب يمين أو يسار",
                               self.cursor_seg))

        self.theme_seg = Segmented(["نيون", "ذهبي"])
        self.theme_seg.set_index(1 if self.store.settings.get("theme") == "gold" else 0)
        self.theme_seg.changed.connect(lambda i: self.set_theme("gold" if i else "neon"))
        v.addWidget(SettingRow("الثيم", "ألوان الواجهة", self.theme_seg))

        io = QWidget()
        io_l = QHBoxLayout(io)
        io_l.setContentsMargins(0, 0, 0, 0)
        io_l.addWidget(button("⬆  تصدير", "", self.export_snippets))
        io_l.addWidget(button("⬇  استيراد", "", self.import_snippets))
        v.addWidget(SettingRow("تصدير واستيراد",
                               "تحفظ كل المواضيع بملف واحد وتنقلها لحاسبة ثانية أو لزميلك", io))

        bk = QWidget()
        bk_l = QHBoxLayout(bk)
        bk_l.setContentsMargins(0, 0, 0, 0)
        bk_l.addWidget(button("↺  استرجاع نسخة", "", self.restore_backup))
        bk_l.addWidget(button("📁", "tool", lambda: self._open_folder(self.store.backup_dir())))
        v.addWidget(SettingRow("النسخ الاحتياطية",
                               "نسخة تلقائية كل يوم (آخر ٣٠ يوم) + نسخة قبل كل استيراد", bk))

        v.addWidget(SettingRow("ملف المواضيع", data_dir(),
                               button("فتح المجلد", "", lambda: self._open_folder(data_dir()))))
        v.addStretch(1)
        return page

    def _about_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 8, 8, 0)
        v.setSpacing(0)
        dev = QFrame()
        dev.setObjectName("devCard")
        dv = QVBoxLayout(dev)
        dv.setContentsMargins(10, 12, 10, 12)
        dv.setSpacing(0)
        cap = label("تصميم وتطوير", "devCaption")
        cap.setAlignment(Qt.AlignCenter)
        dv.addWidget(cap)
        self.dev_logo = DeveloperLogo(resource_path("assets", "logo"))
        self.dev_logo.setToolTip(DEVELOPER)
        dv.addWidget(self.dev_logo)
        v.addWidget(dev)
        v.addSpacing(8)
        v.addWidget(SettingRow("الإصدار", f"{APP_NAME} {__version__}", label("", "hint")))
        v.addWidget(SettingRow(
            "طريقة الاستخدام",
            "١- اكتب النص، واكتب له كلمة اختصار حر (مثل شعبة١) أو سجّل اختصار كيبورد.\n"
            "٢- اضغط حفظ.\n"
            "٣- بأي برنامج: اكتب الكلمة واضغط مسافة، أو اضغط اختصار الكيبورد،\n"
            "    أو افتح لوحة البحث السريع واختار الموضوع.",
            label("", "hint")))
        v.addWidget(SettingRow(
            "المتغيرات",
            "{التاريخ}  {الوقت}  {اليوم}  {الشهر}  {السنة}  {الحافظة}\n"
            "{هنا}: مكان المؤشر بعد اللصق",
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
    def refresh_groups(self):
        groups = self.store.groups()
        current = self.group_filter.currentText()
        self.group_filter.blockSignals(True)
        self.group_filter.clear()
        self.group_filter.addItem(ALL_GROUPS)
        self.group_filter.addItems(groups)
        if self.store.snippets and any(not s.group for s in self.store.snippets) and groups:
            self.group_filter.addItem(NO_GROUP)
        idx = self.group_filter.findText(current)
        self.group_filter.setCurrentIndex(max(0, idx))
        self.group_filter.blockSignals(False)

        typed = self.group_edit.currentText()
        self.group_edit.clear()
        self.group_edit.addItems(groups)
        self.group_edit.setEditText(typed)

    def _sorted(self, snippets):
        key = self.sort_combo.currentData()
        if key == "usage":
            return sorted(snippets, key=lambda s: (-s.uses, -s.last_used, s.title))
        if key == "new":
            return sorted(snippets, key=lambda s: -s.created)
        return sorted(snippets, key=lambda s: s.title)

    def _visible(self):
        q = self.search.text().strip().lower()
        g = self.group_filter.currentText()
        out = []
        for s in self.store.snippets:
            if q and q not in f"{s.title} {s.text} {s.abbr}".lower():
                continue
            if g == NO_GROUP and s.group:
                continue
            if g not in (ALL_GROUPS, NO_GROUP, "") and s.group != g:
                continue
            out.append(s)
        return self._sorted(out)

    def _visible_ids(self):
        return [s.id for s in self._visible()]

    def refresh_list(self, *_):
        for item in list(self.items.values()):
            self.item_group.removeButton(item)
        self.items.clear()
        while self.list_lay.count():
            it = self.list_lay.takeAt(0)
            if it.widget():
                it.widget().hide()          # deleteLater is deferred: hide now so
                it.widget().deleteLater()   # old rows never overlap the new ones

        shown = self._visible()
        groups = self.store.groups()
        by_group = self.group_filter.currentText() == ALL_GROUPS and groups
        sections = ([(g, [s for s in shown if s.group == g]) for g in groups]
                    + [(NO_GROUP, [s for s in shown if not s.group])]) if by_group else [("", shown)]
        for title, items in sections:
            if not items:
                continue
            if title:
                self.list_lay.addWidget(label(f"📁  {title}", "groupHeader"))
            for s in items:
                item = SnippetItem(s)
                item.clicked.connect(lambda _=False, sid=s.id: self.select(sid))
                self.item_group.addButton(item)
                self.list_lay.addWidget(item)
                self.items[s.id] = item
        if not shown:
            empty = label("ماكو مواضيع – اضغط ＋ موضوع جديد"
                          if not self.store.snippets else "ماكو نتائج", "hint")
            empty.setAlignment(Qt.AlignCenter)
            empty.setWordWrap(True)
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

    def _sort_changed(self, *_):
        self.store.settings["sort"] = self.sort_combo.currentData()
        self.store.save()
        self.refresh_list()

    # ================================================================ editor
    def select(self, sid: str | None):
        s = self.store.get(sid)
        self.current_id = s.id if s else None
        self.title_edit.setText(s.title if s else "")
        self.group_edit.setEditText(s.group if s else self._filter_group())
        self.text_edit.set_content(s.text if s else "", s.html if s else "",
                                   bool(s and s.rich))
        self.rich_seg.set_index(1 if s and s.rich else 0)
        self._update_fmt_buttons()
        self.abbr_edit.setText(s.abbr if s else "")
        self.pending_clip = None
        self.template_edit.setText(s.template if s else "")
        kind = s.kind if s else "text"
        self.kind_seg.set_index({"text": 0, "clip": 1, "template": 2}.get(kind, 0))
        self._show_kind(kind)
        self._load_clip_preview(s)
        self.pending_hotkey = s.hotkey if s else ""
        self.hotkey_box.set_hotkey(self.pending_hotkey)
        self.hk_warn.setText("")
        self.delete_btn.setEnabled(bool(s))
        self._update_usage(s)
        self.tab_group.button(0).setChecked(True)
        self.stack.setCurrentIndex(0)
        self._mark_selected()

    def _filter_group(self):
        g = self.group_filter.currentText()
        return "" if g in (ALL_GROUPS, NO_GROUP) else g

    def _update_usage(self, s):
        if s and s.uses and s.last_used:
            when = time.strftime("%Y/%m/%d", time.localtime(s.last_used))
            self.usage_label.setText(f"استُخدم {s.uses} مرة · آخر مرة {when}")
        else:
            self.usage_label.setText("")

    def new(self):
        self.select(None)
        self.title_edit.setFocus()
        self.flash("موضوع جديد – اكتب العنوان والنص واضغط حفظ", "ACCENT")

    def save(self):
        kind = self._kind()
        old = self.store.get(self.current_id)
        title = self.title_edit.text().strip()
        clip_name, template = "", ""
        if kind == "clip":
            if self.pending_clip is None and not (old and old.kind == "clip" and old.clip):
                self.flash("اضغط «التقاط من الحافظة» أولاً", "DANGER")
                return
            items = self.pending_clip
            text = clip_text(items) if items else (old.text if old else "")
        elif kind == "template":
            template = self.template_edit.text().strip()
            if not template or not os.path.exists(template):
                self.flash("اختار ملف وورد موجود أولاً", "DANGER")
                return
            text = ""
            title = title or os.path.splitext(os.path.basename(template))[0]
        else:
            text = self.text_edit.toPlainText()
            if not text.strip():
                self.flash("النص فارغ، اكتب شي أولاً", "DANGER")
                return
        if not title:
            title = (text.strip().splitlines() or ["موضوع"])[0][:40]
        if self.pending_hotkey:
            other = self.store.find_by_hotkey(self.pending_hotkey, exclude_id=self.current_id)
            if other or self.pending_hotkey == self.store.settings.get("palette_hotkey"):
                self._conflict(f"اختصار الكيبورد «{pretty(self.pending_hotkey)}» مستخدم "
                               + (f"بموضوع «{other.title}»." if other else "للوحة البحث السريع."),
                               other)
                return
        abbr = self.abbr_edit.text().strip()
        if abbr:
            if any(ch.isspace() for ch in abbr):
                self._conflict("الاختصار الحر لازم يكون كلمة وحدة بدون مسافات.", None)
                return
            other = self.store.find_by_abbr(abbr, exclude_id=self.current_id)
            if other:
                self._conflict(f"الكلمة «{abbr}» مستخدمة بموضوع «{other.title}».", other)
                return
        rich = kind == "text" and self.text_edit.rich
        s = Snippet(title, text, self.pending_hotkey, abbr,
                    group=self.group_edit.currentText().strip(),
                    rich=rich, html=self.text_edit.toHtml() if rich else "",
                    kind=kind, template=template)
        if old:
            s.id, s.uses, s.last_used, s.created = old.id, old.uses, old.last_used, old.created
            if kind == "clip" and self.pending_clip is None:
                s.clip = old.clip
        if kind == "clip" and self.pending_clip is not None:
            s.clip = self.store.write_clip(s.id, serialize_clip(self.pending_clip))
            self.pending_clip = None
        self.store.upsert(s)
        self.current_id = s.id
        self.refresh_groups()
        self.refresh_list()
        self.delete_btn.setEnabled(True)
        self.apply_hotkeys()
        how = "   ".join(x for x in (f"«{abbr}» + مسافة" if abbr else "", pretty(s.hotkey)) if x)
        self.flash(f"✓ تم الحفظ   {how}", "GOOD")

    def delete(self):
        s = self.store.get(self.current_id)
        if not s:
            return
        if not self._confirm("تأكيد الحذف", f"متأكد تريد تحذف «{s.title}»؟", "حذف"):
            return
        self.store.delete(s.id)
        self.apply_hotkeys()
        self.current_id = None
        self.refresh_groups()
        self.refresh_list()
        ids = self._visible_ids()
        self.select(ids[0] if ids else None)
        self.flash("تم الحذف – تگدر ترجعه من الإعدادات ← استرجاع نسخة", "MUTED")

    def _confirm(self, title, text, yes_text) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(yes_text, QMessageBox.DestructiveRole)
        box.addButton("إلغاء", QMessageBox.RejectRole)
        qexec(box)
        return box.clickedButton() is yes

    def _copy_current(self):
        if self._kind() == "clip":
            items = self.pending_clip or self._saved_clip_items()
            if items:
                restore_clipboard(items)
                self.flash("انسخت النسخة طبق الأصل للحافظة ✓", "ACCENT3")
            return
        html = qt_html_to_fragment(self.text_edit.toHtml()) if self.text_edit.rich else None
        set_clipboard(self.text_edit.toPlainText(), html)
        self.flash("انسخ للحافظة ✓", "ACCENT3")

    def _clear_hotkey(self):
        self.pending_hotkey = ""
        self.hotkey_box.set_hotkey("")

    # ----- formatting
    def _set_rich(self, rich: bool):
        if not rich and self.text_edit.rich:
            if not self._confirm("نص عادي", "راح ينمسح التنسيق من هذا الموضوع. متأكد؟", "نعم"):
                self.rich_seg.set_index(1)
                return
        self.text_edit.set_rich(rich)
        self._update_fmt_buttons()

    def _update_fmt_buttons(self):
        for b in self.fmt_buttons:
            b.setEnabled(self.text_edit.rich)

    def _merge(self, fmt: QTextCharFormat):
        cur = self.text_edit.textCursor()
        if not cur.hasSelection():
            self.flash("حدد النص أولاً", "MUTED")
        cur.mergeCharFormat(fmt)
        self.text_edit.mergeCurrentCharFormat(fmt)
        self.text_edit.setFocus()

    def _fmt_bold(self):
        f = QTextCharFormat()
        bold = int(self.text_edit.fontWeight()) >= (WEIGHT_NORMAL + WEIGHT_BOLD) // 2
        f.setFontWeight(WEIGHT_NORMAL if bold else WEIGHT_BOLD)
        self._merge(f)

    def _fmt_italic(self):
        f = QTextCharFormat()
        f.setFontItalic(not self.text_edit.fontItalic())
        self._merge(f)

    def _fmt_underline(self):
        f = QTextCharFormat()
        f.setFontUnderline(not self.text_edit.fontUnderline())
        self._merge(f)

    def _fmt_color(self):
        c = QColorDialog.getColor(QColor("#c00000"), self, "اختار اللون")
        if c.isValid():
            f = QTextCharFormat()
            f.setForeground(c)
            self._merge(f)

    def _fmt_align(self, align):
        self.text_edit.setAlignment(align | Qt.AlignAbsolute)
        self.text_edit.setFocus()

    # ----- kinds
    def _kind(self) -> str:
        return ("text", "clip", "template")[max(0, self.kind_seg.group.checkedId())]

    def _show_kind(self, kind: str):
        self.kind_stack.setCurrentIndex({"text": 0, "clip": 1, "template": 2}[kind])
        self.copy_btn.setEnabled(kind != "template")

    def _kind_changed(self, i: int):
        self._show_kind(("text", "clip", "template")[i])

    def _saved_clip_items(self):
        s = self.store.get(self.current_id)
        if s and s.kind == "clip" and s.clip:
            try:
                return deserialize_clip(self.store.read_clip(s.clip))
            except (OSError, ValueError):
                return None
        return None

    def _load_clip_preview(self, s):
        items = self._saved_clip_items() if s and s.kind == "clip" else None
        self._show_clip(items)

    def _show_clip(self, items):
        if not items:
            self.clip_preview.clear()
            self.clip_info.setText("")
            return
        html = clip_html(items)
        if html:
            self.clip_preview.setHtml(html)
        else:
            self.clip_preview.setPlainText(clip_text(items))
        size = sum(len(d) for _, _, d in items)
        self.clip_info.setText(f"✓ {len(items)} صيغة · " + (f"{size / 1024:.0f} KB" if size >= 1024
                                                              else f"{size} بايت"))

    def _capture_clip(self):
        try:
            items = capture_clipboard()
        except OSError as e:
            self.flash(f"ما كدرت أقرا الحافظة: {e}", "DANGER")
            return
        if not items:
            self.flash("الحافظة فارغة – انسخ من الوورد أولاً (Ctrl+C)", "DANGER")
            return
        self.pending_clip = items
        self._show_clip(items)
        if not self.title_edit.text().strip():
            first = (clip_text(items).strip().splitlines() or [""])[0][:40]
            self.title_edit.setText(first)
        self.flash("✓ تم الالتقاط – اضغط حفظ", "GOOD")

    def _choose_template(self):
        start = os.path.dirname(self.template_edit.text()) or os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self, "اختار ملف وورد", start, "Word (" + " ".join(TEMPLATE_EXTS) + ")")
        if path:
            self.template_edit.setText(os.path.normpath(path))
            if not self.title_edit.text().strip():
                self.title_edit.setText(os.path.splitext(os.path.basename(path))[0])

    def _try_template(self):
        path = self.template_edit.text().strip()
        try:
            open_template(path, get_text() or "")
        except OSError as e:
            self.flash(f"ما كدرت أفتح الملف: {e}", "DANGER")

    def _edit_template(self):
        path = self.template_edit.text().strip()
        if path and os.path.exists(path):
            self._open_folder(path)

    # ----- duplicate warnings
    def _check_abbr(self, *_):
        abbr = self.abbr_edit.text().strip()
        other = self.store.find_by_abbr(abbr, exclude_id=self.current_id) if abbr else None
        bad = bool(abbr) and (other is not None or any(ch.isspace() for ch in abbr))
        self.abbr_warn.setText(
            f"⚠ مستخدمة بموضوع «{other.title}»" if other else
            ("⚠ لازم تكون كلمة وحدة بدون مسافات" if bad else ""))
        self.abbr_edit.setProperty("error", bad)
        self.abbr_edit.style().unpolish(self.abbr_edit)
        self.abbr_edit.style().polish(self.abbr_edit)

    def _conflict(self, text: str, other):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("اختصار مكرر")
        box.setText(text + "\nغيّر الاختصار حتى تگدر تحفظ.")
        go = box.addButton("افتح الموضوع الثاني", QMessageBox.ActionRole) if other else None
        box.addButton("حسناً", QMessageBox.AcceptRole)
        qexec(box)
        if other and box.clickedButton() is go:
            self.select(other.id)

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
            self.hk_warn.setText(f"⚠ «{pretty(hk)}» مستخدم بموضوع «{other.title}»")
            self._conflict(f"اختصار الكيبورد «{pretty(hk)}» مستخدم بموضوع «{other.title}».", other)
        elif hk == self.store.settings.get("palette_hotkey"):
            self.hk_warn.setText(f"⚠ «{pretty(hk)}» مستخدم للوحة البحث")
            self._conflict(f"اختصار الكيبورد «{pretty(hk)}» مستخدم للوحة البحث السريع.", None)
        else:
            self.hk_warn.setText("")
            self.pending_hotkey = hk
            self.hotkey_box.set_hotkey(hk)
            self.flash(f"الاختصار {pretty(hk)} – اضغط حفظ", "ACCENT2")

    def _palette_hotkey_captured(self, hk: str):
        err = validate(hk)
        other = self.store.find_by_hotkey(hk)
        if err or other:
            self.flash(err or f"«{pretty(hk)}» مستخدم بموضوع «{other.title}»", "DANGER")
            return
        self.store.settings["palette_hotkey"] = hk
        self.store.save()
        self.palette_box.set_hotkey(hk)
        self._update_palette_btn()
        self.apply_hotkeys()
        self.flash(f"لوحة البحث صارت على {pretty(hk)}", "GOOD")

    def _update_palette_btn(self):
        hk = pretty(self.store.settings.get("palette_hotkey", ""))
        self.palette_btn.setText(f"🔍  بحث سريع   {hk}" if hk else "🔍  بحث سريع")

    def apply_hotkeys(self):
        self._update_palette_btn()
        if not self.live:
            return
        self.expander.set_words(self.store.snippets)
        if self.hotkeys.paused:
            self.expander.stop()
        else:
            self.expander.start()
        extra = [(self.store.settings.get("palette_hotkey", ""),
                  lambda: self.bridge.open_palette.emit(get_foreground()))]
        failed = self.hotkeys.register_all(self.store.snippets, extra)
        if failed:
            self.flash("ما كدرت أسجل: " + "، ".join(s.title for s in failed), "DANGER")

    def _paste_snippet(self, sid: str):  # worker thread – no Qt widget calls here
        s = self.store.get(sid)
        if not s:
            return
        try:
            if s.kind == "clip":
                paste_clip(deserialize_clip(self.store.read_clip(s.clip)))
            elif s.kind == "template":
                open_template(s.template, get_text() or "")
            else:
                paste(s.text, s.html if s.rich and s.html else None,
                      self.store.settings.get("cursor_keys", "right"))
        except (OSError, ValueError) as e:
            self.bridge.error.emit(f"ما كدرت أنفّذ «{s.title}»: {e}")
            return
        self.bridge.used.emit(sid)

    def _on_used(self, sid: str):
        self.store.mark_used(sid)
        if sid == self.current_id:
            self._update_usage(self.store.get(sid))
        if self.sort_combo.currentData() == "usage":
            self.refresh_list()

    # ----- quick search palette
    def open_palette(self, target_hwnd: int = 0):
        if not target_hwnd:                  # opened from our own button
            self.flash("افتح اللوحة بالاختصار من داخل البرنامج اللي تريد تلصق بيه", "MUTED")
        self.palette.open_for(target_hwnd)

    def _palette_chosen(self, sid: str, hwnd: int):
        if hwnd:
            force_foreground(hwnd)
        threading.Thread(target=self._delayed_paste, args=(sid, hwnd), daemon=True).start()

    def _delayed_paste(self, sid: str, hwnd: int = 0):
        if hwnd:
            ensure_foreground(hwnd)       # make sure we paste into the right window
        else:
            time.sleep(0.15)
        self._paste_snippet(sid)

    # ================================================================ settings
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

    def _set_cursor_keys(self, i: int):
        self.store.settings["cursor_keys"] = ("auto", "right", "left")[i]
        self.store.save()
        self.flash("تم ✓", "GOOD")

    @staticmethod
    def _open_folder(path: str):
        if hasattr(os, "startfile"):
            os.startfile(path)

    def export_snippets(self):
        default = os.path.join(os.path.expanduser("~"), "Documents",
                               f"NPASTE-{time.strftime('%Y-%m-%d')}.json")
        path, _ = QFileDialog.getSaveFileName(self, "تصدير المواضيع", default, "NPASTE (*.json)")
        if not path:
            return
        try:
            n = self.store.export_to(path)
            self.flash(f"✓ تم تصدير {n} موضوع", "GOOD")
        except OSError as e:
            self.flash(f"ما كدرت أصدّر: {e}", "DANGER")

    def import_snippets(self):
        path, _ = QFileDialog.getOpenFileName(self, "استيراد مواضيع",
                                              os.path.expanduser("~"), "NPASTE (*.json)")
        if not path:
            return
        try:
            added, conflicts = self.store.import_from(path)
        except (OSError, ValueError, TypeError) as e:
            self.flash(f"الملف غير صالح: {e}", "DANGER")
            return
        self._after_bulk_change()
        msg = f"✓ تم استيراد {added} موضوع"
        if conflicts:
            msg += f" – {conflicts} اختصار چان مستخدم فانمسح من النسخة المستوردة"
        self.flash(msg, "GOOD", 7000)

    def restore_backup(self):
        backups = self.store.list_backups()
        if not backups:
            self.flash("ماكو نسخ احتياطية بعد", "MUTED")
            return
        dlg = QInputDialog(self)
        dlg.setWindowTitle("استرجاع نسخة احتياطية")
        dlg.setLabelText("اختار النسخة (المواضيع الحالية تنحفظ نسخة قبل الاسترجاع):")
        dlg.setComboBoxItems([b[1] for b in backups])
        dlg.setOkButtonText("استرجاع")
        dlg.setCancelButtonText("إلغاء")
        if not qexec(dlg):
            return
        path = backups[[b[1] for b in backups].index(dlg.textValue())][0]
        n = self.store.restore(path)
        self._after_bulk_change()
        self.flash(f"✓ تم استرجاع {n} موضوع", "GOOD")

    def _after_bulk_change(self):
        self.refresh_groups()
        self.refresh_list()
        ids = self._visible_ids()
        self.select(ids[0] if ids else None)
        self.apply_hotkeys()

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
        search_a = QAction("بحث سريع", menu, triggered=lambda: self.open_palette(0))
        self.pause_action = QAction("إيقاف مؤقت", menu, checkable=True)
        self.pause_action.setChecked(self.hotkeys.paused)
        self.pause_action.toggled.connect(
            lambda on: on != self.hotkeys.paused and self.set_paused(on))
        quit_a = QAction("خروج", menu, triggered=self.quit_app)
        for a in (open_a, search_a, self.pause_action):
            menu.addAction(a)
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

    def _refresh_hook(self):
        if self.expander.running:
            self.expander.stop()
            self.expander.start()

    def quit_app(self):
        self.hotkeys.clear()
        self.hotkeys.stop()
        self.expander.stop()
        if self.tray:
            self.tray.hide()
        QApplication.instance().quit()
