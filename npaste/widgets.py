"""Custom widgets: Arabic-friendly text inputs, hotkey recorder, list items."""
from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton,
                               QTextEdit, QVBoxLayout)

from . import theme as T
from .keys import MODIFIER_VKS, from_vk, parse, pretty

# ---------------------------------------------------------------- text inputs
# Ctrl+<key> by *virtual key*, so shortcuts still work with the Arabic layout.
_VK_ACTIONS = {0x56: "paste", 0x43: "copy", 0x58: "cut", 0x41: "selectAll",
               0x5A: "undo", 0x59: "redo"}
_LATIN_KEYS = {Qt.Key_V, Qt.Key_C, Qt.Key_X, Qt.Key_A, Qt.Key_Z, Qt.Key_Y}


def _vk_shortcut(widget, e) -> bool:
    mods = e.modifiers()
    if mods & Qt.ControlModifier and not mods & Qt.AltModifier and e.key() not in _LATIN_KEYS:
        action = _VK_ACTIONS.get(e.nativeVirtualKey())
        if action:
            getattr(widget, action)()
            return True
    return False


def _arabic_menu(widget, has_selection: bool, can_undo: bool) -> QMenu:
    m = QMenu(widget)

    def add(text, slot, enabled=True):
        a = m.addAction(text)
        a.triggered.connect(slot)
        a.setEnabled(enabled)

    add("تراجع", widget.undo, can_undo)
    m.addSeparator()
    add("قص", widget.cut, has_selection and not widget.isReadOnly())
    add("نسخ", widget.copy, has_selection)
    add("لصق", widget.paste, bool(QApplication.clipboard().text()) and not widget.isReadOnly())
    m.addSeparator()
    add("تحديد الكل", widget.selectAll)
    return m


class LineEdit(QLineEdit):
    def keyPressEvent(self, e):
        if not _vk_shortcut(self, e):
            super().keyPressEvent(e)

    def contextMenuEvent(self, e):
        _arabic_menu(self, self.hasSelectedText(), self.isUndoAvailable()).exec(e.globalPos())


