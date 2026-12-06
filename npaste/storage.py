"""Saving / loading snippets to %APPDATA%/NPASTE/snippets.json."""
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
        self.settings: dict = {"paused": False, "theme": "neon", "tray_hint_shown": False}
        self._lock = threading.Lock()
        self._migrate_from_v1()
        self.load()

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
