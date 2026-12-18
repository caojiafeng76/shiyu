"""两个翻译窗口共用的朗读及停止按钮。"""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPaintEvent, QPen, QPolygonF
from PyQt6.QtWidgets import QPushButton, QWidget


class SpeechButton(QPushButton):
    def __init__(self, parent: QWidget, label: str, *, compact: bool = True) -> None:
        super().__init__(parent)
        self._label = label
        self.setObjectName("listenButton" if compact else "speakButton")
        self.setFixedSize(*((26, 26) if compact else (44, 36)))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_active(False)

    def set_active(self, active: bool) -> None:
        self.active = active
        name = "停止朗读" if active else self._label
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        color = self.palette().buttonText().color()
        if self.underMouse() and self.isEnabled():
            color = self.palette().highlight().color()
        if self.active:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#e36464"))
            painter.drawRoundedRect(QRectF(-5.5, -5.5, 11, 11), 2, 2)
        else:
            painter.setPen(
                QPen(
                    color,
                    1.6,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(x, y)
                        for x, y in [
                            (-8, -2.5),
                            (-5, -2.5),
                            (-1, -6),
                            (-1, 6),
                            (-5, 2.5),
                            (-8, 2.5),
                        ]
                    ]
                )
            )
            for r in (4, 7.5):
                painter.drawArc(QRectF(-r, -r, 2 * r, 2 * r), -42 * 16, 84 * 16)
        painter.end()
