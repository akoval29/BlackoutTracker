from blackout_tracker.ui.widgets.countdown_paint import AirIndicator, CountdownPaintMixin
from blackout_tracker.core.settings import AIR_WIDGET_STYLES
from PySide6.QtCore import Qt, Signal, QPoint, QPointF, QRectF, QPropertyAnimation, QEasingCurve, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QGraphicsOpacityEffect, QAbstractButton, QToolTip
from blackout_tracker.platform_windows.topmost import restore_topmost, TOPMOST_CHECK_INTERVAL_MS
from blackout_tracker.ui.components.ripple_animation import RippleAnimation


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


class TimerLabel(QLabel):
    def __init__(self, text):
        super().__init__(text)
        self.ink = QColor('#5ee0af')

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setPen(self.ink)
        painter.setFont(self.font())
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.text())
        painter.end()



class CountdownWidget(CountdownPaintMixin, QWidget):
    dismissed = Signal()
    activated = Signal()
    dragged = Signal(int, int)
    SIDE_WIDTH = 20
    TEXT_PADDING = 6

    def __init__(self, preview=False):
        super().__init__()
        self.preview = preview
        self.setWindowTitle('BlackoutTracker · Оверлей')
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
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
        self.timer = TimerLabel('∞')
        self.timer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.timer)
        self.air_hint = 'Тривоги: очікуємо оновлення'
        self.schedule_hint = ''
        self.air_indicator = AirIndicator(self)
        self.air_indicator.hint_changed.connect(self.set_air_hint)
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
        self.topmost_timer.setInterval(TOPMOST_CHECK_INTERVAL_MS)
        self.topmost_timer.timeout.connect(self.check_topmost)

    def check_topmost(self):
        if not self.preview and self.isVisible() and self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint:
            restore_topmost(int(self.winId()))

    def showEvent(self, event):
        super().showEvent(event)
        if not self.preview:
            self.topmost_timer.start()
        self.check_topmost()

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

    def set_opacity_percent(self, value):
        self.setWindowOpacity(value / 100)
        self.ripple.setWindowOpacity(value / 100)

    def set_audio_active(self, active):
        if self.audio_active == active:
            return
        self.audio_active = active
        if active and self.isVisible():
            self.start_audio_ripple()
        elif not active:
            self.ripple.stop()

    def start_audio_ripple(self):
        self.ripple.start(self.status_color,
                          bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint), repeat=True)

    def moveEvent(self, event):
        super().moveEvent(event)
        if hasattr(self, 'ripple') and self.ripple.isVisible():
            self.ripple.sync_geometry()

    def constrain_position(self, point):
        screens = QApplication.screens()
        if not screens:
            return point
        screen = QApplication.screenAt(point) or min(
            screens, key=lambda s: (s.availableGeometry().center() - point).manhattanLength())
        area = screen.availableGeometry()
        return QPoint(max(area.left(), min(point.x(), area.right() - self.width() + 1)),
                      max(area.top(), min(point.y(), area.bottom() - self.height() + 1)))

    def set_air_hint(self, text):
        self.air_hint = text
        self.sync_tooltip()

    def sync_tooltip(self):
        text = '\n'.join(part for part in (self.air_hint, self.schedule_hint) if part)
        if text == self.toolTip():
            return
        if QToolTip.isVisible() and QToolTip.text() == self.toolTip():
            QToolTip.hideText()
        self.setToolTip(text)
        self.air_indicator.setToolTip(text)
        self.setAccessibleDescription(text)

    def present(self, label, countdown, color, position='top-right', coordinates=None, scale=100,
                style='gradient', *, schedule_hint=None):
        # A new target can have the same layout and countdown width.
        self.schedule_hint = schedule_hint or label
        if schedule_hint is None and countdown == 'Екстрені':
            self.schedule_hint += '\nПланові інтервали — у головному вікні. Світло не гарантоване.'
        self.sync_tooltip()
        appearing = not self.isVisible()
        placement = (position, tuple(coordinates) if coordinates is not None else None)
        relocating = placement != self.last_position
        self.last_position = placement
        self.timer.setText(countdown)
        # Numeric countdowns reserve the widest digit. Reuse geometry between ticks.
        numeric = countdown.replace(':', '').isascii() and countdown.replace(':', '').isdigit()
        screen = QApplication.primaryScreen()
        geometry = screen.availableGeometry() if screen else None
        key = (label, color, style, scale, placement, geometry, len(countdown) if numeric else countdown)
        if not appearing and not relocating and key == getattr(self, '_presentation_key', None):
            self.setAccessibleName(f'{label}: {countdown}')
            return
        self._presentation_key = key
        self.widget_style = style
        self.status_color = QColor(color)
        self.timer.ink = QColor('#f2f6fc') if style in ('stripe', 'indicator', 'air_satellite') else QColor(color)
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
        top = vertical
        if style in AIR_WIDGET_STYLES:
            left, right, padding = {
                'air_split': (48, 22, 8),
                'air_capsule': (15, 58, 7),
                'air_satellite': (55, 22, 8),
                'air_card': (22, 22, 3),
                'air_gradient': (48, 26, 2),
                'air_glow': (38, 24, 9),
            }[style]
            left_inset = round(left * self.widget_scale)
            right_inset = round(right * self.widget_scale)
            vertical = round(padding * self.widget_scale)
            top = round(27 * self.widget_scale) if style == 'air_card' else vertical
        self.layout().setContentsMargins(left_inset, top, right_inset, vertical)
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
        text_height = metrics.height()
        screen = QApplication.primaryScreen()
        if screen and len(countdown) > 20:
            width = min(metrics.horizontalAdvance(countdown),
                        max(120, screen.availableGeometry().width() // 2 - left_inset - right_inset))
            text_height = metrics.boundingRect(0, 0, width, 10000,
                                               Qt.TextFlag.TextWordWrap, countdown).height()
        caption_height = self.caption.fontMetrics().height() if style == 'card' else 0
        if style == 'card':
            if len(countdown) > 20:
                self.caption.hide()
                caption_height = 0
            else:
                width = max(width, self.caption.fontMetrics().horizontalAdvance(label))
        if style == 'air_card':
            width = max(width, round(114 * self.widget_scale))
            text_height = max(text_height, close_size)
        self.setFixedSize(width + left_inset + right_inset, text_height + top + vertical + caption_height)
        if style in AIR_WIDGET_STYLES:
            self.air_indicator.arrange(style, self.widget_scale)
        else:
            self.air_indicator.hide()
        close_y = top + (self.height() - top - vertical - close_size) // 2
        self.close_button.setGeometry(self.width() - close_size - round(2*self.widget_scale),
                                      close_y, close_size, close_size)
        self.close_button.symbol_size = metrics.capHeight()
        self.close_button.stroke = max(1.2, 1.5 * self.widget_scale)
        self.close_button.update()
        self.close_button.raise_()
        self.ripple.sync_geometry()
        self.update()
        self.setAccessibleName(f'{label}: {countdown}')
        if self.preview:
            return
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
                self.position_animation.setStartValue(self.pos())
                self.position_animation.setEndValue(destination)
                self.position_animation.start()
            elif self.position_animation.state() != self.position_animation.State.Running:
                self.move(destination)
        if not self.isVisible():
            self.show()
        if self.audio_active:
            self.ripple.color = QColor(color)
            if not self.ripple.isVisible():
                self.start_audio_ripple()

    def hideEvent(self, event):
        self.topmost_timer.stop()
        self.hover_animation.stop()
        self.close_opacity.setOpacity(0)
        self.close_button.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.press_position = None
        self.dragging = False
        self.ripple.stop()
        self.position_animation.stop()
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

