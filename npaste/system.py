"""Windows integration: start-with-Windows, single instance, resource paths."""
import os
import sys

from . import APP_NAME

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(*parts: str) -> str:
    """Works both from source and from a PyInstaller .exe."""
    return os.path.join(getattr(sys, "_MEIPASS", _ROOT), *parts)


def _launch_command() -> str:
    """--tray: start hidden next to the clock (no window)."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --tray'
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pyw}" "{os.path.join(_ROOT, "main.py")}" --tray'


def is_autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    if sys.platform != "win32":
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


def refresh_autostart() -> None:
    """Keeps the start-with-Windows entry pointing at this exe with --tray
    (older versions registered it without the flag, or from another folder)."""
    try:
        if is_autostart_enabled():
            set_autostart(True)
    except OSError:
        pass


_mutex = None


def acquire_single_instance() -> bool:
    """False if NPASTE is already running."""
    global _mutex
    if sys.platform != "win32":
        return True
    import ctypes
    _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, f"Local\\{APP_NAME}_mutex")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


# ------------------------------------------------------------ window focus
def get_foreground() -> int:
    if sys.platform != "win32":
        return 0
    import ctypes
    return ctypes.windll.user32.GetForegroundWindow() or 0


def force_foreground(hwnd: int) -> None:
    """Bring a window to the front even when our process is not the active one
    (Windows normally refuses; attaching to the active thread's input allows it)."""
    if sys.platform != "win32" or not hwnd:
        return
    import ctypes
    from ctypes import wintypes
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    u.GetForegroundWindow.restype = wintypes.HWND
    fg = u.GetForegroundWindow()
    fg_tid = u.GetWindowThreadProcessId(fg, None) if fg else 0
    me = k.GetCurrentThreadId()
    attached = bool(fg_tid and fg_tid != me and u.AttachThreadInput(fg_tid, me, True))
    try:
        u.ShowWindow(wintypes.HWND(hwnd), 5)          # SW_SHOW
        u.BringWindowToTop(wintypes.HWND(hwnd))
        u.SetForegroundWindow(wintypes.HWND(hwnd))
    finally:
        if attached:
            u.AttachThreadInput(fg_tid, me, False)
