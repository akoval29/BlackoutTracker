"""A vertically revealed panel whose contents keep their natural height."""
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QWidget, QVBoxLayout, QSizePolicy
from blackout_tracker.ui.components.panel_animation import create_panel_animation


class CollapsiblePanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.content = QWidget(self)
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(10)
        self.reveal = 1.0
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.animation = create_panel_animation(self, self.animate_reveal)
        self.animation.finished.connect(self.finish_reveal)

    def natural_height(self):
        return max(0, self.body.heightForWidth(max(1, self.width()))
                   if self.body.hasHeightForWidth() else self.body.sizeHint().height())

    def sizeHint(self):
        return QSize(self.body.sizeHint().width(), round(self.natural_height() * self.reveal))

    def set_expanded(self, expanded, animate=True):
        self.animation.stop()
        target = 1.0 if expanded else 0.0
        if not animate or self.reveal == target:
            self.animate_reveal(target)
            self.finish_reveal()
            return
        self.show()
        self.animation.setStartValue(self.reveal)
        self.animation.setEndValue(target)
        self.animation.start()

    def animate_reveal(self, value):
        self.reveal = value
        self.arrange_content()

    def arrange_content(self):
        natural = self.natural_height()
        visible = round(natural * self.reveal)
        self.setFixedHeight(visible)
        self.content.setGeometry(0, visible - natural, self.width(), natural)

    def finish_reveal(self):
        self.setVisible(self.reveal > 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_content()
