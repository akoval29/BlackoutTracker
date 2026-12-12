"""Delayed Qt activity indicators and manual refresh feedback."""
import math
import time

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel

from blackout_tracker.ui.components.styled_button import StyledButton


class Spinner(QObject):
    changed = Signal()

    def __init__(self, target):
        super().__init__(target)
        self.active = False
        self.delay = QTimer(self, singleShot=True, interval=280)
        self.delay.timeout.connect(self._start)
        self.frames = QTimer(self, interval=40)
        self.frames.timeout.connect(self._draw)
        target.installEventFilter(self)

    @property
    def target(self):
        return self.parent()

    def set_busy(self, busy, *, delayed=True):
        if busy:
            if not self.active and not self.delay.isActive():
                if delayed:
                    self.delay.start()
                else:
                    self._start()
            return
        self.delay.stop()
        if self.active:
            self.active = False
            self.frames.stop()
            if isinstance(self.target, QLabel):
                self.target.clear()
            else:
                self.target.setIcon(QIcon())
            self.changed.emit()

    def _start(self):
        self.active = True
        if self.target.isVisible():
            self._draw()
            self.frames.start()
        self.changed.emit()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Hide:
            self.frames.stop()
        elif event.type() == QEvent.Type.Show and self.active:
            self._draw()
            self.frames.start()
        return False

    def _draw(self):
        image = QPixmap(32, 32)
        image.fill(Qt.GlobalColor.transparent)
        with QPainter(image) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor('#79e5c9'), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(4, 4, 24, 24, -int(time.monotonic() * 400 % 360) * 16, 265 * 16)
        image.setDevicePixelRatio(2)
        if isinstance(self.target, QLabel):
            self.target.setPixmap(image)
        else:
            icon = QIcon(image)
            icon.addPixmap(image, QIcon.Mode.Disabled)
            self.target.setIcon(icon)


class RefreshButton(StyledButton):
    def __init__(self):
        super().__init__('Оновити зараз')
        self.spinner = Spinner(self)
        self.manual = False
        self.deadline = 0
        self.result = QTimer(self, singleShot=True, interval=2000)
        self.result.timeout.connect(self.render_state)
        self.spinner.changed.connect(self.render_state)

    def begin(self, manual):
        self.manual = manual
        self.spinner.set_busy(True)
        self.render_state()

    def finish(self, success=None):
        manual, self.manual = self.manual, False
        self.spinner.set_busy(False)
        if success is None:
            self.result.stop()
        elif manual:
            self.result.start()
            self.setText('Оновлено' if success else 'Не вдалося оновити')
        self.render_state()

    def render_state(self):
        remaining = max(0, math.ceil(self.deadline - time.monotonic()))
        busy = self.spinner.active or self.spinner.delay.isActive()
        self.setEnabled(not busy and not remaining)
        if self.result.isActive():
            return
        if self.manual or self.spinner.active:
            self.setText('Оновлення…')
        elif remaining:
            self.setText(f'Оновити через {remaining // 60}:{remaining % 60:02d}')
        else:
            self.setText('Оновити зараз')
