"""Global hotkeys (works in any app) using the `keyboard` package."""
import threading

from .keys import to_scan_codes


class HotkeyManager:
    def __init__(self, on_trigger):
        self.on_trigger = on_trigger    # called with a snippet id, in a worker thread
        self._handles: list = []
        self.paused = False

    def register_all(self, snippets, extra=()) -> list:
        """(Re)registers every snippet's hotkey, plus `extra` (hotkey, callback)
        pairs such as the quick-search palette. Returns snippets that failed."""
        import keyboard
        self.clear()
        failed = []
        if self.paused:
            return failed
        for hk, cb in extra:
            if hk:
                try:
                    self._handles.append(keyboard.add_hotkey(
                        to_scan_codes(hk), cb, suppress=True))
                except Exception:  # noqa: BLE001
                    pass
        for s in snippets:
            if not s.hotkey:
                continue
            try:
                # suppress=True: the focused app never receives the combo itself
                self._handles.append(keyboard.add_hotkey(
                    to_scan_codes(s.hotkey), self._fire, args=(s.id,), suppress=True))
            except Exception:  # noqa: BLE001
                failed.append(s)
        return failed

    def clear(self) -> None:
        if not self._handles:
            return
        import keyboard
        for h in self._handles:
            try:
                keyboard.remove_hotkey(h)
            except Exception:  # noqa: BLE001
                pass
        self._handles.clear()

    def _fire(self, sid: str) -> None:
        threading.Thread(target=self.on_trigger, args=(sid,), daemon=True).start()
