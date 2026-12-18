"""Design tokens and Qt stylesheet helpers for the manual translate window."""

from __future__ import annotations

from PyQt6.QtWidgets import QWidget

from ui.theme import Theme


def build_manual_translate_stylesheet(font_size: int, theme: Theme) -> str:
    """Build the manual window stylesheet from the theme token set."""
    base = max(10, int(font_size))
    small = max(11, base - 1)
    tiny = max(10, base - 3)
    return f"""
QWidget#manualWindow {{
    background-color: {theme.manual_canvas};
    color: {theme.manual_ink};
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
}}
QLabel#brand {{
    color: {theme.manual_ink};
    font-size: 18px;
    font-weight: 600;
}}
QLabel#targetLabel {{
    color: {theme.manual_muted};
    font-size: {tiny}px;
}}
QFrame#inputSurface {{
    background-color: {theme.manual_surface};
    border: none;
    border-radius: 26px;
}}
QPlainTextEdit#input {{
    background-color: transparent;
    color: {theme.manual_ink};
    border: none;
    padding: 10px 18px;
    font-size: {base}px;
    selection-background-color: {theme.manual_line};
    selection-color: {theme.manual_ink};
}}
QPlainTextEdit#input QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 10px 4px;
}}
QPlainTextEdit#input QScrollBar::handle:vertical {{
    background: {theme.manual_line};
    border-radius: 3px;
    min-height: 22px;
}}
QPlainTextEdit#input QScrollBar::add-line:vertical,
QPlainTextEdit#input QScrollBar::sub-line:vertical {{
    height: 0;
}}
QPushButton#translateButton {{
    background-color: {theme.manual_blue};
    color: {theme.manual_surface};
    border: none;
    border-radius: 8px;
    padding: 6px 18px;
    min-height: 22px;
    font-size: {small}px;
    font-weight: 600;
}}
QPushButton#translateButton:hover {{
    background-color: {theme.manual_blue_hover};
}}
QPushButton#translateButton:disabled {{
    background-color: {theme.manual_line};
    color: {theme.manual_muted};
}}
QPushButton#clearButton,
QPushButton#speakButton {{
    background-color: transparent;
    color: {theme.manual_muted};
    border: 1px solid {theme.manual_line};
    border-radius: 8px;
    padding: 6px 12px;
    min-height: 22px;
    font-size: {small}px;
}}
QPushButton#clearButton:hover,
QPushButton#speakButton:hover {{
    color: {theme.manual_ink};
    border-color: {theme.manual_blue};
}}
QPushButton#clearButton:disabled,
QPushButton#speakButton:disabled {{
    color: {theme.manual_line};
    border-color: {theme.manual_line};
}}
QLabel#countLabel,
QLabel#hint,
QLabel#footer {{
    color: {theme.manual_muted};
    font-size: {tiny}px;
}}
QFrame#resultContainer {{
    background-color: {theme.manual_surface_rgba};
    border: 1px solid {theme.manual_line};
    border-radius: 14px;
}}
QLabel#result {{
    color: {theme.manual_ink};
    font-size: {base}px;
}}
QLabel#status {{
    color: {theme.manual_ink};
    font-size: {base}px;
}}
QLabel#error {{
    color: {theme.manual_danger};
    font-size: {base}px;
}}
QPushButton#listenButton,
QPushButton#copyButton {{
    background-color: transparent;
    color: {theme.manual_blue};
    border: none;
    padding: 2px 6px;
    font-size: {tiny}px;
}}
QPushButton#copyButton:hover {{
    color: {theme.manual_ink};
}}
QLabel#heroBrand {{
    color: {theme.manual_ink};
    font-size: 30px;
    font-weight: 400;
}}
QLabel#heroTitle {{
    color: {theme.manual_ink};
    font-size: 26px;
    font-weight: 400;
}}
"""


def apply_manual_translate_style(window: QWidget, font_size: int, theme: Theme) -> None:
    """Apply the declared stylesheet to a manual translation window."""
    window.setStyleSheet(build_manual_translate_stylesheet(font_size, theme))


def repolish(widget: QWidget) -> None:
    """Reapply object-name selectors after a state or size change."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
