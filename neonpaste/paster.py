"""Pastes text at the cursor in whatever app is focused, then restores the clipboard."""
import threading
import time

import keyboard
import pyperclip

_HELD = ("ctrl", "alt", "shift", "windows")
_lock = threading.Lock()


def _wait_modifiers_released(timeout: float = 1.5) -> None:
    """The user is still holding Ctrl+Alt when the hotkey fires; wait for release
    so our Ctrl+V doesn't become Ctrl+Alt+V."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            if not any(keyboard.is_pressed(k) for k in _HELD):
                return
        except Exception:  # noqa: BLE001
            return
        time.sleep(0.015)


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
        keyboard.send("ctrl+v")
        time.sleep(0.4)  # give the target app time to read the clipboard

        if previous:  # restore what the user had copied before
            try:
                pyperclip.copy(previous)
            except pyperclip.PyperclipException:
                pass
