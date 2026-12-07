"""Compact disclosure control for the bottom-anchored main window."""
from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from blackout_tracker.ui.styled_button import StyledButton


class ExpandButton(StyledButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFlat(True)
        self.setIconSize(QSize(16, 16))
        self.setStyleSheet(
            'QPushButton { background: #26374a; color: #86e9cf; font-size: 12px; '
            'font-weight: 600; padding: 7px 12px; border: 1px solid #3d566a; border-radius: 8px; }'
            'QPushButton:hover { background: #30485a; color: #c6fff0; border-color: #72b9aa; }'
            'QPushButton:pressed { background: #213e43; }'
            'QPushButton:focus { border-color: #86e9cf; }')
        self.set_expanded(False)

    def set_expanded(self, expanded):
        self.setText('Згорнути' if expanded else 'Показати графік')
        self.setAccessibleName(self.text())
        self.setToolTip('Згорнути вікно вниз' if expanded else 'Розгорнути графік вгору')
        image = QPixmap(32, 32)
        image.setDevicePixelRatio(2)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#86e9cf'), 1.8, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        # The window grows upward from the taskbar and collapses downward.
        edge, tip = (5.5, 10.5) if expanded else (10.5, 5.5)
        painter.drawLine(QPointF(3.5, edge), QPointF(8, tip))
        painter.drawLine(QPointF(8, tip), QPointF(12.5, edge))
        painter.end()
        self.setIcon(QIcon(image))
