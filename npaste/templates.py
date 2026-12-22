"""«قوالب الكتب»: a snippet can point at a Word file. Triggering it opens a NEW
document based on that file (the original is never changed), with variables
such as {التاريخ} filled in – also inside headers, footers and text boxes.
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import glob
import os
import re
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from xml.sax.saxutils import escape

from .textvars import CURSOR_TOKENS, values

DOC_CT = b"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
TPL_CT = b"application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml"
FILLABLE = (".docx", ".dotx")
TEMPLATE_EXTS = ("*.docx", "*.dotx", "*.doc", "*.dot")
_PARTS = re.compile(r"word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$")


def _token_regex(token: str) -> re.Pattern:
    # Word often splits "{التاريخ}" into several runs: allow XML tags between letters
    return re.compile("(?:<[^>]+>)*".join(re.escape(ch) for ch in token))


def fill_docx(src: str, dst: str, vals: dict[str, str]) -> int:
    """Copies src to dst (as a .dotx template) with tokens replaced.
    Returns how many tokens were replaced."""
    count = 0
    patterns = [(_token_regex(t), escape(v)) for t, v in vals.items()]
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if _PARTS.match(item.filename):
                xml = data.decode("utf-8")
                for rx, val in patterns:
                    xml, n = rx.subn(lambda _m, v=val: v, xml)
                    count += n
                data = xml.encode("utf-8")
            elif item.filename == "[Content_Types].xml":
                data = data.replace(DOC_CT, TPL_CT)   # so Word opens it as a template
            zout.writestr(item, data)
    return count


def _temp_dir() -> str:
    d = os.path.join(tempfile.gettempdir(), "NPASTE-templates")
    os.makedirs(d, exist_ok=True)
    for old in glob.glob(os.path.join(d, "*")):          # tidy files older than a day
        try:
            if time.time() - os.path.getmtime(old) > 86400:
                os.remove(old)
        except OSError:
            pass
    return d


def prepare(path: str, clipboard: str = "") -> str:
    """Returns the file to open: a filled temporary copy for .docx/.dotx,
    otherwise the original."""
    if os.path.splitext(path)[1].lower() not in FILLABLE:
        return path
    vals = values(datetime.now(), clipboard)
    vals.update({t: "" for t in CURSOR_TOKENS})
    base = os.path.splitext(os.path.basename(path))[0]
    dst = os.path.join(_temp_dir(), f"{base}-{int(time.time() * 1000)}.dotx")
    fill_docx(path, dst, vals)
    return dst


def open_template(path: str, clipboard: str = "") -> None:
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    target = prepare(path, clipboard)
    if sys.platform != "win32":
        return
    try:
        os.startfile(target, "new")      # "New": a new untitled document from it
    except OSError:
        os.startfile(target)
