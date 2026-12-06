"""System-tray icon (next to the clock)."""
import pystray
from PIL import Image

from . import APP_NAME
from .system import resource_path


class Tray:
    def __init__(self, on_open, on_toggle_pause, is_paused, on_quit):
        image = Image.open(resource_path("assets", "icon.png"))
        menu = pystray.Menu(
            pystray.MenuItem("فتح NeonPaste", lambda: on_open(), default=True),
            pystray.MenuItem("إيقاف مؤقت", lambda: on_toggle_pause(),
                             checked=lambda _: is_paused()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("خروج", lambda: on_quit()),
        )
        self.icon = pystray.Icon(APP_NAME, image, APP_NAME, menu)

    def start(self):
        self.icon.run_detached()

    def notify(self, message: str):
        try:
            self.icon.notify(message, APP_NAME)
        except Exception:  # noqa: BLE001 - not all backends support notify
            pass

    def refresh(self):
        self.icon.update_menu()

    def stop(self):
        self.icon.stop()
