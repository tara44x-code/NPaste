"""Colour themes + the Qt style sheet. `C` always holds the active palette."""

from __future__ import annotations  # Python 3.8 (Windows 7) support

THEMES = {
    "neon": {
        "BG": "#07070d", "PANEL": "#0e0e1a", "CARD": "#14142a", "CARD_HOVER": "#1c1c36",
        "CARD_ACTIVE": "#1f1838", "BORDER": "#2a2a4d",
        "ACCENT": "#00f0ff", "ACCENT_DIM": "#00a8b5", "ACCENT2": "#ff2bd6",
        "ACCENT3": "#8b5cf6", "ON_ACCENT": "#07070d",
        "TEXT": "#ecebff", "MUTED": "#7c7ca3", "GOOD": "#39ff88", "DANGER": "#ff3860",
    },
    "gold": {
        "BG": "#0c0b0a", "PANEL": "#151311", "CARD": "#1d1a17", "CARD_HOVER": "#27231e",
        "CARD_ACTIVE": "#2b2419", "BORDER": "#3a332a",
        "ACCENT": "#f2a516", "ACCENT_DIM": "#b97d0a", "ACCENT2": "#ffd36b",
        "ACCENT3": "#c98a0c", "ON_ACCENT": "#120f0a",
        "TEXT": "#f3efe6", "MUTED": "#968d7e", "GOOD": "#8bdc5a", "DANGER": "#ff5a4e",
    },
}

C: dict = dict(THEMES["neon"])
FONT = "Segoe UI"
FONT_TITLE = "Bahnschrift"


def use(name: str) -> None:
    C.clear()
    C.update(THEMES.get(name, THEMES["neon"]))


