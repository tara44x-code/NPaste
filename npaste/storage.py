"""Saving / loading snippets to %APPDATA%/NPASTE/snippets.json."""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import base64
import json
import os
import shutil
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field, fields

from . import APP_NAME
from .keys import normalize


def data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


@dataclass
class Snippet:
    title: str
    text: str
    hotkey: str = ""
    abbr: str = ""          # free shortcut word, e.g. «شعبة١» + Space
    group: str = ""         # folder / category
    kind: str = "text"      # text | clip (exact copy from Word…) | template (Word file)
    clip: str = ""          # file name in clips/ for kind == "clip"
    template: str = ""      # path of the Word file for kind == "template"
    rich: bool = False      # paste with formatting
    html: str = ""          # QTextEdit html when rich
    uses: int = 0
    last_used: float = 0.0
    created: float = field(default_factory=time.time)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @classmethod
    def from_dict(cls, d: dict) -> "Snippet":
        allowed = {f.name for f in fields(cls)}
        s = cls(**{k: v for k, v in d.items() if k in allowed})
        s.hotkey = normalize(s.hotkey)
        return s


# examples shipped by older versions – removed automatically (the app starts empty)
OLD_EXAMPLES = {
    ("ترحيب", "السلام عليكم ورحمة الله وبركاته،\nتحية طيبة وبعد..."),
    ("ختام رسمي", "مع فائق الشكر والتقدير."),
}


