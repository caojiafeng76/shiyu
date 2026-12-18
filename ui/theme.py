"""手动翻译、浮窗和设置共用的玻璃主题。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    canvas: str
    horizon: str
    ink: str
    muted: str
    accent: str
    hover: str
    on_accent: str
    danger: str
    glass: str
    edge: str
    line: str
    field: str
    menu: str
    selection: str


LIGHT = Theme(
    name="light",
    canvas="#E2F1FF",
    horizon="#D2F6EE",
    ink="#17354A",
    muted="#526D80",
    accent="#087EAC",
    hover="#05698E",
    on_accent="#FFFFFF",
    danger="#B33152",
    glass="#A6FFFFFF",
    edge="#EFFFFFFF",
    line="#9CC4D3",
    field="rgba(255,255,255,182)",
    menu="#F4FBFF",
    selection="#AAE4F3",
)
DARK = Theme(
    name="dark",
    canvas="#101D32",
    horizon="#103638",
    ink="#E5F6FF",
    muted="#A4BFD0",
    accent="#43D8D0",
    hover="#73EBE2",
    on_accent="#082E39",
    danger="#FFA0AF",
    glass="#B8172C40",
    edge="#556CBACB",
    line="#446476",
    field="rgba(10,29,45,146)",
    menu="#172F42",
    selection="#285F71",
)

THEMES = {"light": LIGHT, "dark": DARK}


def theme_for_mode(dark: bool) -> Theme:
    return DARK if dark else LIGHT
