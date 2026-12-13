"""Main window network status behavior."""
from datetime import datetime
from blackout_tracker.power.schedule import KYIV_TIMEZONE, is_schedule_fresh
from blackout_tracker.services.network_monitor import STATES as NETWORK_STATES
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor
from blackout_tracker.core.json_storage import save_json_atomic
from blackout_tracker.audio.events import NetworkSounds
from blackout_tracker.audio.catalog import load_registry, message_paths, fragment_pause_ms
from blackout_tracker.core.settings import SOUND_MESSAGES

SERVICE_ERRORS = {
    'schedule': 'Не вдалося оновити графік відключень',
    'alerts': 'Не вдалося оновити дані про повітряні тривоги',
}


def network_hint(monitor, failures):
    lines = [NETWORK_STATES[monitor.state][2]]
    if monitor.checked:
        lines.append('Перевірено: ' + monitor.checked.strftime('%H:%M:%S'))
    lines.extend(text for key, text in SERVICE_ERRORS.items() if key in failures)
    lines.append('Натисніть для діагностики')
    return '\n'.join(lines)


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
        if not hasattr(self, '_network_sounds'):
            self._network_sounds = NetworkSounds()
        message = self._network_sounds.evaluate(self.network_monitor.state)
        if self.network_monitor.state == 'offline' and not self._network_sounds.offline:
            if not getattr(self, '_network_unverified', False):
                self._network_unverified = True
                self.event_toast.enqueue([{'toast_kind': 'network',
                    'title': 'Не вдалося перевірити доступ до інтернету',
                    'description': 'Google і Cloudflare не відповіли. Причина невідома.'}])
        elif self.network_monitor.state in ('online', 'disconnected', 'disabled'):
            self._network_unverified = False
        if message:
            entry = load_registry()['messages'][message]
            self.event_toast.enqueue([{'toast_kind': 'network',
                                      'title': entry['translations']['ua']['text'], 'description': ''}])
            self.audio_player.cancel_tag('network')
            language = self.preferences.get('audio_language', 'ua')
            key = next(k for k, v in SOUND_MESSAGES.items() if v == message)
            if self.preferences.get(key, True) and language in entry['translations']:
                offline = self._network_sounds.offline
                self.audio_player.enqueue(message_paths(message, language), tag='network',
                    with_intro=True, language=language, pause_ms=fragment_pause_ms(),
                    guard=lambda: self._network_sounds.offline == offline
                    and self.network_monitor.enabled and self.preferences.get(key, True)
                    and self.preferences.get('audio_language') == language)
        color = NETWORK_STATES[self.network_monitor.state][1]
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
        self.network_button.setToolTip(network_hint(self.network_monitor, getattr(self, '_service_failures', ())))

    def update_service_hint(self):
        failures = self.unavailable_services()
        if self.schedule_worker is not None and not self.offline:
            failures.discard('schedule')
        if failures == getattr(self, '_service_failures', None):
            return
        self._service_failures = failures
        self.network_button.setToolTip(network_hint(self.network_monitor, failures))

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
        elif self.offline or not is_schedule_fresh(self.schedule, datetime.now(KYIV_TIMEZONE)):
            schedule = ('fail', SERVICE_ERRORS['schedule'])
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
            alerts = ('fail', SERVICE_ERRORS['alerts'])
        else:
            alerts = ('ok', 'Останнє отримання даних успішне')
        self.network_panel.set_row('schedule', *schedule)
        self.network_panel.set_row('alerts', *alerts)
