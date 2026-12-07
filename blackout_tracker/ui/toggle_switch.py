"""Compact switch with native checkbox keyboard and accessibility semantics."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox


class ToggleSwitch(QCheckBox):
    def __init__(self, title='', parent=None):
        super().__init__(parent)
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setFixedSize(40, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#72e0bd' if self.isChecked() else '#536780'))
        painter.drawRoundedRect(QRectF(2, 4, 36, 20), 10, 10)
        painter.setBrush(QColor('#203c38' if self.isChecked() else '#e4edf9'))
        painter.drawEllipse(QRectF(22 if self.isChecked() else 6, 8, 12, 12))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor('#e4edf9'), 1))
            painter.drawRoundedRect(QRectF(0.5, 2.5, 39, 23), 11, 11)
