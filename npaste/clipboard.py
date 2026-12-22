"""Clipboard access with formatted (HTML) text, via the Win32 API.

Word, Outlook and browsers read the "HTML Format" entry and keep bold,
colours, alignment...; plain editors read the Unicode text entry.
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import re
import sys

import pyperclip

_BODY = re.compile(r"<body[^>]*>(.*)</body>", re.S | re.I)


def qt_html_to_fragment(qt_html: str) -> str:
    """Turns QTextEdit.toHtml() into a clean RTL fragment for other apps.
    The <body> style (editor font/size) is dropped so the target app's own
    default font is used unless the user formatted something explicitly."""
    m = _BODY.search(qt_html)
    inner = m.group(1) if m else qt_html
    return f'<div dir="rtl">{inner.strip()}</div>'


def cf_html(fragment: str) -> bytes:
    """Builds the Windows CF_HTML payload (byte offsets in a fixed header)."""
    header = ("Version:0.9\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\n"
              "StartFragment:{:010d}\r\nEndFragment:{:010d}\r\n")
    prefix = '<html><head><meta charset="utf-8"></head><body>\r\n<!--StartFragment-->'
    suffix = "<!--EndFragment-->\r\n</body></html>"
    start_html = len(header.format(0, 0, 0, 0).encode("utf-8"))
    start_frag = start_html + len(prefix.encode("utf-8"))
    end_frag = start_frag + len(fragment.encode("utf-8"))
    end_html = end_frag + len(suffix.encode("utf-8"))
    return (header.format(start_html, end_html, start_frag, end_frag)
            + prefix + fragment + suffix).encode("utf-8")


def get_text() -> str | None:
    try:
        return pyperclip.paste()
    except pyperclip.PyperclipException:
        return None


if sys.platform == "win32":
    import ctypes
    import time
    from ctypes import wintypes

    _k = ctypes.windll.kernel32
    _u = ctypes.windll.user32
    _k.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
    _k.GlobalAlloc.restype = wintypes.HGLOBAL
    _k.GlobalLock.argtypes = (wintypes.HGLOBAL,)
    _k.GlobalLock.restype = ctypes.c_void_p
    _k.GlobalUnlock.argtypes = (wintypes.HGLOBAL,)
    _k.GlobalFree.argtypes = (wintypes.HGLOBAL,)
    _u.OpenClipboard.argtypes = (wintypes.HWND,)
    _u.SetClipboardData.argtypes = (wintypes.UINT, wintypes.HANDLE)
    _u.SetClipboardData.restype = wintypes.HANDLE
    _u.RegisterClipboardFormatW.argtypes = (wintypes.LPCWSTR,)
    _u.RegisterClipboardFormatW.restype = wintypes.UINT

    CF_TEXT, CF_LOCALE, CF_UNICODETEXT = 1, 16, 13
    GMEM_MOVEABLE = 0x0002
    CF_HTML = _u.RegisterClipboardFormatW("HTML Format")

    def _put(fmt: int, data: bytes) -> None:
        h = _k.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h:
            raise OSError("GlobalAlloc failed")
        p = _k.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        _k.GlobalUnlock(h)
        if not _u.SetClipboardData(fmt, h):
            _k.GlobalFree(h)
            raise OSError("SetClipboardData failed")

    _k.GetACP.restype = wintypes.UINT
    _k.GetUserDefaultLCID.restype = wintypes.DWORD
    _ARABIC_LCID = 0x0801            # Arabic (Iraq)

    def ansi_bytes(text: str) -> tuple[bytes, int]:
        """Text for old non-Unicode programs (CF_TEXT) + its locale (CF_LOCALE).
        Windows would otherwise convert using the *keyboard language at copy
        time*, so Arabic often turns into ???? in those programs."""
        acp = _k.GetACP()
        has_arabic = any("\u0600" <= ch <= "\u06ff" for ch in text)
        codec = f"cp{acp}"
        try:
            "".encode(codec)
        except LookupError:
            codec = "cp1252"
        try:
            data = text.encode(codec)
            lcid = _ARABIC_LCID if acp == 1256 else _k.GetUserDefaultLCID()
        except UnicodeEncodeError:
            if has_arabic:                       # system not set to Arabic: still
                codec, lcid = "cp1256", _ARABIC_LCID  # give the Arabic code page
            else:
                lcid = _k.GetUserDefaultLCID()
            data = text.encode(codec, errors="replace")
        return data, lcid

    def set_clipboard(text: str, html_fragment: str | None = None) -> None:
        for _ in range(20):                 # another app may hold the clipboard
            if _u.OpenClipboard(None):
                break
            time.sleep(0.02)
        else:
            raise OSError("clipboard busy")
        try:
            _u.EmptyClipboard()
            win_text = text.replace("\r\n", "\n").replace("\n", "\r\n")
            _put(CF_UNICODETEXT, (win_text + "\0").encode("utf-16-le"))
            ansi, lcid = ansi_bytes(win_text)
            _put(CF_TEXT, ansi + b"\0")
            _put(CF_LOCALE, lcid.to_bytes(4, "little"))
            if html_fragment:
                _put(CF_HTML, cf_html(html_fragment) + b"\0")
        finally:
            _u.CloseClipboard()
else:
    def set_clipboard(text: str, html_fragment: str | None = None) -> None:
        pyperclip.copy(text)


# ------------------------------------------------------------ exact copies
# "نسخة طبق الأصل": keep every clipboard format an app (e.g. Word) offered,
# so pasting later gives the same result as the original Ctrl+C – text boxes,
# tables, pictures, fonts.
CLIP_MAGIC = b"NPCLIP1\n"
_SKIP_IDS = {2, 3, 9, 14, 0x80, 0x81, 0x82, 0x83, 0x8E}   # GDI handles, not memory
_SKIP_NAMES = {"Ole Private Data"}                          # pointer to a live object


def serialize_clip(items) -> bytes:
    out = bytearray(CLIP_MAGIC)
    for name, fmt, data in items:
        nb = name.encode("utf-8")
        out += len(nb).to_bytes(2, "little") + nb
        out += int(fmt).to_bytes(4, "little") + len(data).to_bytes(4, "little") + data
    return bytes(out)


def deserialize_clip(blob: bytes):
    if not blob.startswith(CLIP_MAGIC):
        raise ValueError("not an NPASTE clip")
    items, i = [], len(CLIP_MAGIC)
    while i < len(blob):
        n = int.from_bytes(blob[i:i + 2], "little"); i += 2
        name = blob[i:i + n].decode("utf-8"); i += n
        fmt = int.from_bytes(blob[i:i + 4], "little"); i += 4
        size = int.from_bytes(blob[i:i + 4], "little"); i += 4
        items.append((name, fmt, blob[i:i + size])); i += size
    return items


def clip_text(items) -> str:
    for name, fmt, data in items:
        if fmt == 13 and not name:                       # CF_UNICODETEXT
            return data.decode("utf-16-le", errors="ignore").split("\0")[0]
    return ""


def clip_html(items) -> str:
    """The HTML fragment of a capture (for the preview), or ''."""
    for name, fmt, data in items:
        if name == "HTML Format":
            raw = data.split(b"\0")[0].decode("utf-8", errors="ignore")
            a, b = raw.find("<!--StartFragment-->"), raw.find("<!--EndFragment-->")
            return raw[a + 20:b] if a >= 0 and b > a else raw
    return ""


if sys.platform == "win32":
    _u.EnumClipboardFormats.argtypes = (wintypes.UINT,)
    _u.EnumClipboardFormats.restype = wintypes.UINT
    _u.GetClipboardData.argtypes = (wintypes.UINT,)
    _u.GetClipboardData.restype = wintypes.HANDLE
    _u.GetClipboardFormatNameW.argtypes = (wintypes.UINT, wintypes.LPWSTR, ctypes.c_int)
    _k.GlobalSize.argtypes = (wintypes.HGLOBAL,)
    _k.GlobalSize.restype = ctypes.c_size_t

    def _open():
        for _ in range(20):
            if _u.OpenClipboard(None):
                return
            time.sleep(0.02)
        raise OSError("clipboard busy")

    def capture_clipboard():
        """[(format name or '', format id, bytes)] in the order the app offered them."""
        _open()
        items = []
        try:
            fmt = 0
            while True:
                fmt = _u.EnumClipboardFormats(fmt)
                if not fmt:
                    break
                if fmt in _SKIP_IDS:
                    continue
                name = ""
                if fmt >= 0xC000:
                    buf = ctypes.create_unicode_buffer(256)
                    if _u.GetClipboardFormatNameW(fmt, buf, 256):
                        name = buf.value
                if name in _SKIP_NAMES:
                    continue
                h = _u.GetClipboardData(fmt)
                if not h:
                    continue
                size = _k.GlobalSize(h)
                p = _k.GlobalLock(h)
                if not p:
                    continue
                try:
                    items.append((name, fmt, ctypes.string_at(p, size)))
                finally:
                    _k.GlobalUnlock(h)
        finally:
            _u.CloseClipboard()
        return items

    def restore_clipboard(items) -> None:
        _open()
        try:
            _u.EmptyClipboard()
            for name, fmt, data in items:
                fid = _u.RegisterClipboardFormatW(name) if name else fmt
                if data:
                    _put(fid, data)
        finally:
            _u.CloseClipboard()
else:
    def capture_clipboard():
        t = get_text()
        return [("", 13, (t + "\0").encode("utf-16-le"))] if t else []

    def restore_clipboard(items) -> None:
        pyperclip.copy(clip_text(items))
