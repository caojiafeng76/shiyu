"""玻璃材质只在应用内绘制，保留系统窗口装饰和原有透明度控制。"""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QFrame, QWidget

from ui.theme import DARK, Theme


def paint_canvas(widget: QWidget, theme: Theme, radius: float = 0) -> None:
    p = QPainter(widget)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(widget.rect())
    w, h = rect.width(), rect.height()
    clip = QPainterPath()
    clip.addRoundedRect(rect, radius, radius)
    p.setClipPath(clip)
    gradient = QLinearGradient(0, 0, w, h)
    gradient.setColorAt(0, QColor(theme.canvas))
    gradient.setColorAt(1, QColor(theme.horizon))
    p.fillRect(rect, gradient)
    dark = theme is DARK
    for x, y, r, color in (
        (0.94, 0.09, 0.65, "#772594DB" if dark else "#994FB8FF"),
        (0.07, 0.91, 0.65, "#651CAAAE" if dark else "#9A54E3CC"),
        (0.46, 0.44, 0.53, "#402E4691" if dark else "#CCFFFFFF"),
    ):
        glow = QRadialGradient(QPointF(w * x, h * y), w * r)
        glow.setColorAt(0, QColor(color))
        glow.setColorAt(1, QColor("#00000000"))
        p.fillRect(rect, glow)
    if not radius:
        # 两侧错开的弧面模拟叠放玻璃边沿的折射。
        p.setPen(Qt.PenStyle.NoPen)
        for cx, cy, r, tint in (
            (1.05, -0.24, 0.77, "#4094D9FF" if dark else "#91FFFFFF"),
            (-0.16, 1.22, 0.85, "#4652DCCE" if dark else "#9AFFFFFF"),
        ):
            glint = QRadialGradient(QPointF(w * cx, h * cy), w * r)
            glint.setColorAt(0.52, QColor("#00000000"))
            glint.setColorAt(0.93, QColor("#1E9CE8FF"))
            glint.setColorAt(0.996, QColor(tint))
            glint.setColorAt(1, QColor("#00000000"))
            p.setBrush(glint)
            p.drawEllipse(QPointF(w * cx, h * cy), w * r, w * r)
    if radius:
        p.fillPath(clip, QColor(theme.glass))
        p.setPen(QPen(QColor(theme.edge), 1.5))
        p.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), radius, radius)
    p.end()


class GlassPanel(QFrame):
    """边缘高光与阴影画在内边距中，以免被父布局裁切。"""

    def __init__(self, parent: QWidget, name: str):
        super().__init__(parent)
        self.setObjectName(name)
        self.theme = DARK
        self.focus_target: QWidget | None = None

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(4, 3, -4, -6)
        t = self.theme
        p.setPen(Qt.PenStyle.NoPen)
        for n in range(4, 0, -1):
            p.setBrush(QColor(8, 51, 75, 5))
            p.drawRoundedRect(rect.adjusted(-n, 0, n, n + 1), 18 + n, 18 + n)
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0, QColor("#C5203C53" if t is DARK else "#D3FFFFFF"))
        fill.setColorAt(0.64, QColor(t.glass))
        fill.setColorAt(1, QColor("#C21A3947" if t is DARK else "#BFFFFFFF"))
        p.setBrush(fill)
        edge = QLinearGradient(rect.topLeft(), rect.bottomRight())
        edge.setColorAt(0, QColor("#AAABDFFF" if t is DARK else "#FFFFFFFF"))
        edge.setColorAt(0.44, QColor(t.edge))
        edge.setColorAt(1, QColor("#578DE7D4" if t is DARK else "#FAFFFFFF"))
        p.setPen(QPen(edge, 1.2))
        p.drawRoundedRect(rect, 18, 18)
        if self.focus_target is not None and self.focus_target.hasFocus():
            p.setPen(QPen(QColor(t.accent), 1.7))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect, 18, 18)
        p.end()


def action_icon(kind: str, color: str) -> QIcon:
    """复制与关闭使用和朗读相同的线宽，避免深色主题使用黑色系统图标。"""
    pix = QPixmap(40, 40)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.scale(2, 2)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), 1.65, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    if kind == "close":
        p.drawLine(5, 5, 15, 15)
        p.drawLine(5, 15, 15, 5)
    else:
        p.drawRoundedRect(7, 7, 10, 10, 2, 2)
        p.drawArc(QRectF(3, 3, 4, 4), 90 * 16, 90 * 16)
        p.drawLine(5, 3, 11, 3)
        p.drawLine(3, 5, 3, 11)
    p.end()
    return QIcon(pix)


def controls(theme: Theme, size: int = 13) -> str:
    t = theme
    return f"""
    QPushButton, QToolButton {{
        background: {t.field}; color: {t.ink}; border: 1px solid transparent;
        padding: 0px 12px; border-radius: 10px; min-height: 32px; font-size: {size}px;
    }}
    QPushButton#listenButton, QPushButton#speakButton, QPushButton#copyButton, QToolButton#closeButton {{
        padding: 0px; min-height: 0px; border-radius: 8px; color: {t.accent}; background: transparent;
    }}
    QPushButton#copyButton {{padding: 0px 6px; min-height: 26px;}}
    QPushButton:hover, QToolButton:hover, QPushButton#copyButton:hover,
    QPushButton#listenButton:hover, QPushButton#speakButton:hover, QToolButton#closeButton:hover {{
        background: {t.selection}; color: {t.ink};
    }}
    QPushButton:focus, QToolButton:focus {{ border: 1px solid {t.accent}; }}
    QPushButton#primary, QPushButton#translateButton {{
        background: {t.accent}; color: {t.on_accent}; font-weight: 600; padding: 0 20px;
    }}
    QPushButton#primary:hover, QPushButton#translateButton:hover {{ background: {t.hover}; }}
    QPushButton#translateButton:disabled, QPushButton#speakButton:disabled {{
        background: transparent; color: {t.muted};
    }}
    QScrollBar:vertical {{background: transparent; width: 6px;}}
    QScrollBar::handle:vertical {{background: {t.line}; border-radius: 3px; min-height: 20px;}}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height: 0;}}
    """
