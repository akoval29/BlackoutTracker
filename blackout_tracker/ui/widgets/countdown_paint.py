"""Drawing routines for countdown styles."""
from PySide6.QtCore import Qt, QRectF, QPointF, QVariantAnimation, QEasingCurve, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class AirIndicator(QWidget):
    hint_changed = Signal(str)
    STATES = {
        'clear': ('Без тривоги', '#81ead6'),
        'active': ('Тривога', '#ff807c'),
        'partial': ('Часткова тривога', '#ffbf65'),
        'unconfirmed': ('Відбій не підтверджено', '#ffbf65'),
        'unknown': ('Немає даних', '#b5c4d7'),
    }

    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet('background: transparent;')
        self.status = 'unknown'
        self.offline = False
        self.details = ''
        self.style_key = ''
        self.scale = 1.0
        self.pulse = QVariantAnimation(self)
        self.pulse.setDuration(1000)
        self.pulse.setStartValue(0.0)
        self.pulse.setKeyValueAt(.5, 1.0)
        self.pulse.setEndValue(0.0)
        self.pulse.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.pulse.valueChanged.connect(self.update_pulse)
        self.hide()

    def update_pulse(self, value):
        self.update()

    def set_offline(self, offline):
        if self.offline == offline:
            return
        self.offline = offline
        if offline:
            self.pulse.stop()
        self.sync_hint()
        self.update()

    def sync_hint(self):
        label = self.STATES[self.status][0]
        hint = self.details or label
        if self.offline:
            label = 'Немає зв’язку · ' + label
            hint = 'Зв’язок втрачено. Очікуємо свіжі дані про тривоги.\n' + hint
        self.hint_changed.emit(hint)
        self.setAccessibleName(label)

    def present(self, status, details='', *, last_active=False, event=None):
        if status not in ('active', 'clear', 'partial'):
            status = 'unconfirmed' if last_active and status != 'unselected' else 'unknown'
        changed = status != self.status
        self.status = status
        self.details = details
        self.sync_hint()
        if changed or event:
            self.pulse.stop()
            if self.isVisible() and event in ('air_raid', 'all_clear'):
                self.pulse.setLoopCount(10 if event == 'air_raid' else 2)
                self.pulse.start()
            self.update()

    def hideEvent(self, event):
        self.pulse.stop()
        super().hideEvent(event)

    def arrange(self, style, scale):
        self.style_key, self.scale = style, scale
        w, h = self.parentWidget().width(), self.parentWidget().height()
        if style == 'air_card':
            self.setGeometry(0, 0, w, round(26 * scale))
        elif style == 'air_capsule':
            self.setGeometry(w - round(55 * scale), (h - round(32 * scale)) // 2,
                             round(32 * scale), round(32 * scale))
        elif style == 'air_glow':
            self.setGeometry(round(9 * scale), 0, round(26 * scale), h)
        elif style == 'air_gradient':
            self.setGeometry(round(19 * scale), 0, round(26 * scale), h)
        else:
            self.setGeometry(0, 0, round((35 if style == 'air_satellite' else 39) * scale), h)
        self.show()
        self.update()

    def paintEvent(self, event):
        label, ink = self.STATES[self.status]
        s = self.scale
        w, h = self.width() / s, self.height() / s
        color = QColor('#a6b2c1' if self.offline else ink)
        if self.offline:
            label = 'Немає зв’язку'
        pulse = self.pulse.currentValue() if self.pulse.state() == QVariantAnimation.State.Running else 0
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.scale(s, s)
            cx, cy, size = w / 2, h / 2, 22
            wash = QColor(color)
            wash.setAlpha(round(36 + 58 * pulse))
            p.setBrush(wash)
            p.setPen(Qt.PenStyle.NoPen)
            if self.style_key == 'air_split':
                p.drawRoundedRect(QRectF(1, 1, w-3, h-2), 7, 7)
                p.setPen(QPen(QColor('#536374'), .8))
                p.drawLine(QPointF(w-1, 7), QPointF(w-1, h-7))
            elif self.style_key == 'air_capsule':
                p.drawEllipse(QPointF(cx, cy), 14, 14)
                size = 20
            elif self.style_key == 'air_satellite':
                p.setBrush(QColor('#ed0f1620'))
                p.setPen(QPen(color, 1))
                radius = min(16.5, cx - .6, cy - .6)
                p.drawEllipse(QPointF(cx, cy), radius, radius)
            elif self.style_key == 'air_card':
                cx, size = 18, 17
                p.setPen(QPen(QColor('#44556b'), .8))
                p.drawLine(QPointF(10, h-1), QPointF(w-10, h-1))
                font = QFont('Segoe UI')
                font.setPixelSize(12)
                font.setWeight(QFont.Weight.DemiBold)
                p.setFont(font)
                while font.pixelSize() > 9 and p.fontMetrics().horizontalAdvance(label) > w-37:
                    font.setPixelSize(font.pixelSize()-1)
                    p.setFont(font)
                p.setPen(color)
                p.drawText(QRectF(32, 0, w-37, h), Qt.AlignmentFlag.AlignVCenter, label)
            else:
                size = 18
            size *= 1 + .12 * pulse
            p.translate(cx - size/2, cy - size/2)
            p.scale(size/24, size/24)
            self.draw_icon(p, color.lighter(round(100 + pulse*35)))
            if self.offline:
                self.draw_wifi_off(p)

    @staticmethod
    def draw_wifi_off(p):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#172231'))
        p.drawEllipse(QPointF(18, 17), 7.5, 7.5)
        ink = QColor('#d3dae4')
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ink, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for radius in (7, 4):
            p.drawArc(QRectF(18-radius, 21-radius, 2*radius, 2*radius), 45*16, 90*16)
        p.drawPoint(QPointF(18, 20.5))
        for color, width in ((QColor('#172231'), 3.4), (ink, 1.6)):
            p.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(13.5, 12.5), QPointF(22.5, 21.5))

    def draw_icon(self, p, color):
        def line(ink, *points):
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(ink, 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([QPointF(x, y) for x, y in points])

        path = QPainterPath()
        if self.status == 'active':
            path.moveTo(5.5, 18)
            path.lineTo(5.5, 13.5)
            path.cubicTo(5.5, 4.5, 18.5, 4.5, 18.5, 13.5)
            path.lineTo(18.5, 18)
            p.fillPath(path, color)
            line(QColor('#172231'), (9, 14), (9.4, 12), (10.5, 11))
            for a, b in [((12, 1), (12, 3.6)), ((4, 4), (6, 6)), ((20, 4), (18, 6)),
                         ((1, 11), (3, 11)), ((21, 11), (23, 11)), ((4, 21), (20, 21))]:
                line(color, a, b)
            return
        path.moveTo(12, 2)
        path.lineTo(21, 5.5)
        path.lineTo(21, 11)
        path.cubicTo(21, 17, 16, 20, 12, 22)
        path.cubicTo(8, 20, 3, 17, 3, 11)
        path.lineTo(3, 5.5)
        path.closeSubpath()
        p.setPen(QPen(color, 1.9))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        if self.status == 'clear':
            line(color, (7.8, 11.7), (10.7, 14.5), (16.5, 8.8))
        else:
            font = QFont('Segoe UI')
            font.setPixelSize(15)
            font.setBold(True)
            p.setFont(font)
            symbol = '!' if self.status == 'partial' else '?'
            p.drawText(QRectF(0, 1.7, 24, 18), Qt.AlignmentFlag.AlignCenter, symbol)


class CountdownPaintMixin:
    def paintEvent(self, event):
        painter = QPainter(self)
        if self.widget_style not in ('gradient', 'air_gradient'):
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
        radius = self.height() / 2 if self.widget_style in ('capsule', 'air_capsule') else 7 * s
        painter.setPen(Qt.PenStyle.NoPen)
        if self.widget_style in ('glow', 'air_glow'):
            rect.adjust(4 * s, 4 * s, -4 * s, -4 * s)
            for spread in (4, 3, 2, 1):
                glow = QColor(self.status_color)
                glow.setAlpha(18 + (4 - spread) * 10)
                painter.setPen(QPen(glow, spread * 2 * s))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect, radius, radius)
            painter.setPen(QPen(self.status_color, s))
        if self.widget_style == 'air_satellite':
            rect.adjust(39*s, 0, 0, 0)
        if self.widget_style.startswith('air_') and self.widget_style != 'air_glow':
            painter.setPen(QPen(QColor('#526780'), .7*s))
            painter.setBrush(QColor('#ed0f1620'))
        else:
            painter.setBrush(QColor(15, 22, 32, 205))
        painter.drawRoundedRect(rect, radius, radius)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.status_color)
        if self.widget_style == 'air_satellite':
            painter.drawRoundedRect(QRectF(45*s, 8*s, 3*s, self.height()-16*s), 1.5*s, 1.5*s)
        elif self.widget_style == 'stripe':
            painter.drawRoundedRect(QRectF(5*s, 6*s, 3*s, self.height()-12*s), 1.5*s, 1.5*s)
        elif self.widget_style == 'indicator':
            painter.drawEllipse(QRectF(10*s, self.height()/2-3*s, 6*s, 6*s))
