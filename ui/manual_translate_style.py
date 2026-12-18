"""Design tokens and Qt stylesheet helpers for the manual translate window."""

from __future__ import annotations

from PyQt6.QtWidgets import QWidget

from ui.theme import Theme
from ui.glass import controls


def build_manual_translate_stylesheet(font_size: int, theme: Theme) -> str:
    """Build the manual window stylesheet from the theme token set."""
    base = max(10, int(font_size))

    t = theme
    return (
        controls(t)
        + f"""
    #manualWindow {{color:{t.ink};}}
    QLabel {{color:{t.ink};background:transparent; font-size:13px;}}
    QLabel#brand {{font-size:19px; font-weight:600;}}
    QLabel#targetLabel {{background:{t.field};border-radius:12px;padding:5px 12px;font-size:12px;}}
    QScrollArea, QScrollArea QWidget, QPlainTextEdit#input {{
        background:transparent; border:none; color:{t.ink}; font-size: {base}px;
        selection-background-color:{t.selection}; selection-color:{t.ink};
    }}
    QLabel#countLabel,QLabel#hint,QLabel#footer,QLabel#emptyHint {{
        color:{t.muted};font-size:12px;
    }}
    QLabel#result,QLabel#status,QLabel#error {{font-size: {base}px;}}
    QLabel#error {{color:{t.danger};}}
    QLabel#status {{color:{t.muted};}}
    """
    )


def apply_manual_translate_style(window: QWidget, font_size: int, theme: Theme) -> None:
    """Apply the declared stylesheet to a manual translation window."""
    window.setStyleSheet(build_manual_translate_stylesheet(font_size, theme))


def repolish(widget: QWidget) -> None:
    """Reapply object-name selectors after a state or size change."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
