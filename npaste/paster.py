"""Pastes text at the cursor of the focused app, then restores the clipboard.

Uses virtual-key codes directly, so it works with Arabic or any keyboard layout.
"""
import sys
import threading
import time

import pyperclip

_lock = threading.Lock()

VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN, VK_V = 0x10, 0x11, 0x12, 0x5B, 0x5C, 0x56
KEYEVENTF_KEYUP = 0x0002

if sys.platform == "win32":
    import ctypes
    _user32 = ctypes.windll.user32

    def _down(vk):
        return bool(_user32.GetAsyncKeyState(vk) & 0x8000)

    def _key(vk, up=False):
        _user32.keybd_event(vk, 0, KEYEVENTF_KEYUP if up else 0, 0)
else:  # lets the module import on other systems (tests / CI)
    def _down(vk):
        return False

    def _key(vk, up=False):
        pass


def _wait_modifiers_released(timeout: float = 1.5) -> None:
    """The user is still holding Ctrl+Alt when the hotkey fires: wait for release,
    otherwise our Ctrl+V would become Ctrl+Alt+V."""
    end = time.time() + timeout
    while time.time() < end:
        if not any(_down(vk) for vk in (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)):
            return
        time.sleep(0.015)


def send_ctrl_v() -> None:
    _key(VK_CONTROL)
    _key(VK_V)
    _key(VK_V, up=True)
    _key(VK_CONTROL, up=True)


def paste_text(text: str) -> None:
    if not text:
        return
    with _lock:  # never run two pastes on top of each other
        _wait_modifiers_released()
        try:
            previous = pyperclip.paste()
        except pyperclip.PyperclipException:
            previous = None

        pyperclip.copy(text)
        time.sleep(0.05)
        send_ctrl_v()
        time.sleep(0.4)  # give the target app time to read the clipboard

        if previous:
            try:
                pyperclip.copy(previous)
            except pyperclip.PyperclipException:
                pass
