"""Show or collapse the schedule using the standard window control symbols."""
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainterPath
from blackout_tracker.ui.components.styled_button import WindowControlButton


class ExpandButton(WindowControlButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_expanded(False)

    def set_expanded(self, expanded):
        self.expanded = expanded
        self.setAccessibleName('Згорнути графік' if expanded else 'Показати графік')
        self.setToolTip(self.accessibleName())
        self.update()

    def draw_symbol(self, painter):
        pen = painter.pen()
        pen.setWidthF(1.4)
        painter.setPen(pen)
        if self.expanded:
            back = QPainterPath()
            back.moveTo(-3, -3)
            back.lineTo(-3, -5)
            back.quadTo(-3, -6, -2, -6)
            back.lineTo(5, -6)
            back.quadTo(6, -6, 6, -5)
            back.lineTo(6, 2)
            back.quadTo(6, 3, 5, 3)
            back.lineTo(3, 3)
            painter.drawPath(back)
            painter.drawRoundedRect(QRectF(-6, -3, 9, 9), 1, 1)
        else:
            painter.drawRoundedRect(QRectF(-5.5, -5.5, 11, 11), 1.5, 1.5)
