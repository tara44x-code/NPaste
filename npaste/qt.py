"""Qt binding selector – import this before anything from PySide6.

64-bit Windows uses PySide6 (Qt 6). 32-bit Windows has no PySide6, so we fall
back to PySide2 (Qt 5) and register it under the PySide6 names, filling in the
few classes that moved between Qt 5 and Qt 6. The rest of the code can then
keep importing from PySide6.
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import sys

try:
    import PySide6  # noqa: F401
    from PySide6 import QtCore, QtGui, QtWidgets  # noqa: F401
    QT6 = True
except ImportError:
    import PySide2
    from PySide2 import QtCore, QtGui, QtWidgets
    QT6 = False
    # moved from QtWidgets (Qt 5) to QtGui (Qt 6)
    QtGui.QAction = QtWidgets.QAction
    QtGui.QShortcut = QtWidgets.QShortcut
    sys.modules["PySide6"] = PySide2
    sys.modules["PySide6.QtCore"] = QtCore
    sys.modules["PySide6.QtGui"] = QtGui
    sys.modules["PySide6.QtWidgets"] = QtWidgets
    # Qt 6 scales for high-DPI screens by default; Qt 5 needs to be asked
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)

# font weights: Qt 6 uses 100-900, Qt 5 uses 0-99
WEIGHT_NORMAL, WEIGHT_BOLD = (400, 700) if QT6 else (50, 75)


def qexec(obj, *args):
    """obj.exec() on Qt 6, obj.exec_() on Qt 5."""
    fn = getattr(obj, "exec", None) or getattr(obj, "exec_")
    return fn(*args)
