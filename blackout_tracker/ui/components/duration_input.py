"""Centered duration input with a soft inset shadow on all four sides."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSpinBox


class DurationInput(QSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Qt stylesheets have no CSS inset box-shadow; draw its fading rings
        # inside the existing border, leaving the shared control style intact.
        for inset, alpha in enumerate((72, 46, 27, 13, 5), start=1):
            painter.setPen(QPen(QColor(5, 12, 22, alpha), 1))
            rect = QRectF(self.rect()).adjusted(inset + 0.5, inset + 0.5,
                                              -inset - 0.5, -inset - 0.5)
            radius = max(1, 7 - inset)
            painter.drawRoundedRect(rect, radius, radius)
