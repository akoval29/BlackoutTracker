"""Paint page transitions without resizing or moving the live controls."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import QWidget
from blackout_tracker.ui.components.panel_animation import create_panel_animation


class TabTransition(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.before = self.after = None
        self.progress = 0.0
        self.direction = 1
        self.animation = create_panel_animation(self, self.advance)
        self.animation.finished.connect(self.finish)
        self.hide()

    def start(self, before, after, geometry, direction):
        self.animation.stop()
        self.before, self.after = before, after
        self.direction = direction
        self.progress = 0.0
        self.setGeometry(geometry)
        self.show()
        self.raise_()
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.start()

    def advance(self, progress):
        self.progress = progress
        self.update()

    def finish(self):
        self.animation.stop()
        self.hide()
        self.before = self.after = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#202b3b'))
        if self.before is None or self.after is None:
            return
        distance = 18 * self.direction
        painter.setOpacity(1 - self.progress)
        painter.drawPixmap(round(-distance * self.progress), 0, self.before)
        painter.setOpacity(self.progress)
        painter.drawPixmap(round(distance * (1 - self.progress)), 0, self.after)
