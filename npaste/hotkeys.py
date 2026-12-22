"""Global hotkeys through the Windows RegisterHotKey API.

Windows itself watches for the combination and tells us when it is pressed.
There is no keyboard hook, nothing is blocked or replayed, so keys can never
get "stuck" (the old `keyboard`-package hook could leave Ctrl/Alt held down).
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import sys
import threading

from .keys import to_vk_mods

WM_HOTKEY = 0x0312
WM_APP_APPLY = 0x8001
WM_QUIT = 0x0012
MOD_NOREPEAT = 0x4000


class HotkeyManager:
    def __init__(self, on_trigger):
        self.on_trigger = on_trigger      # called with a snippet id, in a worker thread
        self.paused = False
        self._thread = None
        self._tid = 0
        self._ready = threading.Event()
        self._done = threading.Event()
        self._pending: list = []
        self._failed: list = []
        self._actions: dict[int, object] = {}

    # ------------------------------------------------------------ public
    def register_all(self, snippets, extra=()) -> list:
        """(Re)registers every snippet's hotkey plus `extra` (hotkey, callback)
        pairs. Returns the snippets whose hotkey Windows refused (already used
        by another program)."""
        items = []
        if not self.paused:
            items += [(s.hotkey, ("snippet", s)) for s in snippets if s.hotkey]
            items += [(hk, ("callback", cb)) for hk, cb in extra if hk]
        return self._apply(items)

    def clear(self) -> None:
        self._apply([])

    def stop(self) -> None:
        if self._thread and sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)

    # ------------------------------------------------------------ thread
    def _apply(self, items) -> list:
        if sys.platform != "win32":
            return []
        self._ensure_thread()
        import ctypes
        self._pending = items
        self._done.clear()
        ctypes.windll.user32.PostThreadMessageW(self._tid, WM_APP_APPLY, 0, 0)
        self._done.wait(3)
        return [obj for kind, obj in self._failed if kind == "snippet"]

    def _ensure_thread(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="hotkeys", daemon=True)
            self._thread.start()
            self._ready.wait(3)

    def _loop(self):
        import ctypes
        from ctypes import wintypes
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        msg = wintypes.MSG()
        u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)   # create this thread's queue
        self._tid = k.GetCurrentThreadId()
        self._ready.set()
        ids: list[int] = []
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                action = self._actions.get(msg.wParam)
                if action:
                    kind, obj = action
                    target = (lambda s=obj: self.on_trigger(s.id)) if kind == "snippet" else obj
                    threading.Thread(target=target, daemon=True).start()
            elif msg.message == WM_APP_APPLY:
                for i in ids:
                    u.UnregisterHotKey(None, i)
                ids, self._actions, failed = [], {}, []
                for n, (hk, action) in enumerate(self._pending, start=1):
                    try:
                        mods, vk = to_vk_mods(hk)
                    except (TypeError, KeyError):
                        failed.append(action)
                        continue
                    if u.RegisterHotKey(None, n, mods | MOD_NOREPEAT, vk):
                        ids.append(n)
                        self._actions[n] = action
                    else:
                        failed.append(action)
                self._failed = failed
                self._done.set()
        for i in ids:
            u.UnregisterHotKey(None, i)
