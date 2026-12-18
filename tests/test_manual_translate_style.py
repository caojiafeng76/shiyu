from __future__ import annotations

from ui.manual_translate_style import build_manual_translate_stylesheet
from ui.theme import DARK, LIGHT


def test_light_stylesheet_contains_light_tokens() -> None:
    stylesheet = build_manual_translate_stylesheet(14, LIGHT)
    for token in (
        LIGHT.ink,
        LIGHT.field,
        LIGHT.accent,
        LIGHT.line,
        LIGHT.danger,
    ):
        assert token in stylesheet
    assert "#manualWindow" in stylesheet
    assert "#input" in stylesheet
    assert "#translateButton:disabled" in stylesheet
    assert "%(base)" not in stylesheet


def test_dark_stylesheet_contains_dark_tokens() -> None:
    stylesheet = build_manual_translate_stylesheet(14, DARK)
    for token in (
        DARK.ink,
        DARK.field,
        DARK.muted,
        DARK.line,
    ):
        assert token in stylesheet


def test_small_font_sizes_are_clamped() -> None:
    stylesheet = build_manual_translate_stylesheet(1, LIGHT)
    assert "font-size: 10px" in stylesheet
    assert "font-size: 1px" not in stylesheet
