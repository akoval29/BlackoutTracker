from PySide6.QtCore import Qt, QVariantAnimation, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget


class RippleAnimation(QWidget):
    """Click-through waves expanding from the widget's current outline."""

    def __init__(self, parent):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setStyleSheet('background: transparent;')
        self.progress = 0.0
        self.repeating = False
        self.color = QColor('#5ee0af')
        self.panel_animation = QVariantAnimation(self)
        self.panel_animation.setDuration(1100)
        self.panel_animation.setStartValue(0.0)
        self.panel_animation.setEndValue(1.0)
        self.panel_animation.valueChanged.connect(self.advance)
        self.panel_animation.finished.connect(self.hide)

    def sync_geometry(self):
        widget = self.parentWidget()
        scale = widget.widget_scale
        padding = round(40 * scale)
        self.setGeometry(widget.geometry().adjusted(-padding, -padding, padding, padding))
        inset = (5 if widget.widget_style in ('glow', 'air_glow') else 1) * scale
        if widget.widget_style in ('gradient', 'air_gradient'):
            inset = 0
        self.outline = QRectF(padding, padding, widget.width(), widget.height()).adjusted(
            inset, inset, -inset, -inset)
        self.radius = (self.outline.height() / 2 if widget.widget_style in ('capsule', 'air_capsule')
                       else 0 if widget.widget_style in ('gradient', 'air_gradient') else 7 * scale)
        self.spread = 36 * scale
        self.stroke = 1.6 * scale
        self.update()

    def start(self, color, topmost, repeat=False):
        self.panel_animation.stop()
        self.repeating = repeat
        self.panel_animation.setLoopCount(-1 if repeat else 1)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, topmost)
        self.sync_geometry()
        self.color = QColor(color)
        self.progress = 0.0
        self.show()
        self.panel_animation.start()

    def advance(self, value):
        self.progress = value
        self.update()

    def stop(self):
        self.panel_animation.stop()
        self.hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for delay in (0.0, 1 / 3, 2 / 3):
            phase = ((self.progress - delay) % 1.0 if self.repeating
                     else (self.progress - delay) / (1.0 - delay))
            if not 0 <= phase < 1:
                continue
            distance = self.spread * phase
            color = QColor(self.color)
            color.setAlphaF(0.65 * (1 - phase) ** 1.5)
            painter.setPen(QPen(color, self.stroke))
            rect = self.outline.adjusted(-distance, -distance, distance, distance)
            painter.drawRoundedRect(rect, self.radius + distance, self.radius + distance)
        painter.end()