def qss() -> str:
    c = C
    return f"""
    * {{ font-family: "{FONT}"; font-size: 14px; color: {c['TEXT']}; }}
    #root {{ background: {c['BG']}; }}
    #panel {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']}; border-radius: 18px; }}
    #logoA {{ font-family: "{FONT_TITLE}"; font-size: 30px; font-weight: 800; color: {c['ACCENT']}; }}
    #logoB {{ font-family: "{FONT_TITLE}"; font-size: 30px; font-weight: 800; color: {c['ACCENT2']}; }}
    #version {{ color: {c['MUTED']}; font-size: 11px; }}
    #accentLine {{ background: {c['ACCENT']}; }}
    #h2 {{ font-size: 18px; font-weight: 700; }}
    #label {{ color: {c['MUTED']}; font-size: 13px; }}
    #hint {{ color: {c['MUTED']}; font-size: 12px; }}
    #status {{ color: {c['MUTED']}; font-size: 12px; }}

    QLineEdit, QTextEdit {{
        background: {c['CARD']}; border: 2px solid {c['BORDER']}; border-radius: 12px;
        padding: 8px 12px; font-size: 15px; selection-background-color: {c['ACCENT3']};
        selection-color: white;
    }}
    QLineEdit:focus, QTextEdit:focus {{ border-color: {c['ACCENT']}; }}

    QPushButton {{
        border-radius: 12px; padding: 9px 18px; font-weight: 700; font-size: 14px;
        background: transparent; border: 2px solid {c['BORDER']}; color: {c['TEXT']};
    }}
    QPushButton:hover {{ background: {c['CARD_HOVER']}; border-color: {c['ACCENT']}; }}
    QPushButton:disabled {{ color: {c['BORDER']}; border-color: {c['CARD']}; }}
    QPushButton#primary {{ background: {c['ACCENT']}; color: {c['ON_ACCENT']}; border: none; }}
    QPushButton#primary:hover {{ background: {c['ACCENT_DIM']}; }}
    QPushButton#second {{ color: {c['ACCENT3']}; border-color: {c['ACCENT3']}; }}
    QPushButton#danger {{ color: {c['DANGER']}; border-color: {c['DANGER']}; }}
    QPushButton#danger:hover {{ background: {c['DANGER']}; color: white; }}
    QPushButton#seg {{ border: none; border-radius: 10px; padding: 7px 16px; color: {c['MUTED']}; }}
    QPushButton#seg:hover {{ color: {c['TEXT']}; background: {c['CARD_HOVER']}; }}
    QPushButton#seg:checked {{ background: {c['ACCENT']}; color: {c['ON_ACCENT']}; }}
    #segBox {{ background: {c['CARD']}; border: 1px solid {c['BORDER']}; border-radius: 12px; }}

    QPushButton#tab {{ border: none; border-radius: 0; padding: 8px 14px;
        color: {c['MUTED']}; font-size: 15px; border-bottom: 3px solid transparent; }}
    QPushButton#tab:hover {{ color: {c['TEXT']}; background: transparent; }}
    QPushButton#tab:checked {{ color: {c['TEXT']}; border-bottom: 3px solid {c['ACCENT']}; }}

    #row {{ border-bottom: 1px solid {c['BORDER']}; }}
    #rowTitle {{ font-size: 15px; font-weight: 700; }}
    #rowDesc {{ color: {c['MUTED']}; font-size: 12px; }}

    QScrollArea {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px; }}
    QScrollBar::handle:vertical {{ background: {c['BORDER']}; border-radius: 4px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {c['ACCENT3']}; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page
        {{ height: 0; background: none; }}

    QMenu {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']}; border-radius: 10px; padding: 6px; }}
    QMenu::item {{ padding: 7px 26px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {c['CARD_HOVER']}; color: {c['ACCENT']}; }}
    QMenu::item:disabled {{ color: {c['MUTED']}; }}
    QMenu::separator {{ height: 1px; background: {c['BORDER']}; margin: 4px 8px; }}

    QPushButton#tool {{ border-radius: 8px; padding: 4px 10px; min-width: 18px;
        border: 1px solid {c['BORDER']}; font-size: 13px; }}
    QPushButton#tool:checked {{ background: {c['ACCENT3']}; color: white; border-color: {c['ACCENT3']}; }}
    QPushButton#tool::menu-indicator {{ image: none; width: 0; }}

    QComboBox {{ background: {c['CARD']}; border: 2px solid {c['BORDER']}; border-radius: 10px;
        padding: 6px 12px; font-size: 13px; }}
    QComboBox:focus, QComboBox:hover {{ border-color: {c['ACCENT']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']};
        selection-background-color: {c['CARD_HOVER']}; selection-color: {c['ACCENT']}; outline: 0; }}
    QComboBox QLineEdit {{ border: none; padding: 0; background: transparent; }}

    #devCard {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c['CARD']},
        stop:1 {c['CARD_ACTIVE']}); border: 1px solid {c['BORDER']}; border-radius: 16px; }}
    #devCaption {{ color: {c['MUTED']}; font-size: 13px; letter-spacing: 0px; }}
    #warn {{ color: {c['DANGER']}; font-size: 12px; font-weight: 700; }}
    QLineEdit[error="true"] {{ border-color: {c['DANGER']}; }}
    #groupHeader {{ color: {c['ACCENT3']}; font-size: 12px; font-weight: 700; padding: 8px 6px 2px 6px; }}
    #usage {{ color: {c['MUTED']}; font-size: 12px; }}

    #palette {{ background: {c['PANEL']}; border: 2px solid {c['ACCENT']}; border-radius: 18px; }}
    #palette QLineEdit {{ font-size: 18px; padding: 10px 14px; }}
    QListWidget {{ background: transparent; border: none; outline: 0; font-size: 15px; }}
    QListWidget::item {{ padding: 8px 10px; border-radius: 10px; margin: 1px 0; }}
    QListWidget::item:selected {{ background: {c['CARD_ACTIVE']}; color: {c['ACCENT']};
        border: 1px solid {c['ACCENT']}; }}
    QListWidget::item:hover {{ background: {c['CARD_HOVER']}; }}

    QMessageBox, QInputDialog, QDialog {{ background: {c['PANEL']}; }}
    QMessageBox QPushButton {{ min-width: 80px; }}
    QToolTip {{ background: {c['PANEL']}; color: {c['TEXT']}; border: 1px solid {c['ACCENT']}; }}
    """
