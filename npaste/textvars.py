"""Variables such as {التاريخ} and the {هنا} cursor marker."""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import html as _html
import re
from datetime import datetime

WEEKDAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
MONTHS = ["كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب",
          "أيلول", "تشرين الأول", "تشرين الثاني", "كانون الأول"]
CURSOR_TOKENS = ("{هنا}", "{cursor}")
_ARABIC = re.compile("[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")

# shown in the editor's "insert" menu: (label, token)
MENU = [
    ("التاريخ  ٧/١٢/٢٠٢٦", "{التاريخ}"),
    ("الوقت  ١٠:٣٠ ص", "{الوقت}"),
    ("اسم اليوم", "{اليوم}"),
    ("اسم الشهر", "{الشهر}"),
    ("السنة", "{السنة}"),
    ("محتوى الحافظة", "{الحافظة}"),
    ("مكان المؤشر بعد اللصق", "{هنا}"),
]


def values(now: datetime, clipboard: str) -> dict[str, str]:
    hour12 = now.hour % 12 or 12
    ampm = "ص" if now.hour < 12 else "م"
    v = {
        "{التاريخ}": f"{now.day}/{now.month}/{now.year}",
        "{الوقت}": f"{hour12}:{now.minute:02d} {ampm}",
        "{اليوم}": WEEKDAYS[now.weekday()],
        "{الشهر}": MONTHS[now.month - 1],
        "{السنة}": str(now.year),
        "{الحافظة}": clipboard or "",
    }
    for en, ar in (("{date}", "{التاريخ}"), ("{time}", "{الوقت}"), ("{day}", "{اليوم}"),
                   ("{month}", "{الشهر}"), ("{year}", "{السنة}"), ("{clipboard}", "{الحافظة}")):
        v[en] = v[ar]
    return v


def render(text: str, html: str | None = None, now: datetime | None = None,
           clipboard: str = ""):
    """Returns (text, html, chars_after_cursor, rtl_after_cursor)."""
    vals = values(now or datetime.now(), clipboard)
    for token, val in vals.items():
        text = text.replace(token, val)
        if html:
            html = html.replace(token, _html.escape(val).replace("\n", "<br>"))

    back, rtl = 0, False
    positions = [text.find(t) for t in CURSOR_TOKENS if t in text]
    if positions:
        cut = min(positions)
        after = text[cut:]
        for t in CURSOR_TOKENS:
            after = after.replace(t, "")
        back = len(after.replace("\r\n", "\n"))
        rtl = bool(_ARABIC.search(after))
    for t in CURSOR_TOKENS:
        text = text.replace(t, "")
        if html:
            html = html.replace(t, "")
    return text, html, back, rtl
