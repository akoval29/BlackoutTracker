"""Shared button surfaces, including an inset shadow for the pressed state."""
from PySide6.QtCore import QPointF, Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QPushButton


BUTTON_STYLE = '''
QPushButton {
    color: #f2f6fc;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #425873, stop:0.45 #354b65, stop:1 #2c3e55);
    padding: 9px 15px; border: 1px solid #617792; border-radius: 7px;
    border-top-color: #8094ad; border-bottom-color: #1b2a3e;
}
QPushButton:hover {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #506b89,stop:1 #354e69);
    border-color: #90aac5; border-bottom-color: #30465e;
}
QPushButton:pressed {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #23354a,stop:1 #354b63);
    border-color: #526c87; border-top-color: #19283b;
}
QPushButton:checked {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #376d61,stop:1 #234e46);
    color: #c6fff0; border-color: #72cfb5;
}
QPushButton:checked:hover { background: #397969; border-color: #a2f5de; }
QPushButton:focus { border-color: #a2d7e5; }
QPushButton:disabled {
    color: #7f91a8; background: #2c3b50;
    border-color: #41546d; border-top-color: #4c6079; border-bottom-color: #26364b;
}
'''


class StyledButton(QPushButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet('')

    def setStyleSheet(self, style):
        # Keep the shared surface even beneath containers with local styles.
        # Unqualified legacy overrides only supply size, padding or text color.
        if style and '{' not in style:
            style = 'QPushButton { ' + style + ' }'
        super().setStyleSheet(BUTTON_STYLE + style)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.isEnabled() or self.isFlat():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        alphas = (70, 40, 18, 6) if self.isDown() or self.isChecked() else (28, 13, 4)
        for inset, alpha in enumerate(alphas, start=1):
            painter.setPen(QPen(QColor(5, 12, 22, alpha), 1))
            rect = QRectF(self.rect()).adjusted(inset + 0.5, inset + 0.5,
                                              -inset - 0.5, -inset - 0.5)
            painter.drawRoundedRect(rect, max(1, 7 - inset), max(1, 7 - inset))


class WindowControlButton(StyledButton):
    def __init__(self, parent=None, *, exits_app=False):
        super().__init__(parent)
        self.exits_app = exits_app
        self.setAccessibleName('Завершити роботу BlackoutTracker' if exits_app else 'Згорнути в трей')
        self.setToolTip(self.accessibleName())
        self.setFixedWidth(32)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        style = 'QPushButton { font-size: 12px; padding: 9px 4px; outline: none; }'
        if exits_app:
            style += ('QPushButton:hover { background: #884553; border-color: #ec8993; }'
                      'QPushButton:pressed { background: #663542; border-color: #c16b77; }')
        self.setStyleSheet(style)

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(self.width() / 2, self.height() / 2 + int(self.isDown()))
            painter.setPen(QPen(QColor('#ffffff' if self.underMouse() else '#e1ecfa'), 1.8,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            self.draw_symbol(painter)

    def draw_symbol(self, painter):
        if self.exits_app:
            painter.drawLine(QPointF(-5, -5), QPointF(5, 5))
            painter.drawLine(QPointF(-5, 5), QPointF(5, -5))
        else:
            painter.drawLine(QPointF(-6, 0), QPointF(6, 0))
