"""Drawing routines for countdown styles."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen


class CountdownPaintMixin:
    def paintEvent(self, event):
        painter = QPainter(self)
        if self.widget_style != 'gradient':
            self.paint_style(painter)
            painter.end()
            return
        dark = QColor(0, 0, 0, 128)
        transparent = QColor(0, 0, 0, 0)
        side = round(self.SIDE_WIDTH * self.widget_scale)
        painter.fillRect(side, 0, self.width() - 2 * side, self.height(), dark)
        left = QLinearGradient(0, 0, side, 0)
        left.setColorAt(0, transparent)
        left.setColorAt(1, dark)
        painter.fillRect(0, 0, side, self.height(), left)
        right_start = self.width() - side
        right = QLinearGradient(right_start, 0, self.width(), 0)
        right.setColorAt(0, dark)
        right.setColorAt(1, transparent)
        painter.fillRect(right_start, 0, side, self.height(), right)
        painter.end()

    def paint_style(self, painter):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.widget_scale
        rect = QRectF(self.rect()).adjusted(s, s, -s, -s)
        radius = self.height() / 2 if self.widget_style == 'capsule' else 7 * s
        painter.setPen(Qt.PenStyle.NoPen)
        if self.widget_style == 'glow':
            rect.adjust(4 * s, 4 * s, -4 * s, -4 * s)
            for spread in (4, 3, 2, 1):
                glow = QColor(self.status_color)
                glow.setAlpha(18 + (4 - spread) * 10)
                painter.setPen(QPen(glow, spread * 2 * s))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect, radius, radius)
            painter.setPen(QPen(self.status_color, s))
        painter.setBrush(QColor(15, 22, 32, 205))
        painter.drawRoundedRect(rect, radius, radius)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.status_color)
        if self.widget_style == 'stripe':
            painter.drawRoundedRect(QRectF(5*s, 6*s, 3*s, self.height()-12*s), 1.5*s, 1.5*s)
        elif self.widget_style == 'indicator':
            painter.drawEllipse(QRectF(10*s, self.height()/2-3*s, 6*s, 6*s))
