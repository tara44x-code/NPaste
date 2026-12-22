"""Pastes a snippet at the cursor of the focused app, then restores the clipboard.

Steps: wait for Ctrl/Alt release -> fill variables -> clipboard (text + HTML)
-> Ctrl+V -> move the cursor back to {هنا} -> restore the old clipboard.
Uses virtual-key codes, so it works with Arabic or any keyboard layout.
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import sys
import threading
import time

from .clipboard import get_text, qt_html_to_fragment, restore_clipboard, set_clipboard
from .textvars import render

_lock = threading.Lock()
_DEBUG = bool(__import__("os").environ.get("NPASTE_DEBUG"))

VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN, VK_V = 0x10, 0x11, 0x12, 0x5B, 0x5C, 0x56
VK_LEFT, VK_RIGHT = 0x25, 0x27
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x0001, 0x0002

if sys.platform == "win32":
    import ctypes
    _user32 = ctypes.windll.user32

    def _down(vk):
        return bool(_user32.GetAsyncKeyState(vk) & 0x8000)

    def _key(vk, up=False, scan=0, extended=False):
        flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if extended else 0)
        _user32.keybd_event(vk, scan, flags, 0)
else:  # lets the module import on other systems (tests / CI)
    def _down(vk):
        return False

    def _key(vk, up=False, scan=0, extended=False):
        pass


def _held() -> bool:
    return any(_down(vk) for vk in (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN))


def _wait_modifiers_released(timeout: float = 5.0) -> None:
    """The user is still holding Ctrl+Alt when the hotkey fires: wait for release,
    otherwise our Ctrl+V would become Ctrl+Alt+V."""
    end = time.time() + timeout
    while time.time() < end and _held():
        time.sleep(0.015)
    time.sleep(0.03)


def send_ctrl_v() -> None:
    _key(VK_CONTROL, scan=0x1D)
    _key(VK_V, scan=0x2F)
    _key(VK_V, up=True, scan=0x2F)
    _key(VK_CONTROL, up=True, scan=0x1D)


def _move_back(count: int, use_right: bool) -> None:
    vk, scan = (VK_RIGHT, 0x4D) if use_right else (VK_LEFT, 0x4B)
    for _ in range(count):
        _key(vk, scan=scan, extended=True)
        _key(vk, up=True, scan=scan, extended=True)
        time.sleep(0.003)


def paste(text: str, qt_html: str | None = None, cursor_keys: str = "auto") -> None:
    """cursor_keys: 'auto' (Right for Arabic text, Left otherwise), 'left', 'right'."""
    if not text and not qt_html:
        return
    with _lock:  # never run two pastes on top of each other
        _wait_modifiers_released()
        previous = get_text()

        fragment = qt_html_to_fragment(qt_html) if qt_html else None
        text, fragment, back, rtl = render(text, fragment, clipboard=previous or "")
        set_clipboard(text, fragment)
        time.sleep(0.05)
        if _DEBUG:
            print("paste: clipboard now", repr((get_text() or "")[:40]), flush=True)
        send_ctrl_v()
        if back:
            time.sleep(0.15)    # let the app finish inserting before moving
            use_right = rtl if cursor_keys == "auto" else cursor_keys == "right"
            _move_back(back, use_right)
        time.sleep(0.4)        # give the target app time to read the clipboard

        if previous:
            try:
                set_clipboard(previous)
            except OSError:
                pass


def paste_text(text: str) -> None:
    paste(text)


def paste_clip(items) -> None:
    """Pastes an exact copy (all formats, e.g. from Word), then restores the
    previous clipboard text."""
    if not items:
        return
    with _lock:
        _wait_modifiers_released()
        previous = get_text()
        restore_clipboard(items)
        time.sleep(0.08)
        send_ctrl_v()
        time.sleep(0.9)        # big Word content takes a moment to read
        if previous:
            try:
                set_clipboard(previous)
            except OSError:
                pass
