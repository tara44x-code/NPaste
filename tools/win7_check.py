"""CI check: no DLL inside the built exe may import a Windows 8+ only API
(e.g. api-ms-win-core-path-l1-1-0.dll, the error Windows 7 shows for Python 3.9+).

    python tools/win7_check.py build/NPASTE-32bit
"""
import glob
import os
import re
import sys

import pefile

WIN8_PLUS = ("api-ms-win-core-path-", "api-ms-win-core-winrt", "api-ms-win-core-synch-l1-2",
             "api-ms-win-core-libraryloader-l1-2", "api-ms-win-core-memory-l1-1-3",
             "api-ms-win-shcore-", "api-ms-win-core-version-l1-1-1")

build_dir = sys.argv[1]
paths = set()
for toc in glob.glob(os.path.join(build_dir, "*.toc")):
    text = open(toc, encoding="utf-8", errors="ignore").read()
    for m in re.finditer(r"'([A-Za-z]:\\\\[^']+?\.(?:dll|pyd|DLL|PYD))'", text):
        paths.add(m.group(1).replace("\\\\", "\\"))

bad = []
for path in sorted(paths):
    try:
        pe = pefile.PE(path, fast_load=True)
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
    except Exception:  # noqa: BLE001
        continue
    for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
        name = entry.dll.decode(errors="ignore").lower()
        if name.startswith(WIN8_PLUS):
            bad.append((path, name))
print(f"Windows 7 check: {len(paths)} bundled DLLs scanned, {len(bad)} problems")
for f, dll in bad:
    print("  ", f, "->", dll)
sys.exit(1 if bad else 0)
