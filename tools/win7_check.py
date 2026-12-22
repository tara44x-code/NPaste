"""CI check: the Python + Qt DLLs we bundle must not import Windows 8+ only APIs
(e.g. api-ms-win-core-path-l1-1-0.dll, the error Windows 7 shows for Python 3.9+)."""
import glob
import os
import sys

import pefile

WIN8_PLUS = ("api-ms-win-core-path-", "api-ms-win-core-winrt", "api-ms-win-core-synch-l1-2",
             "api-ms-win-core-libraryloader-l1-2", "api-ms-win-core-memory-l1-1-3",
             "api-ms-win-shcore-", "api-ms-win-core-version-l1-1-1")

roots = [sys.base_prefix]
try:
    import PySide2
    roots.append(os.path.dirname(PySide2.__file__))
    import shiboken2
    roots.append(os.path.dirname(shiboken2.__file__))
except ImportError:
    pass

bad, checked = [], 0
for root in roots:
    for path in glob.glob(os.path.join(root, "**", "*.*"), recursive=True):
        if not path.lower().endswith((".dll", ".pyd", ".exe")):
            continue
        try:
            pe = pefile.PE(path, fast_load=True)
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        except Exception:  # noqa: BLE001
            continue
        checked += 1
        for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
            name = entry.dll.decode(errors="ignore").lower()
            if name.startswith(WIN8_PLUS):
                bad.append((os.path.relpath(path, root), name))
print(f"Windows 7 check: {checked} files scanned, {len(bad)} problems")
for f, dll in bad[:40]:
    print("  ", f, "->", dll)
# Only the files we actually ship matter; report but fail just for the core ones
core = [b for b in bad if b[0].lower().startswith(("python3", "qt5", "pyside2", "shiboken2"))
        or "\\qt5" in b[0].lower() or b[0].lower().endswith(("qt5core.dll", "qt5gui.dll", "qt5widgets.dll"))]
sys.exit(1 if core else 0)
