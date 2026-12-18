"""主题 tokens：集中定义浮窗/手动翻译/设置窗口的深浅色配色。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    """一套完整配色。所有字段在 LIGHT/DARK 中都必须配置。"""

    name: str

    # 翻译浮窗 popup.py
    popup_bg: str
    popup_border: str
    popup_source: str
    popup_result: str
    popup_status: str
    popup_error: str
    popup_footer: str
    popup_button: str
    popup_button_hover: str

    # 手动翻译窗口 manual_translate_style.py
    manual_canvas: str
    manual_surface: str
    manual_surface_rgba: str
    manual_ink: str
    manual_muted: str
    manual_line: str
    manual_blue: str
    manual_blue_hover: str
    manual_peach: str
    manual_danger: str

    # 设置窗口 settings.py
    settings_bg: str
    settings_fg: str
    settings_field_bg: str
    settings_field_border: str
    settings_hint: str


LIGHT = Theme(
    name="light",
    # 浮窗：浅色
    popup_bg="#ffffff",
    popup_border="#d9dce1",
    popup_source="#6b6f76",
    popup_result="#1f2328",
    popup_status="#6b6f76",
    popup_error="#c62f35",
    popup_footer="#8b8f96",
    popup_button="#6b6f76",
    popup_button_hover="#1f2328",
    # 手动翻译：浅色（沿用现状）
    manual_canvas="#F3F6FF",
    manual_surface="#FFFFFF",
    manual_surface_rgba="rgba(255, 255, 255, 180)",
    manual_ink="#4F5B86",
    manual_muted="#8990A6",
    manual_line="#DCE4FF",
    manual_blue="#4C79FF",
    manual_blue_hover="#5F88FF",
    manual_peach="#FFB58C",
    manual_danger="#C96D7A",
    # 设置：浅色
    settings_bg="#f7f8fa",
    settings_fg="#1f2328",
    settings_field_bg="#ffffff",
    settings_field_border="#d9dce1",
    settings_hint="#6b6f76",
)

DARK = Theme(
    name="dark",
    # 浮窗：深色（沿用现状）
    popup_bg="#1e1f22",
    popup_border="#3a3d42",
    popup_source="#8b8f96",
    popup_result="#e8eaed",
    popup_status="#8b8f96",
    popup_error="#f2777a",
    popup_footer="#6b6f76",
    popup_button="#8b8f96",
    popup_button_hover="#e8eaed",
    # 手动翻译：深色
    manual_canvas="#1a1d26",
    manual_surface="#242836",
    manual_surface_rgba="rgba(36, 40, 54, 180)",
    manual_ink="#E6E9F5",
    manual_muted="#8B93A8",
    manual_line="#343A4E",
    manual_blue="#5C86FF",
    manual_blue_hover="#6E96FF",
    manual_peach="#FFB58C",
    manual_danger="#E08A97",
    # 设置：深色
    settings_bg="#1e1f22",
    settings_fg="#e8eaed",
    settings_field_bg="#26282e",
    settings_field_border="#3a3d42",
    settings_hint="#8b8f96",
)

THEMES: dict[str, Theme] = {"light": LIGHT, "dark": DARK}


def theme_for_mode(dark: bool) -> Theme:
    """按系统是否深色返回对应主题。"""
    return DARK if dark else LIGHT
