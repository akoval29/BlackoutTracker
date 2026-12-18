import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from blackout_tracker.core.settings import normalize_settings
from blackout_tracker.core.json_storage import save_json_atomic
from blackout_tracker.ui.main_window import MainWindow
from blackout_tracker.ui.panels.settings_panel import SettingsPanel


class RefreshControlsTests(unittest.TestCase):
    def test_schedule_cooldown_survives_failure_and_blocks_all_entry_points(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            save_json_atomic(folder / 'settings.json', dict(auto_schedule_updates=False, auto_alert_updates=False,
                                                           network_monitor_enabled=False))
            with patch('blackout_tracker.controllers.schedule_controller.ScheduleFetchWorker') as worker_type, \
                    patch('blackout_tracker.ui.main_window.time.monotonic', return_value=100) as clock:
                window = MainWindow(folder, '6.1')
                worker_type.return_value.region = window.region
                worker_type.return_value.group = window.group
                worker_type.return_value.operator = window.preferences['operator']
                try:
                    window.preferences['auto_schedule_updates'] = True
                    window.refresh_automatically()
                    self.assertEqual(worker_type.call_count, 1)
                    window.finished()
                    self.assertTrue(window.refresh_button.isEnabled())
                    clock.return_value = 107
                    window.refresh_button.click()
                    self.assertEqual(worker_type.call_count, 2)
                    self.assertEqual(window.refresh_button.text(), 'Оновлення…')
                    window.failed('Offline')
                    window.finished()
                    self.assertFalse(window.refresh_button.isEnabled())
                    self.assertEqual(window.refresh_button.text(), 'Не вдалося оновити')
                    window.refresh_button.result.stop()
                    window.refresh_button.render_state()
                    self.assertIn('2:00', window.refresh_button.text())
                    window.refresh()
                    self.assertEqual(worker_type.call_count, 2)
                    clock.return_value = 115
                    window.refresh_automatically()
                    self.assertEqual(worker_type.call_count, 3)
                    window.finished()
                    self.assertIn('1:52', window.refresh_button.text())
                    clock.return_value = 227
                    window.update_refresh_controls()
                    self.assertTrue(window.refresh_button.isEnabled())
                    window.refresh()
                    self.assertEqual(worker_type.call_count, 4)
                finally:
                    window.preferences['auto_schedule_updates'] = False
                    window.schedule_worker = None
                    window.air_client.stop()
                    window.hide()
                    window.overlay.hide()
                    window.tray.hide()
                    window.deleteLater()
                    self.app.processEvents()

    def test_alert_manual_request_after_auto_has_independent_cooldown(self):
        from blackout_tracker.alerts.client import AirAlertsClient
        client = AirAlertsClient('https://example.com/alerts')
        client.select('255')
        client.network = Mock()
        try:
            with patch('blackout_tracker.alerts.client.time.monotonic', return_value=100) as clock:
                client.refresh()
                self.assertEqual(client.network.get.call_count, 1)
                client.reply = None
                clock.return_value = 107
                client.refresh_manually()
                self.assertEqual(client.network.get.call_count, 2)
                client.reply = None
                clock.return_value = 114
                client.refresh_manually()
                self.assertEqual(client.network.get.call_count, 2)
                clock.return_value = 122
                client.refresh()
                self.assertEqual(client.network.get.call_count, 3)
                self.assertEqual(client.next_manual_request_at, 227)
                client.reply = None
                client.retry_at = 300
                clock.return_value = 227
                client.refresh_manually()
                self.assertEqual(client.network.get.call_count, 3)
                clock.return_value = 300
                client.refresh_manually()
                self.assertEqual(client.network.get.call_count, 4)
        finally:
            client.reply = None
            client.deleteLater()

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_spinner_delay_visibility_and_success(self):
        from PySide6.QtTest import QTest
        from blackout_tracker.ui.components.activity import RefreshButton
        button = RefreshButton()
        self.addCleanup(button.deleteLater)
        button.show()
        button.begin(False)
        button.finish(True)
        QTest.qWait(330)
        self.assertTrue(button.icon().isNull())
        self.assertEqual(button.text(), 'Оновити зараз')
        button.begin(True)
        self.assertFalse(button.isEnabled())
        self.assertTrue(button.icon().isNull())
        QTest.qWait(360)
        self.assertFalse(button.icon().isNull())
        button.hide()
        self.assertFalse(button.spinner.frames.isActive())
        button.show()
        self.assertTrue(button.spinner.frames.isActive())
        button.result.setInterval(80)
        button.finish(True)
        self.assertEqual(button.text(), 'Оновлено')
        self.assertTrue(button.icon().isNull())
        QTest.qWait(150)
        self.assertEqual(button.text(), 'Оновити зараз')
        button.hide()

    def test_fixed_frequency_and_roundtrip(self):
        panel = SettingsPanel(normalize_settings({'refresh_minutes': 1}))
        panel.ensure_page(4)
        try:
            panel.auto_schedule_updates.setChecked(False)
            panel.load(normalize_settings(panel.values()))
            self.assertFalse(panel.auto_schedule_updates.isChecked())
            self.assertEqual(panel.values()['refresh_minutes'], 10)
            self.assertIn('10 хв', panel.schedule_frequency.text())
            self.assertIn('15 с', panel.alert_frequency.text())
            panel.set_last_update('schedule', '2026-12-04T12:34:56Z')
            self.assertIn('04.12.2026 14:34:56', panel.schedule_last_update.text())
        finally:
            panel.deleteLater()

    def test_disabled_startup_manual_refresh_and_resume(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh') as refresh:
            folder = Path(directory)
            save_json_atomic(folder / 'settings.json', dict(auto_schedule_updates=False, auto_alert_updates=False))
            window = MainWindow(folder, '6.1')
            try:
                self.app.processEvents()
                self.assertFalse(window.poll_timer.isActive())
                refresh.assert_not_called()
                window.settings_panel.refresh_button.click()
                refresh.assert_called_once()
                refresh.reset_mock()
                window.settings_panel.auto_schedule_updates.setChecked(True)
                self.assertTrue(window.poll_timer.isActive())
                self.assertEqual(window.poll_timer.interval(), 600000)
                refresh.assert_called_once()
                window.settings_panel.auto_schedule_updates.setChecked(False)
                self.assertFalse(window.poll_timer.isActive())
                refresh.reset_mock()
                window.refresh_automatically()
                refresh.assert_not_called()
            finally:
                window.air_client.stop()
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()
                self.app.processEvents()

    def test_alert_errors_keep_last_success_and_location_change_clears_it(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'):
            window = MainWindow(Path(directory), '6.1')
            try:
                from datetime import datetime
                from tests.test_air_alerts import snapshot, NOW
                clock = patch('blackout_tracker.alerts.state.datetime', wraps=datetime)
                mocked = clock.start()
                self.addCleanup(clock.stop)
                mocked.now.return_value = Mock()
                mocked.now.return_value.timestamp.return_value = NOW
                window.preferences['alert_location_uid'] = '255'
                window.air_payload = snapshot()
                window.update_air_alerts()
                self.assertEqual(window.overlay.air_indicator.status, 'clear')
                self.assertIn('Останнє успішне оновлення: 30.11 14:00:00', window.overlay.air_indicator.toolTip())
                previous = window.settings_panel.alert_last_update.text()
                self.assertIn('14:00:00', previous)
                indicator = window.overlay.air_indicator
                window.network_monitor.connectivity_lost.emit()
                self.assertTrue(indicator.offline)
                self.assertIn('Зв’язок втрачено', indicator.toolTip())
                window.update_air_alerts()
                window.receive_air_alerts(snapshot())
                self.assertTrue(indicator.offline)
                window.air_payload = None
                mocked.now.return_value.timestamp.return_value = NOW + 20
                window.update_air_alerts()
                self.assertEqual(window.overlay.air_indicator.status, 'clear')
                self.assertEqual(window.air_service_status, 'unavailable')
                mocked.now.return_value.timestamp.return_value = NOW + 30
                window.update_air_alerts()
                self.assertEqual(window.overlay.air_indicator.status, 'clear')
                self.assertIn('очікуємо оновлення', window.compact_air_alert.label.text())
                self.assertNotIn('очікуємо оновлення', window.overlay.air_indicator.toolTip())
                mocked.now.return_value.timestamp.return_value = NOW + 60
                window.update_air_alerts()
                self.assertEqual(window.overlay.air_indicator.status, 'clear')
                self.assertIn('дані застаріли', window.compact_air_alert.label.text())
                self.assertEqual(window.settings_panel.alert_last_update.text(), previous)
                self.assertIn('14:00:00', window.overlay.air_indicator.toolTip())
                window.receive_air_alerts(snapshot('255', fetchedAt='2026-11-30T12:01:00Z', stale=True))
                self.assertTrue(indicator.offline)
                window.receive_air_alerts(snapshot('255', fetchedAt='2026-11-30T12:01:00Z'))
                self.assertFalse(indicator.offline)
                self.assertEqual(window.overlay.air_indicator.status, 'active')
                window.air_payload = None
                mocked.now.return_value.timestamp.return_value = NOW + 3600
                window.update_air_alerts()
                self.assertEqual(window.overlay.air_indicator.status, 'active')
                self.assertIn('відбій не підтверджено', window.overlay.air_indicator.toolTip())
                window.preferences['alert_location_uid'] = None
                window.update_air_alerts()
                self.assertEqual(window.overlay.air_indicator.status, 'unknown')
                self.assertIn('ще немає даних', window.settings_panel.alert_last_update.text())
                self.assertNotIn('14:00:00', window.overlay.air_indicator.toolTip())
            finally:
                window.air_client.stop()
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()
                self.app.processEvents()
