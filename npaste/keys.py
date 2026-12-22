"""Hotkey names ("ctrl+alt+1") <-> Windows key codes.

Hotkeys are stored as English names and registered by virtual-key code,
so they work the same whether the keyboard layout is Arabic or English.
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support

MOD_ORDER = ("ctrl", "alt", "shift", "win")
MOD_SCANS = {"ctrl": (29,), "alt": (56,), "shift": (42, 54), "win": (91, 92)}
ALIASES = {"control": "ctrl", "windows": "win", "left windows": "win",
           "right windows": "win", "left ctrl": "ctrl", "right ctrl": "ctrl",
           "left alt": "alt", "right alt": "alt", "alt gr": "alt",
           "left shift": "shift", "right shift": "shift", "meta": "win"}

KEY_SCANS: dict[str, tuple[int, ...]] = {}
for _i, _ch in enumerate("1234567890"):
    KEY_SCANS[_ch] = (2 + _i,)
for _row, _start in (("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)):
    for _i, _ch in enumerate(_row):
        KEY_SCANS[_ch] = (_start + _i,)
for _i in range(10):
    KEY_SCANS[f"f{_i + 1}"] = (59 + _i,)
KEY_SCANS["f11"] = (87,)
KEY_SCANS["f12"] = (88,)
KEY_SCANS["space"] = (57,)

# Windows virtual-key codes for the recorder
MODIFIER_VKS = {0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5}

RESERVED = {"ctrl+c", "ctrl+v", "ctrl+x", "ctrl+z", "ctrl+y", "ctrl+a", "ctrl+s",
            "alt+f4", "ctrl+f4", "alt+tab"}


def parse(hotkey: str):
    """'Ctrl + Alt + 1' -> (['ctrl', 'alt'], '1')  or None."""
    if not hotkey:
        return None
    mods, key = set(), None
    for part in hotkey.lower().split("+"):
        part = ALIASES.get(part.strip(), part.strip())
        if part in MOD_SCANS:
            mods.add(part)
        elif part in KEY_SCANS and key is None:
            key = part
        else:
            return None
    if key is None:
        return None
    return [m for m in MOD_ORDER if m in mods], key


def normalize(hotkey: str) -> str:
    p = parse(hotkey)
    return "+".join(p[0] + [p[1]]) if p else ""


MOD_FLAGS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8}   # RegisterHotKey


def to_vk_mods(hotkey: str) -> tuple[int, int]:
    """'ctrl+alt+1' -> (MOD_CONTROL | MOD_ALT, VK '1') for RegisterHotKey.
    Virtual-key codes for digits, Latin letters and F-keys are the same in the
    Arabic and English layouts, so hotkeys work with either."""
    mods, key = parse(hotkey)
    flags = 0
    for m in mods:
        flags |= MOD_FLAGS[m]
    if key == "space":
        vk = 0x20
    elif len(key) == 1:
        vk = ord(key.upper())
    else:
        vk = 0x6F + int(key[1:])          # f1 -> 0x70
    return flags, vk


def from_vk(vk: int, ctrl: bool, alt: bool, shift: bool, win: bool) -> str | None:
    if 0x30 <= vk <= 0x39:
        key = chr(vk)
    elif 0x41 <= vk <= 0x5A:
        key = chr(vk).lower()
    elif 0x70 <= vk <= 0x7B:
        key = f"f{vk - 0x6F}"
    elif vk == 0x20:
        key = "space"
    else:
        return None
    mods = [m for m, on in zip(MOD_ORDER, (ctrl, alt, shift, win)) if on]
    return "+".join(mods + [key])


def validate(hotkey: str) -> str | None:
    """Arabic error message, or None when the hotkey is fine."""
    p = parse(hotkey)
    if not p:
        return "اختصار غير مفهوم"
    mods, key = p
    if hotkey in RESERVED:
        return "هذا اختصار أساسي بالويندوز، اختار غيره"
    if key == "space" or not key.startswith("f") or len(key) == 1:
        if not set(mods) & {"ctrl", "alt", "win"}:
            return "لازم الاختصار يحتوي Ctrl أو Alt (حتى ما يخرب الكتابة العادية)"
    return None


def pretty(hotkey: str) -> str:
    p = parse(hotkey)
    if not p:
        return ""
    names = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}
    key = "Space" if p[1] == "space" else p[1].upper()
    return " + ".join([names[m] for m in p[0]] + [key])
