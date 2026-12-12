"""Compact switch with native checkbox keyboard and accessibility semantics."""
from PySide6.QtCore import QRectF, Qt, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox


class ToggleSwitch(QCheckBox):
    def __init__(self, title='', parent=None):
        super().__init__(parent)
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setFixedSize(40, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._position = float(self.isChecked())
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(180)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.valueChanged.connect(self._animate)
        self.toggled.connect(self._toggle)

    def _animate(self, value):
        self._position = float(value)
        self.update()

    def _toggle(self, checked):
        self.animation.stop()
        target = float(checked)
        if not self.isVisible():
            self._animate(target)
            return
        self.animation.setStartValue(self._position)
        self.animation.setEndValue(target)
        self.animation.start()

    def showEvent(self, event):
        self.animation.stop()
        self._animate(float(self.isChecked()))
        super().showEvent(event)

    def checkStateSet(self):
        super().checkStateSet()
        if self.signalsBlocked() and hasattr(self, 'animation'):
            self._toggle(self.isChecked())

    def _color(self, off, on):
        start, end = QColor(off), QColor(on)
        return QColor(*(round(a + (b - a) * self._position)
                        for a, b in zip(start.getRgb(), end.getRgb())))

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.4)
        painter.setPen(Qt.PenStyle.NoPen)
        track = QRectF(2, 4, 36, 20)
        painter.setBrush(self._color('#536780', '#72e0bd'))
        painter.drawRoundedRect(track, 10, 10)
        # Concentric inset strokes shade every edge without spilling outside the track.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for inset, alpha in ((0.5, 90), (1.5, 52), (2.5, 24), (3.5, 8)):
            painter.setPen(QPen(QColor(7, 19, 29, alpha), 1))
            painter.drawRoundedRect(track.adjusted(inset, inset, -inset, -inset),
                                    10 - inset, 10 - inset)
        thumb = QRectF(6 + 16 * self._position, 8, 12, 12)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(5, 16, 23, 45))
        painter.drawEllipse(thumb.adjusted(-0.5, 0.5, 0.5, 1.5))
        painter.setBrush(self._color('#e4edf9', '#203c38'))
        painter.drawEllipse(thumb)