class Store:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(data_dir(), "snippets.json")
        self.snippets: list[Snippet] = []
        self.settings: dict = {"paused": False, "theme": "neon", "tray_hint_shown": False,
                               "palette_hotkey": "ctrl+alt+space", "cursor_keys": "right",
                               "sort": "usage"}
        self._lock = threading.Lock()
        self._migrate_from_v1()
        self.load()
        try:
            self.daily_backup()
        except OSError:
            pass

    def _migrate_from_v1(self) -> None:
        """v1 was called NeonPaste and kept its data in %APPDATA%/NeonPaste."""
        if os.path.exists(self.path):
            return
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        old = os.path.join(base, "NeonPaste", "snippets.json")
        if os.path.exists(old):
            shutil.copy(old, self.path)

    def load(self) -> None:
        if not os.path.exists(self.path):
            self.snippets = []
            self.settings["examples_removed"] = True
            self.save()
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self.snippets = [Snippet.from_dict(s) for s in data.get("snippets", [])]
            self.settings.update(data.get("settings", {}))
            if not self.settings.get("cursor_right_default"):
                # v3.1: «يمين» works best with Word, make it the default
                self.settings["cursor_keys"] = "right"
                self.settings["cursor_right_default"] = True
                self.save()
            if not self.settings.get("examples_removed"):
                self.snippets = [x for x in self.snippets
                                 if (x.title, x.text) not in OLD_EXAMPLES]
                self.settings["examples_removed"] = True
                self.save()
        except (OSError, ValueError, TypeError):
            shutil.copy(self.path, self.path + f".broken-{int(time.time())}")
            self.snippets = []

    def save(self) -> None:
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"snippets": [asdict(s) for s in self.snippets],
                           "settings": self.settings}, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)

    def get(self, sid: str | None) -> Snippet | None:
        return next((s for s in self.snippets if s.id == sid), None)

    def find_by_hotkey(self, hotkey: str, exclude_id: str | None = None) -> Snippet | None:
        return next((s for s in self.snippets
                     if s.hotkey and s.hotkey == hotkey and s.id != exclude_id), None)

    def find_by_abbr(self, word: str, exclude_id: str | None = None) -> Snippet | None:
        from .expander import norm
        w = norm(word)
        return next((s for s in self.snippets
                     if s.abbr and norm(s.abbr) == w and s.id != exclude_id), None)

    def upsert(self, snippet: Snippet) -> None:
        for i, s in enumerate(self.snippets):
            if s.id == snippet.id:
                self.snippets[i] = snippet
                break
        else:
            self.snippets.append(snippet)
        self.save()

    def delete(self, sid: str) -> None:
        self.snippets = [s for s in self.snippets if s.id != sid]
        self.save()

    # ------------------------------------------------------------ groups / usage
    def groups(self) -> list[str]:
        return sorted({s.group for s in self.snippets if s.group})

    def mark_used(self, sid: str) -> None:
        s = self.get(sid)
        if s:
            s.uses += 1
            s.last_used = time.time()
            self.save()

    # ------------------------------------------------------------ exact copies
    def clips_dir(self) -> str:
        d = os.path.join(os.path.dirname(self.path), "clips")
        os.makedirs(d, exist_ok=True)
        return d

    def write_clip(self, sid: str, blob: bytes) -> str:
        """Saves a capture; returns its file name. Old files are kept so that
        restoring a backup still finds them."""
        name = f"{sid}-{int(time.time())}.npclip"
        with open(os.path.join(self.clips_dir(), name), "wb") as f:
            f.write(blob)
        return name

    def read_clip(self, name: str) -> bytes:
        with open(os.path.join(self.clips_dir(), name), "rb") as f:
            return f.read()

    # ------------------------------------------------------------ export / import
    def export_to(self, path: str) -> int:
        items = []
        for s in self.snippets:
            d = asdict(s)
            if s.kind == "clip" and s.clip:
                try:
                    d["clip_data"] = base64.b64encode(self.read_clip(s.clip)).decode()
                except OSError:
                    pass
            items.append(d)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"app": APP_NAME, "snippets": items}, f, ensure_ascii=False, indent=2)
        return len(self.snippets)

    def import_from(self, path: str) -> tuple[int, int]:
        """Adds the file's snippets. Hotkeys / words already in use are cleared
        on the imported copy. Returns (added, conflicts)."""
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        items = data.get("snippets", data) if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError("not an NPASTE file")
        self.backup_now("before-import")
        added = conflicts = 0
        from .expander import norm
        for d in items:
            s = Snippet.from_dict(d)
            s.id, s.uses, s.last_used = uuid.uuid4().hex, 0, 0.0
            if s.kind == "clip" and d.get("clip_data"):
                s.clip = self.write_clip(s.id, base64.b64decode(d["clip_data"]))
            if s.hotkey and self.find_by_hotkey(s.hotkey):
                s.hotkey, conflicts = "", conflicts + 1
            if s.abbr and self.find_by_abbr(s.abbr):
                s.abbr, conflicts = "", conflicts + 1
            if any(x.title == s.title and x.text == s.text for x in self.snippets):
                continue  # exact duplicate
            self.snippets.append(s)
            added += 1
        self.save()
        return added, conflicts

    # ------------------------------------------------------------ backups
    def backup_dir(self) -> str:
        d = os.path.join(os.path.dirname(self.path), "backups")
        os.makedirs(d, exist_ok=True)
        return d

    def daily_backup(self, keep: int = 30) -> None:
        if not os.path.exists(self.path) or not self.snippets:
            return
        target = os.path.join(self.backup_dir(), f"snippets-{time.strftime('%Y-%m-%d')}.json")
        if not os.path.exists(target):
            shutil.copy(self.path, target)
        daily = sorted(f for f in os.listdir(self.backup_dir())
                       if f.startswith("snippets-") and f.count("-") == 3)
        for old in daily[:-keep]:
            os.remove(os.path.join(self.backup_dir(), old))

    def backup_now(self, reason: str) -> None:
        if os.path.exists(self.path) and self.snippets:
            name = f"manual-{time.strftime('%Y-%m-%d_%H%M%S')}-{reason}.json"
            shutil.copy(self.path, os.path.join(self.backup_dir(), name))

    def list_backups(self) -> list[tuple[str, str, int]]:
        """[(path, label, count)], newest first."""
        out = []
        for f in os.listdir(self.backup_dir()):
            if not f.endswith(".json"):
                continue
            path = os.path.join(self.backup_dir(), f)
            try:
                with open(path, encoding="utf-8") as fh:
                    n = len(json.load(fh).get("snippets", []))
            except (OSError, ValueError, AttributeError):
                continue
            stamp = time.strftime("%Y/%m/%d  %H:%M", time.localtime(os.path.getmtime(path)))
            kind = "قبل الاستيراد" if "before-import" in f else (
                "قبل الاسترجاع" if "before-restore" in f else "يومية")
            out.append((path, f"{stamp}  ·  {n} موضوع  ·  {kind}", os.path.getmtime(path)))
        out.sort(key=lambda x: x[2], reverse=True)
        return [(p, label, 0) for p, label, _ in out]

    def restore(self, path: str) -> int:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        snippets = [Snippet.from_dict(s) for s in data.get("snippets", [])]
        self.backup_now("before-restore")
        self.snippets = snippets
        self.save()
        return len(snippets)
