"""Clipboard access with formatted (HTML) text, via the Win32 API.

Word, Outlook and browsers read the "HTML Format" entry and keep bold,
colours, alignment...; plain editors read the Unicode text entry.
"""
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

    CF_UNICODETEXT = 13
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
            if html_fragment:
                _put(CF_HTML, cf_html(html_fragment) + b"\0")
        finally:
            _u.CloseClipboard()
else:
    def set_clipboard(text: str, html_fragment: str | None = None) -> None:
        pyperclip.copy(text)
