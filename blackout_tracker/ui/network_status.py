"""Main window network status behavior."""
from blackout_tracker.network_monitor import STATES as NETWORK_STATES
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor
from blackout_tracker.json_storage import save_json_atomic

class NetworkStatusMixin:
    """Behavior shared with MainWindow; uses its initialized widgets and state."""

    def set_network_enabled(self, enabled):
        updated = dict(self.preferences, network_monitor_enabled=enabled)
        try:
            save_json_atomic(self.folder / 'settings.json', updated)
        except OSError:
            self.network_panel.present()
            self.network_panel.error.setText('Не вдалося зберегти налаштування. Спробуйте ще раз.')
            self.network_panel.error.show()
            return
        self.network_panel.error.hide()
        self.preferences = updated
        self.network_monitor.set_enabled(enabled)

    def set_network_schedule(self, seconds):
        updated = dict(self.preferences, network_check_seconds=seconds)
        try:
            save_json_atomic(self.folder / 'settings.json', updated)
        except OSError:
            self.network_panel.present()
            self.network_panel.error.setText('Не вдалося зберегти налаштування. Спробуйте ще раз.')
            self.network_panel.error.show()
            return
        self.network_panel.error.hide()
        self.preferences = updated
        self.network_monitor.configure_schedule(seconds)

    def update_network_indicator(self):
        label, color, description = NETWORK_STATES[self.network_monitor.state]
        self.network_button.setText('Інтернет')
        dot = QPixmap(12, 12)
        dot.fill(Qt.GlobalColor.transparent)
        painter = QPainter(dot)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawEllipse(2, 2, 8, 8)
        painter.end()
        self.network_button.setIcon(QIcon(dot))
        self.network_button.setStyleSheet(
            f'QPushButton {{ color: {color}; font-size: 12px; padding: 9px 7px; }}')
        checked = self.network_monitor.checked
        self.network_button.setToolTip(description + (
            '\nПеревірено: ' + checked.strftime('%H:%M:%S') if checked else '') + '\nНатисніть для діагностики')

    def update_network_services(self):
        if not hasattr(self, 'air_client'):
            return
        if not self.region or not self.group:
            schedule = ('info', 'Локацію або чергу не обрано')
        elif not self.preferences.get('auto_schedule_updates', True):
            schedule = ('info', 'Автооновлення вимкнено')
        elif self.schedule_worker is not None:
            schedule = ('info', 'Отримуємо дані…')
        elif not self.schedule_checked:
            schedule = ('info', 'Ще не перевірено')
        elif self.offline or (self.schedule or {}).get('stale'):
            schedule = ('fail', 'Немає свіжого оновлення графіка')
        else:
            schedule = ('ok', 'Останнє отримання даних успішне')
        status = getattr(self, 'air_service_status', 'unavailable')
        if not self.preferences.get('alert_location_uid'):
            alerts = ('info', 'Локацію не обрано')
        elif not self.preferences.get('auto_alert_updates', True):
            alerts = ('info', 'Автооновлення вимкнено')
        elif not self.air_client.endpoint:
            alerts = ('info', 'Сервер не підключено')
        elif not self.air_client.attempt_completed:
            alerts = ('info', 'Очікуємо першого результату')
        elif status in ('unavailable', 'stale'):
            alerts = ('fail', 'Немає актуальних даних про тривоги')
        else:
            alerts = ('ok', 'Останнє отримання даних успішне')
        self.network_panel.set_row('schedule', *schedule)
        self.network_panel.set_row('alerts', *alerts)
