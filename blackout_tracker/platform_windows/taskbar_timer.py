"""Taskbar presentation of the real main window; no proxy window is created."""
from PySide6.QtCore import Qt, QObject, QRectF
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPen, QLinearGradient, QPainterPath, QFont
from blackout_tracker.core.resources import load_app_icon


class TaskbarTimer(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.enabled = False
        self.last_color = None
        self.changing = False

    def present(self, countdown, color, enabled):
        window = self.window
        if enabled != self.enabled:
            was_open = window.isVisible() and not window.isMinimized()
            self.enabled = enabled
            self.changing = True
            flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
            flags |= (Qt.WindowType.Window | Qt.WindowType.WindowMinimizeButtonHint
                      if enabled else Qt.WindowType.Tool)
            window.setWindowFlags(flags)
            if was_open:
                window.showNormal()
            elif enabled:
                window.showMinimized()
            if not enabled:
                window.setWindowIcon(load_app_icon())
                self.last_color = None
            self.changing = False
        action = 'ДО ВКЛ' if QColor(color) == QColor('#f87171') else 'ДО ВИКЛ'
        title = 'Екстрені відключення · графік орієнтовний' if countdown == 'Екстрені' else f'{action}: {countdown}'
        window.setWindowTitle(title if enabled else 'BlackoutTracker')
        if enabled and color != self.last_color:
            self.last_color = color
            window.setWindowIcon(self.status_icon(color))

    @staticmethod
    def status_icon(color):
        icon = QIcon()
        for size in (16, 20, 24, 32, 48, 64, 256):
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(size / 32, size / 32)
            background = QLinearGradient(0, 2, 0, 30)
            background.setColorAt(0, QColor('#344256'))
            background.setColorAt(1, QColor('#111b29'))
            painter.setBrush(background)
            painter.setPen(QPen(QColor(color), 2.4))
            painter.drawRoundedRect(QRectF(2, 2, 28, 28), 8, 8)
            font = QFont('Segoe UI')
            font.setPixelSize(15)
            font.setBold(True)
            lettering = QPainterPath()
            lettering.addText(0, 0, font, 'BT')
            # Center the visible glyph outlines, rather than the font's line box.
            center = lettering.boundingRect().center()
            painter.translate(16 - center.x(), 16 - center.y())
            painter.fillPath(lettering, QColor(color).lighter(125))
            painter.end()
            icon.addPixmap(pixmap)
        return icon

