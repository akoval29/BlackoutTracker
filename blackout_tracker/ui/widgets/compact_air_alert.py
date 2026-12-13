"""Compact alert summary for the always-visible part of the main window."""
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QLabel
from blackout_tracker.power.schedule import parse_timestamp, KYIV_TIMEZONE


class CompactAirAlert(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName('compactAirAlert')
        self.scope = None
        self.confirmed_clear = False
        self.last_updated = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        self.icon = QLabel()
        self.icon.setFixedSize(22, 22)
        layout.addWidget(self.icon)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        text_layout.addWidget(self.label)
        self.updated_label = QLabel()
        self.updated_label.setWordWrap(True)
        self.updated_label.setTextFormat(Qt.TextFormat.PlainText)
        self.updated_label.setStyleSheet('color: #b7c7db; font-size: 11px;')
        text_layout.addWidget(self.updated_label)
        layout.addLayout(text_layout, 1)
        self.present('unselected')

    def widget_hint(self, location):
        location = location.replace(' територіальна громада', ' громада')
        stamp = self.last_updated.strftime('Останнє успішне оновлення: %d.%m %H:%M:%S · Київ') if self.last_updated else ''
        return '\n'.join(part for part in (self.hint_status, location, stamp) if part)

    def present(self, status, *, scope=None, event=None, last_active=False, details='', updated=None, previous=None):
        if scope != self.scope:
            self.scope = scope
            self.confirmed_clear = False
            self.last_updated = None
        if status == 'unselected':
            self.last_updated = None
        elif updated:
            try:
                self.last_updated = parse_timestamp(updated).astimezone(KYIV_TIMEZONE)
            except (ValueError, TypeError, AttributeError):
                pass
        updated_text = (self.last_updated.strftime('Оновлено: %d.%m.%Y %H:%M:%S · Київ')
                        if self.last_updated else '')
        self.updated_label.setText(updated_text)
        self.updated_label.setVisible(bool(updated_text))
        if event == 'all_clear':
            self.confirmed_clear = True
        elif status in ('active', 'partial'):
            self.confirmed_clear = False
        if status == 'active':
            text, color, symbol = 'Повітряна тривога', '#ff9b9b', 'alert'
        elif status == 'clear':
            text = 'Відбій повітряної тривоги' if self.confirmed_clear else 'Повітряної тривоги немає'
            color, symbol = '#86e9cf', 'check'
        elif status == 'partial':
            text, color, symbol = 'Тривога в частині території', '#ffd18c', 'alert'
        elif previous:
            text = ('Тривога, відбій не підтверджено' if last_active else
                    'Тривога в частині території' if previous == 'partial' else 'Тривоги не було')
            self.hint_status = text
            text += ' · ' + {'updating': 'очікуємо оновлення', 'paused': 'автооновлення вимкнено'}.get(
                status, 'дані застаріли')
            color, symbol = {'active': ('#ff9b9b', 'alert'), 'partial': ('#ffd18c', 'alert'),
                             'clear': ('#86e9cf', 'check')}[previous]
        elif last_active and status != 'unselected':
            text, color, symbol = 'Тривога: відбій не підтверджено', '#ffd18c', 'alert'
        else:
            text = {
                'unselected': 'Тривоги: оберіть локацію',
                'paused': 'Тривоги: автооновлення вимкнено',
                'updating': 'Тривоги: очікуємо оновлення',
                'stale': 'Тривоги: дані застаріли',
            }.get(status, 'Тривоги: немає даних')
            color, symbol = '#b7c7db', 'unknown'
        if last_active and status not in ('active', 'clear', 'partial', 'unselected') and not previous:
            self.hint_status = 'Відбій тривоги ще не підтверджено'
        elif not previous:
            self.hint_status = {
                'active': 'Зараз повітряна тривога',
                'clear': 'Відбій тривоги' if self.confirmed_clear else 'Тривоги немає',
                'partial': 'Тривога в частині обраної території',
                'unselected': 'Оберіть локацію для тривог',
                'paused': 'Оновлення даних про тривоги вимкнено',
            }.get(status, 'Немає свіжих даних про тривогу')
        self.label.setText(text)
        self.label.setStyleSheet(f'color: {color}; font-size: 12px; font-weight: 600;')
        self.setStyleSheet('#compactAirAlert { background: #26364b; border: 1px solid #4a607c; '
                          f'border-left: 3px solid {color}; border-radius: 8px; }}'
                          '#compactAirAlert QLabel { background: transparent; border: none; }')
        self.setToolTip(details or text)
        self.setAccessibleName(text)
        self.setAccessibleDescription('\n'.join(part for part in (details, updated_text) if part))
        pixmap = QPixmap(44, 44)
        pixmap.setDevicePixelRatio(2)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(color), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if symbol == 'alert':
            painter.drawPolygon(QPolygonF([QPointF(11, 2), QPointF(21, 20), QPointF(1, 20)]))
            painter.drawLine(11, 8, 11, 13)
            painter.drawPoint(11, 17)
        else:
            painter.drawEllipse(2, 2, 18, 18)
            if symbol == 'check':
                painter.drawLine(6, 11, 10, 15)
                painter.drawLine(10, 15, 16, 8)
            else:
                painter.drawLine(11, 6, 11, 12)
                painter.drawPoint(11, 16)
        if previous:
            painter.setBrush(QColor('#26364b'))
            painter.setPen(QPen(QColor('#e3ecfa' if status == 'updating' else '#ffbf65'), 1.4))
            painter.drawEllipse(QPointF(17, 17), 4.3, 4.3)
            painter.drawLine(17, 14, 17, 17)
            painter.drawLine(17, 17, 19, 18)
        painter.end()
        self.icon.setPixmap(pixmap)
