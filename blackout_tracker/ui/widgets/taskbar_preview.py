"""Illustrative desktop strip for the taskbar mode settings."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from blackout_tracker.platform_windows.taskbar_timer import TaskbarTimer


class TaskbarPreview(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(112)
        self.setAccessibleName('Приклад кнопки BT на панелі завдань з відліком до увімкнення світла')
        self.icon = TaskbarTimer.status_icon('#f87171')

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(self.rect()), 10, 10)
        p.setClipPath(frame)
        sky = QLinearGradient(0, 0, width, 64)
        sky.setColorAt(0, QColor('#192543'))
        sky.setColorAt(0.55, QColor('#3e6090'))
        sky.setColorAt(1, QColor('#203552'))
        p.fillPath(frame, sky)
        for offset, color in ((0, '#324b73'), (18, '#233957')):
            ridge = QPainterPath()
            ridge.moveTo(0, 38 + offset)
            ridge.cubicTo(width * .35, 82 + offset, width * .63, -18 + offset, width, 32 + offset)
            ridge.lineTo(width, 68)
            ridge.lineTo(0, 68)
            p.fillPath(ridge, QColor(color))
        p.fillRect(0, 64, width, 48, QColor('#161c27'))
        font = QFont('Segoe UI')
        font.setPixelSize(13)
        p.setFont(font)
        title = 'ДО ВКЛ: 00:42:18'
        button_width = p.fontMetrics().horizontalAdvance(title) + 62
        x = (width - button_width) // 2
        p.fillRect(x, 64, button_width, 48, QColor('#404b5d'))
        p.fillRect(x, 109, button_width, 3, QColor('#8ac9ff'))
        self.icon.paint(p, x + 12, 75, 26, 26)
        p.setPen(QColor('#f5f8ff'))
        p.drawText(x + 46, 64, button_width - 46, 48, Qt.AlignmentFlag.AlignVCenter, title)
        if x >= 98:
            for dx in (16, 27):
                for dy in (78, 89):
                    p.fillRect(dx, dy, 9, 9, QColor('#b8cee6'))
            p.fillRect(58, 78, 10, 5, QColor('#e7ab45'))
            p.fillRect(58, 81, 23, 15, QColor('#ffcf67'))
            p.fillRect(58, 84, 23, 2, QColor('#ffe5a0'))
            p.drawText(width - 72, 64, 60, 48, Qt.AlignmentFlag.AlignCenter, '14:28')
        p.end()
