"""Main window – neon dark UI built with customtkinter."""
import queue
import sys
from tkinter import messagebox

import customtkinter as ctk
import pyperclip

from . import APP_NAME, __version__
from . import theme as T
from .hotkeys import HotkeyManager, capture_hotkey, pretty, validate
from .paster import paste_text
from .storage import Snippet, Store
from .system import is_autostart_enabled, resource_path, set_autostart
from .tray import Tray

ctk.set_appearance_mode("dark")


def neon_button(master, text, color, hover, command, outline=False, **kw):
    if outline:
        return ctk.CTkButton(master, text=text, command=command, fg_color="transparent",
                             hover_color=T.CARD_HOVER, border_color=color, border_width=2,
                             text_color=color, corner_radius=12, height=40,
                             font=(T.FONT, 14, "bold"), **kw)
    return ctk.CTkButton(master, text=text, command=command, fg_color=color,
                         hover_color=hover, text_color=T.BG, corner_radius=12, height=40,
                         font=(T.FONT, 14, "bold"), **kw)


class App(ctk.CTk):
    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.current_id: str | None = None
        self.pending_hotkey = ""
        self.capturing = False
        self._calls: "queue.Queue" = queue.Queue()   # work handed in from other threads
        self._list_rows: dict[str, ctk.CTkFrame] = {}

        self.title(f"{APP_NAME}  ·  لصق سريع")
        self.geometry("980x640")
        self.minsize(820, 540)
        self.configure(fg_color=T.BG)
        self._set_icon()

        self.hotkeys = HotkeyManager(self._on_hotkey)
        self.hotkeys.paused = bool(store.settings.get("paused"))

        self._build()
        self._refresh_list()
        self._select(store.snippets[0].id if store.snippets else None)
        self._apply_hotkeys()

        self.tray = Tray(on_open=lambda: self._call(self._show),
                         on_toggle_pause=lambda: self._call(self._toggle_pause),
                         is_paused=lambda: self.hotkeys.paused,
                         on_quit=lambda: self._call(self._quit))
        self.tray.start()

        self.protocol("WM_DELETE_WINDOW", self._hide)
        self.bind("<Control-s>", lambda e: self._save())
        self.bind("<Control-n>", lambda e: self._new())
        self.after(80, self._poll_calls)

    # ======================================================== threading helpers
    def _call(self, fn, *args):
        """Run fn on the Tk thread (Tk is not thread-safe)."""
        self._calls.put((fn, args))

    def _poll_calls(self):
        try:
            while True:
                fn, args = self._calls.get_nowait()
                fn(*args)
        except queue.Empty:
            pass
        self.after(80, self._poll_calls)

    def _set_icon(self):
        if sys.platform == "win32":
            ico = resource_path("assets", "icon.ico")
            # customtkinter sets its own icon after ~200 ms, so set ours after that
            self.after(250, lambda: self.iconbitmap(ico))

    # ================================================================== layout
    def _build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self._build_header()
        self._build_sidebar()
        self._build_editor()
        self._build_statusbar()

    def _build_header(self):
        bar = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0, height=76)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(14, 4))
        bar.grid_columnconfigure(1, weight=1)

        logo = ctk.CTkFrame(bar, fg_color="transparent")
        logo.grid(row=0, column=2, sticky="e")
        ctk.CTkLabel(logo, text="NEON", font=(T.FONT_TITLE, 30, "bold"),
                     text_color=T.CYAN).pack(side="left")
        ctk.CTkLabel(logo, text="PASTE", font=(T.FONT_TITLE, 30, "bold"),
                     text_color=T.MAGENTA).pack(side="left", padx=(6, 0))
        ctk.CTkLabel(logo, text=f"  v{__version__}", font=(T.FONT, 11),
                     text_color=T.MUTED).pack(side="left", anchor="s", pady=(0, 6))

        switches = ctk.CTkFrame(bar, fg_color="transparent")
        switches.grid(row=0, column=0, sticky="w")
        self.active_switch = ctk.CTkSwitch(
            switches, text="الاختصارات شغالة", command=self._toggle_pause,
            progress_color=T.GREEN, button_color=T.TEXT, button_hover_color=T.CYAN,
            fg_color=T.BORDER, text_color=T.TEXT, font=(T.FONT, 13))
        self.active_switch.pack(side="left", padx=(0, 18))
        if not self.hotkeys.paused:
            self.active_switch.select()

        self.autostart_switch = ctk.CTkSwitch(
            switches, text="يشتغل وية الويندوز", command=self._toggle_autostart,
            progress_color=T.PURPLE, button_color=T.TEXT, button_hover_color=T.CYAN,
            fg_color=T.BORDER, text_color=T.TEXT, font=(T.FONT, 13))
        self.autostart_switch.pack(side="left")
        if is_autostart_enabled():
            self.autostart_switch.select()

        # neon underline
        line = ctk.CTkFrame(self, height=2, fg_color=T.CYAN, corner_radius=0)
        line.grid(row=0, column=0, columnspan=2, sticky="sew", padx=20)

    def _build_sidebar(self):
        side = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=18, width=320,
                            border_width=1, border_color=T.BORDER)
        side.grid(row=1, column=1, sticky="nsew", padx=(8, 20), pady=14)
        side.grid_propagate(False)
        side.grid_columnconfigure(0, weight=1)
        side.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(side, text="المواضيع", font=(T.FONT, 18, "bold"),
                     text_color=T.TEXT, anchor="e").grid(row=0, column=0, sticky="ew",
                                                          padx=16, pady=(14, 6))

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._refresh_list())
        ctk.CTkEntry(side, textvariable=self.search_var, placeholder_text="🔍  بحث...",
                     justify="right", fg_color=T.CARD, border_color=T.BORDER,
                     text_color=T.TEXT, corner_radius=10, height=36,
                     font=(T.FONT, 13)).grid(row=1, column=0, sticky="ew", padx=14)

        self.list_frame = ctk.CTkScrollableFrame(
            side, fg_color="transparent", scrollbar_button_color=T.BORDER,
            scrollbar_button_hover_color=T.PURPLE)
        self.list_frame.grid(row=2, column=0, sticky="nsew", padx=6, pady=8)
        self.list_frame.grid_columnconfigure(0, weight=1)

        neon_button(side, "＋  موضوع جديد", T.CYAN, T.CYAN_DIM, self._new).grid(
            row=3, column=0, sticky="ew", padx=14, pady=(0, 14))

    def _build_editor(self):
        ed = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=18,
                          border_width=1, border_color=T.BORDER)
        ed.grid(row=1, column=0, sticky="nsew", padx=(20, 8), pady=14)
        ed.grid_columnconfigure(0, weight=1)
        ed.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(ed, text="العنوان", text_color=T.MUTED, font=(T.FONT, 13),
                     anchor="e").grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 2))
        self.title_entry = ctk.CTkEntry(
            ed, justify="right", fg_color=T.CARD, border_color=T.BORDER,
            text_color=T.TEXT, corner_radius=10, height=40, font=(T.FONT, 15))
        self.title_entry.grid(row=1, column=0, sticky="ew", padx=20)

        ctk.CTkLabel(ed, text="النص اللي ينلصق", text_color=T.MUTED, font=(T.FONT, 13),
                     anchor="e").grid(row=2, column=0, sticky="ew", padx=20, pady=(12, 2))
        self.text_box = ctk.CTkTextbox(
            ed, fg_color=T.CARD, border_color=T.BORDER, border_width=2,
            text_color=T.TEXT, corner_radius=12, font=(T.FONT, 15), wrap="word")
        self.text_box.grid(row=3, column=0, sticky="nsew", padx=20)
        inner = self.text_box._textbox  # underlying tk.Text
        inner.tag_configure("rtl", justify="right")
        inner.bind("<KeyRelease>", lambda e: inner.tag_add("rtl", "1.0", "end"))
        self.text_box.bind("<FocusIn>", lambda e: self.text_box.configure(border_color=T.CYAN))
        self.text_box.bind("<FocusOut>", lambda e: self.text_box.configure(border_color=T.BORDER))

        # ---- hotkey row
        hk = ctk.CTkFrame(ed, fg_color=T.CARD, corner_radius=14,
                          border_width=2, border_color=T.MAGENTA_DIM)
        hk.grid(row=4, column=0, sticky="ew", padx=20, pady=14)
        hk.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(hk, text="الاختصار", text_color=T.MUTED,
                     font=(T.FONT, 13)).grid(row=0, column=3, padx=(8, 16), pady=12)
        self.hotkey_label = ctk.CTkLabel(hk, text="", text_color=T.MAGENTA,
                                         font=(T.FONT_TITLE, 20, "bold"))
        self.hotkey_label.grid(row=0, column=2, padx=8)
        self.capture_btn = neon_button(hk, "⌨  سجّل اختصار", T.MAGENTA, T.MAGENTA_DIM,
                                       self._start_capture, outline=True, width=150)
        self.capture_btn.grid(row=0, column=0, padx=(12, 6), pady=10)
        ctk.CTkButton(hk, text="✕", width=40, height=40, corner_radius=12,
                      fg_color="transparent", hover_color=T.CARD_HOVER,
                      text_color=T.MUTED, command=self._clear_hotkey,
                      font=(T.FONT, 14)).grid(row=0, column=1, sticky="w")

        # ---- action buttons
        actions = ctk.CTkFrame(ed, fg_color="transparent")
        actions.grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 18))
        actions.grid_columnconfigure(1, weight=1)
        neon_button(actions, "💾  حفظ", T.CYAN, T.CYAN_DIM, self._save,
                    width=140).grid(row=0, column=3)
        neon_button(actions, "نسخ للحافظة", T.PURPLE, T.PURPLE, self._copy_current,
                    outline=True, width=130).grid(row=0, column=2, padx=8)
        self.delete_btn = neon_button(actions, "🗑  حذف", T.DANGER, T.DANGER_DIM,
                                      self._delete, outline=True, width=110)
        self.delete_btn.grid(row=0, column=0)

    def _build_statusbar(self):
        self.status = ctk.CTkLabel(self, text="", text_color=T.MUTED, anchor="e",
                                   font=(T.FONT, 12))
        self.status.grid(row=2, column=0, columnspan=2, sticky="ew", padx=26, pady=(0, 10))
        self._status_job = None

    def flash(self, msg: str, color: str = T.MUTED, ms: int = 4000):
        self.status.configure(text=msg, text_color=color)
        if self._status_job:
            self.after_cancel(self._status_job)
        self._status_job = self.after(ms, lambda: self.status.configure(text=""))

    # ================================================================== list
    def _refresh_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        self._list_rows.clear()
        q = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        items = [s for s in self.store.snippets
                 if not q or q in s.title.lower() or q in s.text.lower()]
        if not items:
            ctk.CTkLabel(self.list_frame, text="ماكو مواضيع بعد", text_color=T.MUTED,
                         font=(T.FONT, 13)).grid(row=0, column=0, pady=30)
            return
        for i, s in enumerate(items):
            self._make_row(i, s)
        self._highlight()

    def _make_row(self, i: int, s: Snippet):
        row = ctk.CTkFrame(self.list_frame, fg_color=T.CARD, corner_radius=12,
                           border_width=2, border_color=T.CARD, cursor="hand2")
        row.grid(row=i, column=0, sticky="ew", padx=6, pady=4)
        row.grid_columnconfigure(1, weight=1)
        title = ctk.CTkLabel(row, text=s.title or "(بدون عنوان)", anchor="e",
                             text_color=T.TEXT, font=(T.FONT, 14, "bold"))
        title.grid(row=0, column=1, sticky="ew", padx=12, pady=(8, 0))
        preview = s.text.replace("\n", " ")
        preview = (preview[:34] + "…") if len(preview) > 34 else preview
        sub = ctk.CTkLabel(row, text=preview, anchor="e", text_color=T.MUTED,
                           font=(T.FONT, 12))
        sub.grid(row=1, column=1, sticky="ew", padx=12, pady=(0, 8))
        badge = ctk.CTkLabel(row, text=pretty(s.hotkey) if s.hotkey else "—",
                             text_color=T.MAGENTA if s.hotkey else T.MUTED,
                             font=(T.FONT_TITLE, 12, "bold"))
        badge.grid(row=0, column=0, rowspan=2, padx=(12, 0))

        for w in (row, title, sub, badge):
            w.bind("<Button-1>", lambda e, sid=s.id: self._select(sid))
            w.bind("<Enter>", lambda e, r=row: r.configure(fg_color=T.CARD_HOVER))
            w.bind("<Leave>", lambda e, r=row, sid=s.id: r.configure(
                fg_color=T.CARD_ACTIVE if sid == self.current_id else T.CARD))
        self._list_rows[s.id] = row

    def _highlight(self):
        for sid, row in self._list_rows.items():
            active = sid == self.current_id
            row.configure(border_color=T.CYAN if active else T.CARD,
                          fg_color=T.CARD_ACTIVE if active else T.CARD)

    # ================================================================ editor
    def _select(self, sid: str | None):
        if self.capturing:
            return
        s = self.store.get(sid) if sid else None
        self.current_id = s.id if s else None
        self.title_entry.delete(0, "end")
        self.text_box.delete("1.0", "end")
        if s:
            self.title_entry.insert(0, s.title)
            self.text_box.insert("1.0", s.text)
            self.text_box._textbox.tag_add("rtl", "1.0", "end")
            self.pending_hotkey = s.hotkey
        else:
            self.pending_hotkey = self.store.next_free_hotkey()
        self._show_hotkey()
        self.delete_btn.configure(state="normal" if s else "disabled")
        self._highlight()

    def _new(self):
        self._select(None)
        self.title_entry.focus_set()
        self.flash("موضوع جديد – اكتب العنوان والنص واضغط حفظ", T.CYAN)

    def _show_hotkey(self):
        self.hotkey_label.configure(text=pretty(self.pending_hotkey))

    def _save(self):
        title = self.title_entry.get().strip()
        text = self.text_box.get("1.0", "end-1c")
        if not text.strip():
            self.flash("النص فارغ، اكتب شي أولاً", T.DANGER)
            return
        if not title:
            title = text.strip().splitlines()[0][:30]
        if self.pending_hotkey:
            other = self.store.find_by_hotkey(self.pending_hotkey, exclude_id=self.current_id)
            if other:
                self.flash(f"الاختصار مستخدم بموضوع «{other.title}»", T.DANGER)
                return
        s = Snippet(title, text, self.pending_hotkey)
        if self.current_id:
            s.id = self.current_id
        self.store.upsert(s)
        self.current_id = s.id
        self._refresh_list()
        self._apply_hotkeys()
        self.flash(f"✓ تم الحفظ  ·  {pretty(s.hotkey)}", T.GREEN)

    def _delete(self):
        if not self.current_id:
            return
        s = self.store.get(self.current_id)
        if not messagebox.askyesno("تأكيد الحذف", f"متأكد تريد تحذف «{s.title}»؟", parent=self):
            return
        self.store.delete(self.current_id)
        self._refresh_list()
        self._apply_hotkeys()
        self._select(self.store.snippets[0].id if self.store.snippets else None)
        self.flash("تم الحذف", T.MUTED)

    def _copy_current(self):
        pyperclip.copy(self.text_box.get("1.0", "end-1c"))
        self.flash("انسخ للحافظة ✓", T.PURPLE)

    # ======================================================== hotkey capture
    def _start_capture(self):
        if self.capturing:
            return
        self.capturing = True
        self.hotkeys.clear()  # so existing hotkeys don't fire while recording
        self.capture_btn.configure(text="اضغط الاختصار...", fg_color=T.MAGENTA,
                                   text_color=T.BG)
        self.hotkey_label.configure(text="●  REC", text_color=T.DANGER)
        self.focus_set()
        capture_hotkey(lambda hk: self._call(self._finish_capture, hk))

    def _finish_capture(self, hk: str):
        self.capturing = False
        self.capture_btn.configure(text="⌨  سجّل اختصار", fg_color="transparent",
                                   text_color=T.MAGENTA)
        self.hotkey_label.configure(text_color=T.MAGENTA)
        if hk in ("", "esc"):
            self._show_hotkey()
            self._apply_hotkeys()
            return
        err = validate(hk)
        other = self.store.find_by_hotkey(hk, exclude_id=self.current_id)
        if err:
            self.flash(err, T.DANGER)
        elif other:
            self.flash(f"«{pretty(hk)}» مستخدم بموضوع «{other.title}»", T.DANGER)
        else:
            self.pending_hotkey = hk
            self.flash(f"الاختصار الجديد {pretty(hk)} – اضغط حفظ", T.MAGENTA)
        self._show_hotkey()
        self._apply_hotkeys()

    def _clear_hotkey(self):
        self.pending_hotkey = ""
        self._show_hotkey()

    # ======================================================== hotkey runtime
    def _apply_hotkeys(self):
        failed = self.hotkeys.register_all(self.store.snippets)
        if failed:
            self.flash("ما كدرت أسجل: " + "، ".join(s.title for s in failed), T.DANGER)

    def _on_hotkey(self, sid: str):
        # runs in a worker thread
        s = self.store.get(sid)
        if s:
            paste_text(s.text)

    def _toggle_pause(self):
        self.hotkeys.paused = not self.hotkeys.paused
        self.store.settings["paused"] = self.hotkeys.paused
        self.store.save()
        self._apply_hotkeys()
        if self.hotkeys.paused:
            self.active_switch.deselect()
            self.active_switch.configure(text="الاختصارات متوقفة")
            self.flash("⏸  الاختصارات متوقفة مؤقتاً", T.MUTED)
        else:
            self.active_switch.select()
            self.active_switch.configure(text="الاختصارات شغالة")
            self.flash("▶  الاختصارات شغالة", T.GREEN)
        self.tray.refresh()

    def _toggle_autostart(self):
        try:
            set_autostart(bool(self.autostart_switch.get()))
            self.flash("تم ✓", T.GREEN)
        except OSError as e:
            self.flash(f"ما كدرت أغير الإعداد: {e}", T.DANGER)

    # ========================================================== window state
    def _hide(self):
        self.withdraw()
        if not self.store.settings.get("tray_hint_shown"):
            self.tray.notify("البرنامج بعده شغال جنب الساعة، والاختصارات تشتغل.")
            self.store.settings["tray_hint_shown"] = True
            self.store.save()

    def _show(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def _quit(self):
        self.hotkeys.clear()
        try:
            self.tray.stop()
        finally:
            self.destroy()
