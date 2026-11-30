from PySide6.QtCore import Qt, Signal, QPoint, QPointF, QRectF, QPropertyAnimation, QVariantAnimation, QEasingCurve, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QGraphicsOpacityEffect, QAbstractButton
from blackout_tracker.windows_topmost import restore_topmost
from blackout_tracker.ui.ripple_animation import RippleAnimation


class WidgetCloseButton(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.symbol_size = 11
        self.stroke = 1.5
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setToolTip('Приховати віджет')

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse() or self.isDown():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(248, 113, 113, 48 if self.isDown() else 28))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        pen = QPen(QColor('#f87171' if self.underMouse() else '#dce7f5'), self.stroke)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        center = QRectF(self.rect()).center()
        half = max(1, (self.symbol_size - self.stroke) / 2)
        painter.drawLine(center + QPointF(-half, -half), center + QPointF(half, half))
        painter.drawLine(center + QPointF(-half, half), center + QPointF(half, -half))


class AnimatedTimerLabel(QLabel):
    def __init__(self, text):
        super().__init__(text)
        self.scale = 1.0
        self.ink = QColor('#5ee0af')

    def paintEvent(self, event):
        if self.scale <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setPen(self.ink)
        painter.setFont(self.font())
        center = self.rect().center()
        painter.translate(center)
        painter.scale(self.scale, self.scale)
        painter.translate(-center)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        painter.end()



