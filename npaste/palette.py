"""Quick-search palette: a small always-on-top box opened by a global hotkey.
Type part of a title / word / text, press Enter, and the snippet is pasted
into the window you were working in."""

from __future__ import annotations  # Python 3.8 (Windows 7) support
from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import (QFrame, QListWidget, QListWidgetItem, QVBoxLayout, QWidget)

from .expander import norm
from .keys import pretty
from .system import force_foreground
from .widgets import LineEdit, label


class Palette(QWidget):
    chosen = Signal(str, int)        # snippet id, window to paste into

    def __init__(self, store):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.store = store
        self.target_hwnd = 0
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(560, 420)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        box = QFrame()
        box.setObjectName("palette")
        outer.addWidget(box)
        v = QVBoxLayout(box)
        v.setContentsMargins(16, 16, 16, 12)
        v.setSpacing(8)

        self.search = LineEdit()
        self.search.setPlaceholderText("🔍  اكتب اسم الموضوع…")
        self.search.textChanged.connect(self.refresh)
        self.search.installEventFilter(self)
        v.addWidget(self.search)

        self.list = QListWidget()
        self.list.itemActivated.connect(lambda _: self.choose())
        self.list.itemClicked.connect(lambda _: self.choose())
        v.addWidget(self.list, 1)
        v.addWidget(label("Enter للصق  ·  ↑↓ للتنقل  ·  Esc للإغلاق", "hint"))

    # ------------------------------------------------------------ open / close
    def open_for(self, target_hwnd: int):
        self.target_hwnd = target_hwnd
        self.search.clear()
        self.refresh()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        g = screen.availableGeometry()
        self.move(g.center().x() - self.width() // 2, g.top() + g.height() // 4)
        self.show()
        self.raise_()
        self.activateWindow()
        force_foreground(int(self.winId()))
        self.search.setFocus()

    def changeEvent(self, e):
        if e.type() == QEvent.ActivationChange and not self.isActiveWindow() and self.isVisible():
            self.hide()                     # clicked somewhere else
        super().changeEvent(e)

    # ------------------------------------------------------------ list
    def refresh(self, *_):
        q = norm(self.search.text())
        self.list.clear()
        snippets = sorted(self.store.snippets, key=lambda s: (-s.uses, s.title))
        for s in snippets:
            hay = norm(" ".join((s.title, s.abbr, s.group, s.text)))
            if q and q not in hay:
                continue
            extra = "   ·   ".join(x for x in (s.abbr, pretty(s.hotkey), s.group) if x)
            preview = ("📄 قالب وورد" if s.kind == "template" else
                       ("📋 " if s.kind == "clip" else "") + " ".join(s.text.split())[:70])
            item = QListWidgetItem(f"{s.title}\n{preview}" + (f"\n{extra}" if extra else ""))
            item.setData(Qt.UserRole, s.id)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def choose(self):
        item = self.list.currentItem()
        if not item:
            return
        sid = item.data(Qt.UserRole)
        self.hide()
        self.chosen.emit(sid, self.target_hwnd)

    def eventFilter(self, obj, e):
        if obj is self.search and e.type() == QEvent.KeyPress:
            k = e.key()
            if k in (Qt.Key_Down, Qt.Key_Up):
                row = self.list.currentRow() + (1 if k == Qt.Key_Down else -1)
                if 0 <= row < self.list.count():
                    self.list.setCurrentRow(row)
                return True
            if k in (Qt.Key_Return, Qt.Key_Enter):
                self.choose()
                return True
            if k == Qt.Key_Escape:
                self.hide()
                return True
        return super().eventFilter(obj, e)