class TextEdit(QTextEdit):
    """Snippet editor. In rich mode it keeps formatting (also when pasting
    from Word); in plain mode everything pasted becomes plain text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rich = False
        self.setAcceptRichText(True)
        self._rtl_defaults()

    def _rtl_defaults(self):
        opt = self.document().defaultTextOption()
        opt.setTextDirection(Qt.RightToLeft)
        opt.setAlignment(Qt.AlignRight | Qt.AlignAbsolute)
        self.document().setDefaultTextOption(opt)

    def set_content(self, text: str, html: str = "", rich: bool = False):
        self.rich = rich
        if rich and html:
            self.setHtml(html)
        else:
            self.setPlainText(text)
        self._rtl_defaults()

    def set_rich(self, rich: bool):
        if self.rich and not rich:          # drop all formatting
            self.setPlainText(self.toPlainText())
            self._rtl_defaults()
        self.rich = rich

    def insertFromMimeData(self, source):
        if self.rich:
            super().insertFromMimeData(source)
        else:
            self.insertPlainText(source.text())

    def keyPressEvent(self, e):
        if not _vk_shortcut(self, e):
            super().keyPressEvent(e)

    def contextMenuEvent(self, e):
        _arabic_menu(self, self.textCursor().hasSelection(),
                     self.document().isUndoAvailable()).exec(e.globalPos())


# ---------------------------------------------------------------- small parts
def label(text: str, name: str) -> QLabel:
    lb = QLabel(text)
    lb.setObjectName(name)
    return lb


def button(text: str, name: str = "", slot=None) -> QPushButton:
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


class Segmented(QFrame):
    """A row of mutually exclusive pill buttons."""
    changed = Signal(int)

    def __init__(self, options, parent=None):
        super().__init__(parent)
        self.setObjectName("segBox")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        self.group = QButtonGroup(self)
        for i, text in enumerate(options):
            b = button(text, "seg")
            b.setCheckable(True)
            self.group.addButton(b, i)
            lay.addWidget(b)
        self.group.idClicked.connect(self.changed.emit)

    def set_index(self, i: int) -> None:
        self.group.button(i).setChecked(True)


class SettingRow(QFrame):
    def __init__(self, title: str, desc: str, control):
        super().__init__()
        self.setObjectName("row")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 14, 6, 14)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(title, "rowTitle"))
        if desc:
            d = label(desc, "rowDesc")
            d.setWordWrap(True)
            texts.addWidget(d)
        lay.addLayout(texts, 1)
        lay.addWidget(control, 0, Qt.AlignVCenter)


def rounded(rect: QRectF, r: float) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(rect, r, r)
    return p


# ------------------------------------------------------------ hotkey recorder
class HotkeyBox(QFrame):
    """Click it, press a combo, and it reports the hotkey (layout independent)."""
    recording_changed = Signal(bool)
    captured = Signal(str)
    rejected = Signal(str)

    def __init__(self, parent=None):
        self.hotkey = ""
        self.recording = False
        self._hover = False
        super().__init__(parent)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(48)
        self.setMinimumWidth(280)

    def set_hotkey(self, hk: str) -> None:
        self.hotkey = hk
        self.update()

    # ----- recording
    def start(self):
        if self.recording:
            return
        self.recording = True
        self.setFocus()
        self.grabKeyboard()
        self.recording_changed.emit(True)
        self.update()

    def stop(self):
        if not self.recording:
            return
        self.recording = False
        self.releaseKeyboard()
        self.recording_changed.emit(False)
        self.update()

    def mousePressEvent(self, e):
        self.stop() if self.recording else self.start()

    def focusOutEvent(self, e):
        self.stop()
        super().focusOutEvent(e)

    def event(self, e):
        if getattr(self, "recording", False) and e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Tab, Qt.Key_Backtab):
            self.keyPressEvent(e)
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if not self.recording:
            return super().keyPressEvent(e)
        vk = e.nativeVirtualKey()
        mods = e.modifiers()
        if e.key() == Qt.Key_Escape and not mods:
            self.stop()
            return
        if vk in MODIFIER_VKS or e.key() in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta):
            return  # wait for the real key
        hk = from_vk(vk, bool(mods & Qt.ControlModifier), bool(mods & Qt.AltModifier),
                     bool(mods & Qt.ShiftModifier), bool(mods & Qt.MetaModifier))
        self.stop()
        if hk is None:
            self.rejected.emit("هذا الزر غير مدعوم – استخدم رقم أو حرف أو F1–F12")
        else:
            self.captured.emit(hk)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    # ----- drawing
    def paintEvent(self, e):
        c = T.C
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        border = c["ACCENT2"] if self.recording else (c["ACCENT"] if self._hover else c["BORDER"])
        p.setPen(QPen(QColor(border), 2))
        p.setBrush(QColor(c["CARD"]))
        p.drawRoundedRect(r, 12, 12)

        if self.recording:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["DANGER"]))
            p.drawEllipse(QRectF(r.right() - 26, r.center().y() - 5, 10, 10))
            self._text(p, r.adjusted(0, 0, -34, 0), "اضغط الاختصار الآن…  (Esc للإلغاء)",
                       c["ACCENT2"], 14, True)
            return
        parsed = parse(self.hotkey)
        if not parsed:
            self._text(p, r, "اضغط هنا وسجّل اختصار", c["MUTED"], 14, False)
            return

        # key caps, always drawn left-to-right
        names = pretty(self.hotkey).split(" + ")
        f = QFont(T.FONT_TITLE)
        f.setPixelSize(15)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        widths = [max(34, fm.horizontalAdvance(n) + 22) for n in names]
        total = sum(widths) + 14 * (len(names) - 1)
        x = r.center().x() - total / 2
        for i, (n, w) in enumerate(zip(names, widths)):
            cap = QRectF(x, r.top() + 8, w, r.height() - 16)
            last = i == len(names) - 1
            p.setPen(QPen(QColor(c["ACCENT"] if last else c["BORDER"]), 2))
            p.setBrush(QColor(c["ACCENT"] if last else c["CARD_HOVER"]))
            p.drawRoundedRect(cap, 7, 7)
            p.setPen(QColor(c["ON_ACCENT"] if last else c["TEXT"]))
            p.drawText(cap, Qt.AlignCenter, n)
            x += w
            if not last:
                p.setPen(QColor(c["MUTED"]))
                p.drawText(QRectF(x, cap.top(), 14, cap.height()), Qt.AlignCenter, "+")
                x += 14

    @staticmethod
    def _text(p, r, text, color, size, bold):
        f = QFont(T.FONT)
        f.setPixelSize(size)
        f.setBold(bold)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(r, Qt.AlignCenter, text)


# ---------------------------------------------------------------- list item
class SnippetItem(QAbstractButton):
    def __init__(self, snippet, parent=None):
        self._hover = False
        super().__init__(parent)
        self.sid = snippet.id
        self.title = snippet.title or "(بدون عنوان)"
        self.preview = " ".join(snippet.text.split())
        self.abbr = getattr(snippet, "abbr", "")
        # LRI…PDI keeps "Ctrl + 1" in Latin order inside the RTL widget
        self.hk = f"\u2066{pretty(snippet.hotkey)}\u2069" if snippet.hotkey else ""
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(66)

    def sizeHint(self):
        return QSize(260, 66)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        c = T.C
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 3, -2, -3)
        active = self.isChecked()
        bg = c["CARD_ACTIVE"] if active else (c["CARD_HOVER"] if self._hover else c["CARD"])
        p.setPen(QPen(QColor(c["ACCENT"] if active else bg), 2))
        p.setBrush(QColor(bg))
        p.drawRoundedRect(r, 12, 12)

        rtl = self.layoutDirection() == Qt.RightToLeft
        # AlignAbsolute: QPainter would otherwise mirror Left/Right in RTL
        start = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignAbsolute
        end = (Qt.AlignLeft if rtl else Qt.AlignRight) | Qt.AlignAbsolute

        # badges on the end side: free-shortcut word on top, key combo below
        f = QFont(T.FONT)
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        inner = r.adjusted(14, 0, -14, 0)
        lines = [(t, col) for t, col in ((self.abbr, c["ACCENT2"]), (self.hk, c["ACCENT"])) if t]
        if not lines:
            lines = [("—", c["MUTED"])]
        bw = max(fm.horizontalAdvance(t) for t, _ in lines) + 4
        bw = min(bw, inner.width() * 0.45)
        badge_x = inner.left() if rtl else inner.right() - bw
        lh = 20
        y = r.center().y() - lh * len(lines) / 2
        for t, col in lines:
            p.setPen(QColor(col))
            p.drawText(QRectF(badge_x, y, bw, lh), end | Qt.AlignVCenter,
                       fm.elidedText(t, Qt.ElideRight, int(bw)))
            y += lh

        text_rect = inner.adjusted(0, 0, -(bw + 12), 0) if not rtl else inner.adjusted(bw + 12, 0, 0, 0)
        tf = QFont(T.FONT)
        tf.setPixelSize(15)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(QColor(c["TEXT"]))
        top = QRectF(text_rect.left(), r.top() + 9, text_rect.width(), 24)
        p.drawText(top, start | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.title, Qt.ElideRight, int(top.width())))
        sf = QFont(T.FONT)
        sf.setPixelSize(12)
        p.setFont(sf)
        p.setPen(QColor(c["MUTED"]))
        bottom = QRectF(text_rect.left(), r.top() + 33, text_rect.width(), 20)
        p.drawText(bottom, start | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.preview, Qt.ElideRight, int(bottom.width())))


# ---------------------------------------------------------------- developer badge
class DeveloperName(QFrame):
    """The developer's name in a calligraphy font, with a neon gradient that
    sweeps across it and a softly pulsing glow."""

    FONTS = ("Aref Ruqaa", "Aldhabi", "Sakkal Majalla", "Arabic Typesetting", "Segoe UI")

    def __init__(self, name: str, parent=None):
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QFontDatabase
        from PySide6.QtWidgets import QGraphicsDropShadowEffect
        super().__init__(parent)
        self.name = name
        self.phase = 0.0
        families = set(QFontDatabase.families())
        self.family = next((f for f in self.FONTS if f in families), T.FONT)
        self.setMinimumHeight(110)
        self.glow = QGraphicsDropShadowEffect(self)
        self.glow.setOffset(0, 0)
        self.glow.setBlurRadius(30)
        self.setGraphicsEffect(self.glow)
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def showEvent(self, e):
        self.timer.start()          # animate only while visible
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def _tick(self):
        import math
        self.phase = (self.phase + 0.012) % 1.0
        pulse = (math.sin(self.phase * 2 * math.pi * 2) + 1) / 2      # 0..1, twice per sweep
        self.glow.setBlurRadius(22 + 26 * pulse)
        a, b = QColor(T.C["ACCENT"]), QColor(T.C["ACCENT2"])
        mix = QColor.fromRgbF(a.redF() + (b.redF() - a.redF()) * pulse,
                              a.greenF() + (b.greenF() - a.greenF()) * pulse,
                              a.blueF() + (b.blueF() - a.blueF()) * pulse, 0.9)
        self.glow.setColor(mix)
        self.update()

    def paintEvent(self, e):
        from PySide6.QtGui import QBrush, QLinearGradient
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        f = QFont(self.family)
        f.setPixelSize(64 if self.family != T.FONT else 44)
        f.setBold(True)
        p.setFont(f)
        w = self.width()
        # a wide gradient band that slides from one side to the other, looping
        x = -w + 2 * w * self.phase
        g = QLinearGradient(x, 0, x + 2 * w, 0)
        g.setSpread(QLinearGradient.RepeatSpread)
        c = T.C
        for pos, col in ((0.0, c["ACCENT"]), (0.25, c["ACCENT3"]), (0.45, "#ffffff"),
                         (0.5, c["ACCENT2"]), (0.75, c["ACCENT3"]), (1.0, c["ACCENT"])):
            g.setColorAt(pos, QColor(col))
        p.setPen(QPen(QBrush(g), 1))
        p.drawText(self.rect(), Qt.AlignCenter, self.name)