class CountdownWidget(QWidget):
    dismissed = Signal()
    activated = Signal()
    dragged = Signal(int, int)
    SIDE_WIDTH = 20
    TEXT_PADDING = 6

    def __init__(self):
        super().__init__()
        self.setWindowTitle('BlackoutTracker · Оверлей')
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(90, 23)
        layout = QVBoxLayout(self)
        inset = self.SIDE_WIDTH + self.TEXT_PADDING
        layout.setContentsMargins(inset, 1, inset, 1)
        layout.setSpacing(0)
        self.caption = QLabel()
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caption.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.caption.hide()
        layout.addWidget(self.caption)
        self.timer = AnimatedTimerLabel('∞')
        self.timer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.timer)
        self.ripple = RippleAnimation(self)
        self.audio_active = False
        self.last_position = None
        self.widget_scale = 1.0
        self.widget_style = 'gradient'
        self.status_color = QColor('#5ee0af')
        self.press_position = None
        self.dragging = False
        self.position_animation = QPropertyAnimation(self, b'pos', self)
        self.position_animation.setDuration(500)
        self.position_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.text_animation = QVariantAnimation(self)
        self.text_animation.setDuration(420)
        self.text_animation.setStartValue(0.0)
        self.text_animation.setEndValue(1.0)
        self.text_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.text_animation.valueChanged.connect(self.animate_text)
        self.close_button = WidgetCloseButton(self)
        self.close_button.setAccessibleName('Приховати віджет')
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.clicked.connect(self.dismiss)
        self.close_opacity = QGraphicsOpacityEffect(self.close_button)
        self.close_opacity.setOpacity(0)
        self.close_button.setGraphicsEffect(self.close_opacity)
        self.close_button.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hover_animation = QPropertyAnimation(self.close_opacity, b'opacity', self)
        self.hover_animation.setDuration(180)
        self.topmost_timer = QTimer(self)
        self.topmost_timer.setInterval(60_000)
        self.topmost_timer.timeout.connect(self.check_topmost)
        self.topmost_timer.start()

    def check_topmost(self):
        if self.isVisible() and self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint:
            restore_topmost(int(self.winId()))

    def dismiss(self):
        self.hide()
        self.dismissed.emit()

    def animate_hover(self, entered):
        self.close_button.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not entered)
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.close_opacity.opacity())
        self.hover_animation.setEndValue(1.0 if entered else 0.0)
        self.hover_animation.start()

    def enterEvent(self, event):
        self.animate_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.animate_hover(False)
        super().leaveEvent(event)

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

    def animate_text(self, scale):
        self.timer.scale = scale
        self.timer.update()

    def set_audio_active(self, active):
        if self.audio_active == active:
            return
        self.audio_active = active
        if active and self.isVisible():
            self.start_audio_ripple()
        elif not active:
            self.ripple.stop()

    def start_audio_ripple(self):
        self.ripple.start(self.geometry().center(), self.status_color,
                          bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint), repeat=True)

    def moveEvent(self, event):
        super().moveEvent(event)
        if getattr(self, 'audio_active', False):
            center = self.geometry().center()
            self.ripple.move(center.x() - 160, center.y() - 160)

    def constrain_position(self, point):
        screens = QApplication.screens()
        if not screens:
            return point
        screen = QApplication.screenAt(point) or min(
            screens, key=lambda s: (s.availableGeometry().center() - point).manhattanLength())
        area = screen.availableGeometry()
        return QPoint(max(area.left(), min(point.x(), area.right() - self.width() + 1)),
                      max(area.top(), min(point.y(), area.bottom() - self.height() + 1)))

    def present(self, label, countdown, color, position='top-right', coordinates=None, scale=100, style='gradient'):
        appearing = not self.isVisible()
        placement = (position, tuple(coordinates) if coordinates is not None else None)
        relocating = placement != self.last_position
        self.last_position = placement
        self.timer.setText(countdown)
        self.widget_style = style
        self.status_color = QColor(color)
        self.timer.ink = QColor('#f2f6fc') if style in ('stripe', 'indicator') else QColor(color)
        self.widget_scale = scale / 100
        font_size = round(15 * self.widget_scale)
        inset = round(self.SIDE_WIDTH * self.widget_scale) + round(self.TEXT_PADDING * self.widget_scale)
        vertical = max(1, round(self.widget_scale))
        if style != 'gradient':
            inset = round((18 if style == 'capsule' else 12) * self.widget_scale)
            vertical = round(7 * self.widget_scale)
        left_inset = inset + (round(14 * self.widget_scale) if style == 'indicator' else 0)
        close_size = round(18 * self.widget_scale)
        right_inset = max(inset, close_size + round(4 * self.widget_scale))
        self.layout().setContentsMargins(left_inset, vertical, right_inset, vertical)
        self.caption.setVisible(style == 'card')
        self.caption.setText(label)
        self.caption.setStyleSheet(f'font-size: {round(10*self.widget_scale)}px; color: #c0ccdc; background: transparent;')
        self.caption.ensurePolished()
        self.timer.setStyleSheet(f'font-size: {font_size}px; font-weight: 650; color: {color};')
        self.timer.ensurePolished()
        metrics = self.timer.fontMetrics()
        # Reserve equal digit widths so ticking cannot move or resize the timer.
        digit_width = max(metrics.horizontalAdvance(str(digit)) for digit in range(10))
        width = digit_width * max(6, len(countdown.replace(':', ''))) + metrics.horizontalAdvance('::')
        width = max(width, metrics.horizontalAdvance(countdown))
        self.setToolTip(label + ('\nПланові інтервали — у головному вікні. Світло не гарантоване.'
                                 if countdown == 'Екстрені' else ''))
        caption_height = self.caption.fontMetrics().height() if style == 'card' else 0
        if style == 'card':
            width = max(width, self.caption.fontMetrics().horizontalAdvance(label))
        self.setFixedSize(width + left_inset + right_inset, metrics.height() + 2 * vertical + caption_height)
        self.close_button.setGeometry(self.width() - close_size - round(2*self.widget_scale),
                                      (self.height()-close_size)//2, close_size, close_size)
        self.close_button.symbol_size = metrics.capHeight()
        self.close_button.stroke = max(1.2, 1.5 * self.widget_scale)
        self.close_button.update()
        self.close_button.raise_()
        self.update()
        self.setAccessibleName(f'{label}: {countdown}')
        screen = QApplication.primaryScreen()
        if screen and self.press_position is None:
            area = screen.availableGeometry()
            right = area.right() - self.width() + 1
            bottom = area.bottom() - self.height() + 1
            # Reserve the title-bar controls at the top-right of maximized windows.
            positions = {
                'top': (area.left() + (area.width() - self.width()) // 2, area.top()),
                'top-right': (max(area.left(), right - 150), area.top()),
                'top-left': (area.left(), area.top()),
                'bottom': (area.left() + (area.width() - self.width()) // 2, bottom),
                'bottom-right': (right, bottom),
                'bottom-left': (area.left(), bottom),
            }
            destination = QPoint(*positions.get(position, positions['top-right']))
            if coordinates is not None:
                destination = self.constrain_position(QPoint(*coordinates))
            if appearing:
                self.position_animation.stop()
                self.move(destination)
            elif relocating:
                self.position_animation.stop()
                self.ripple.stop()
                self.text_animation.stop()
                self.animate_text(1.0)
                self.position_animation.setStartValue(self.pos())
                self.position_animation.setEndValue(destination)
                self.position_animation.start()
            elif self.position_animation.state() != self.position_animation.State.Running:
                self.move(destination)
        if not self.isVisible():
            self.show()
        if appearing:
            self.text_animation.stop()
            self.animate_text(0.0)
            self.text_animation.start()
            if self.audio_active:
                self.start_audio_ripple()
            else:
                self.ripple.start(self.geometry().center(), color,
                                  bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
        elif self.audio_active:
            self.ripple.color = QColor(color)
            if not self.ripple.isVisible():
                self.start_audio_ripple()

    def hideEvent(self, event):
        self.hover_animation.stop()
        self.close_opacity.setOpacity(0)
        self.close_button.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.press_position = None
        self.dragging = False
        self.ripple.stop()
        self.position_animation.stop()
        self.text_animation.stop()
        super().hideEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.position_animation.stop()
            self.press_position = event.globalPosition().toPoint()
            self.press_origin = self.pos()
            self.dragging = False
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.press_position is not None:
            delta = event.globalPosition().toPoint() - self.press_position
            if delta.manhattanLength() >= QApplication.startDragDistance():
                self.dragging = True
            if self.dragging:
                self.move(self.constrain_position(self.press_origin + delta))
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.press_position is not None:
            dragged = self.dragging
            self.press_position = None
            self.dragging = False
            if dragged:
                self.dragged.emit(self.x(), self.y())
            else:
                self.activated.emit()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

