from __future__ import annotations

from ui.manual_translate_style import build_manual_translate_stylesheet
from ui.theme import DARK, LIGHT


def test_light_stylesheet_contains_light_tokens() -> None:
    stylesheet = build_manual_translate_stylesheet(14, LIGHT)
    for token in (
        LIGHT.manual_canvas,
        LIGHT.manual_surface,
        LIGHT.manual_blue,
        LIGHT.manual_line,
        LIGHT.manual_danger,
    ):
        assert token in stylesheet
    assert "#manualWindow" in stylesheet
    assert "#inputSurface" in stylesheet
    assert "#translateButton:disabled" in stylesheet
    assert "%(base)" not in stylesheet


def test_dark_stylesheet_contains_dark_tokens() -> None:
    stylesheet = build_manual_translate_stylesheet(14, DARK)
    for token in (
        DARK.manual_canvas,
        DARK.manual_surface,
        DARK.manual_ink,
        DARK.manual_line,
    ):
        assert token in stylesheet


def test_small_font_sizes_are_clamped() -> None:
    stylesheet = build_manual_translate_stylesheet(1, LIGHT)
    assert "font-size: 10px" in stylesheet
    assert "font-size: 11px" in stylesheet
