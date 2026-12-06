"""Global hotkey registration and capture (uses the `keyboard` package)."""
import threading

import keyboard

MODIFIERS = {"ctrl", "alt", "shift", "windows", "left windows", "right windows",
             "alt gr", "right alt", "left alt", "right ctrl", "left ctrl",
             "right shift", "left shift"}


def normalize(hotkey: str) -> str:
    parts = [p.strip().lower() for p in hotkey.split("+") if p.strip()]
    if not parts:
        return ""
    return keyboard.get_hotkey_name(parts)


def validate(hotkey: str) -> str | None:
    """Returns an Arabic error message, or None if the hotkey is usable."""
    parts = [p.strip() for p in hotkey.split("+") if p.strip()]
    mods = [p for p in parts if p in MODIFIERS]
    keys = [p for p in parts if p not in MODIFIERS]
    if not mods:
        return "لازم الاختصار يحتوي Ctrl أو Alt أو Shift"
    if not keys:
        return "لازم الاختصار يحتوي زر عادي (رقم أو حرف) وية Ctrl/Alt"
    if hotkey in {"ctrl+c", "ctrl+v", "ctrl+x", "ctrl+z", "ctrl+a", "ctrl+s", "alt+f4",
                  "ctrl+alt+delete"}:
        return "هذا اختصار أساسي بالويندوز، اختار غيره"
    return None


def pretty(hotkey: str) -> str:
    """ctrl+alt+1  ->  Ctrl + Alt + 1"""
    if not hotkey:
        return "بدون اختصار"
    return " + ".join(p.capitalize() if len(p) > 1 else p.upper() for p in hotkey.split("+"))


class HotkeyManager:
    def __init__(self, on_trigger):
        self.on_trigger = on_trigger      # called with snippet id (in a worker thread)
        self._handles: dict[str, object] = {}
        self.paused = False

    def register_all(self, snippets) -> list:
        """(Re)registers every snippet's hotkey. Returns snippets that failed."""
        self.clear()
        failed = []
        if self.paused:
            return failed
        for s in snippets:
            if not s.hotkey:
                continue
            try:
                # suppress=True: the target app (Excel/Word...) never sees the combo
                self._handles[s.id] = keyboard.add_hotkey(
                    s.hotkey, self._fire, args=(s.id,), suppress=True)
            except (ValueError, KeyError):
                failed.append(s)
        return failed

    def clear(self) -> None:
        for h in self._handles.values():
            try:
                keyboard.remove_hotkey(h)
            except (KeyError, ValueError):
                pass
        self._handles.clear()

    def _fire(self, sid: str) -> None:
        threading.Thread(target=self.on_trigger, args=(sid,), daemon=True).start()


def capture_hotkey(callback) -> None:
    """Waits (in a thread) for the user to press a combo, then calls callback(hotkey)."""
    def worker():
        try:
            hk = keyboard.read_hotkey(suppress=False)
        except Exception:  # noqa: BLE001 - keyboard can raise odd errors
            hk = ""
        callback(normalize(hk))
    threading.Thread(target=worker, daemon=True).start()
