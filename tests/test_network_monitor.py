import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QFont, QFontDatabase
from blackout_tracker.services.network_monitor import NetworkMonitor, classify
from blackout_tracker.ui.main_window import MainWindow
from blackout_tracker.ui.theme import APP_STYLESHEET
from blackout_tracker.core.settings import load_settings, normalize_settings


class NetworkTests(unittest.TestCase):
    def test_service_failures_do_not_change_internet_status_or_trigger_network_audio(self):
        host = SimpleNamespace(network_monitor=SimpleNamespace(state='online', checked=None, enabled=True),
                               network_button=QPushButton(), event_toast=Mock(), audio_player=Mock(),
                               preferences={'alert_location_uid': '14'}, region='kyiv-region', group='6.1',
                               schedule_worker=None, schedule_checked=False, schedule=None, offline=False,
                               air_client=SimpleNamespace(endpoint='https://example.test', attempt_completed=True),
                               air_service_status='clear', warning=Mock(), tick=Mock())
        host.unavailable_services = lambda: MainWindow.unavailable_services(host)
        MainWindow.update_network_indicator(host)
        for _ in range(2):
            MainWindow.failed(host, 'HTTP 503')
        host.event_toast.enqueue.assert_called_once()
        event = host.event_toast.enqueue.call_args.args[0][0]
        self.assertEqual(event['toast_kind'], 'schedule_data_lost')
        self.assertIn('графік відключень', event['title'])
        self.assertNotIn('інтернет', event['title'].lower())
        host.air_service_status = 'unavailable'
        MainWindow.update_service_hint(host)
        MainWindow.update_network_indicator(host)
        hint = host.network_button.toolTip()
        self.assertIn('Інтернет доступний', hint)
        self.assertIn('графік відключень', hint)
        self.assertIn('повітряні тривоги', hint)
        host.schedule_checked = False
        MainWindow.update_service_hint(host)
        self.assertNotIn('графік', host.network_button.toolTip())
        self.assertIn('тривоги', host.network_button.toolTip())
        host.air_service_status = 'clear'
        MainWindow.update_service_hint(host)
        self.assertNotIn('тривоги', host.network_button.toolTip())
        host.event_toast.enqueue.assert_called_once()
        host.audio_player.enqueue.assert_not_called()

    def test_unreachable_probe_sites_do_not_announce_internet_loss_or_recovery(self):
        host = SimpleNamespace(network_monitor=SimpleNamespace(state='online', checked=None, enabled=True),
                               network_button=QPushButton(), event_toast=Mock(), audio_player=Mock(),
                               preferences={'audio_language': 'ua'})
        for state in ('online', 'limited', 'offline', 'offline', 'online'):
            host.network_monitor.state = state
            MainWindow.update_network_indicator(host)
        host.event_toast.enqueue.assert_called_once()
        self.assertIn('Не вдалося перевірити', host.event_toast.enqueue.call_args.args[0][0]['title'])
        host.audio_player.enqueue.assert_not_called()

    def test_late_dns_callback_after_window_cleanup(self):
        monitor = NetworkMonitor()
        monitor.deleteLater()
        QCoreApplication.sendPostedEvents(monitor, QEvent.Type.DeferredDelete)
        monitor.dns_done(1, None)

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.previous_font = cls.app.font()
        cls.previous_style = cls.app.styleSheet()
        cls.font_id = QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
        cls.app.setFont(QFont('Segoe UI', 10))
        cls.app.setStyleSheet(APP_STYLESHEET)

    @classmethod
    def tearDownClass(cls):
        cls.app.setFont(cls.previous_font)
        cls.app.setStyleSheet(cls.previous_style)
        QFontDatabase.removeApplicationFont(cls.font_id)

    def test_router_failure_marks_widget_before_https_finishes(self):
        monitor = NetworkMonitor()
        self.addCleanup(monitor.stop)
        lost = []
        monitor.connectivity_lost.connect(lambda: lost.append(True))
        monitor.busy = True
        monitor.pending = {'router', 'cloudflare', 'google'}
        monitor.record(monitor.generation, 'router', 'info', 'No reply')
        self.assertEqual(lost, [True])
        self.assertTrue(monitor.busy)
        monitor.record(monitor.generation, 'cloudflare', 'ok', '')
        monitor.record(monitor.generation, 'google', 'ok', '')
        self.assertEqual(lost, [True])

    def test_ping_failure_does_not_override_working_https(self):
        results = {key: {'status': 'ok'} for key in ('dns', 'cloudflare', 'google')}
        results['router'] = {'status': 'info'}
        self.assertEqual(classify(results, 0), 'online')
        results['google']['status'] = 'fail'
        self.assertEqual(classify(results, 0), 'limited')

    def test_http_restriction_is_not_no_internet(self):
        results = {'cloudflare': {'status': 'warn'}, 'google': {'status': 'fail'}}
        self.assertEqual(classify(results, 5), 'limited')

    def test_offline_requires_confirmation_and_recovers(self):
        monitor = NetworkMonitor()
        try:
            for expected in ('limited', 'offline'):
                monitor.busy = True
                monitor.pending = set()
                monitor.results = {'adapter': {'status': 'ok'}}
                monitor.finish()
                self.assertEqual(monitor.state, expected)
            monitor.busy = True
            monitor.results.update({key: {'status': 'ok'} for key in ('dns', 'cloudflare', 'google')})
            monitor.finish()
            self.assertEqual(monitor.state, 'online')
            self.assertEqual(monitor.failures, 0)
            self.assertEqual(classify({'adapter': {'status': 'fail'}}, 2), 'disconnected')
        finally:
            monitor.stop()

    def test_expired_and_stopped_results_are_ignored(self):
        monitor = NetworkMonitor()
        monitor.busy = True
        monitor.generation = 3
        monitor.pending = {'dns'}
        monitor.record(2, 'dns', 'ok', 'late')
        self.assertEqual(monitor.results, {})
        monitor.stop()
        monitor.record(3, 'dns', 'ok', 'late')
        self.assertEqual(monitor.results, {})

    def test_single_switch_cancels_and_resumes_periodic_checks(self):
        monitor = NetworkMonitor()
        with patch.object(monitor, 'cancel_io') as cancel, patch.object(monitor, 'probe') as probe:
            monitor.busy = True
            monitor.pending = {'dns'}
            monitor.timer.start(45000)
            monitor.set_enabled(False)
            cancel.assert_called_once()
            self.assertFalse(monitor.busy)
            self.assertFalse(monitor.timer.isActive())
            monitor.refresh(True)
            probe.assert_not_called()
            monitor.configure_schedule(120)
            self.assertFalse(monitor.timer.isActive())
            with patch.object(monitor, 'refresh') as refresh:
                monitor.set_enabled(True)
                refresh.assert_called_once_with(detailed=True)
            monitor.busy = True
            monitor.pending = set()
            monitor.finish()
            self.assertEqual(monitor.timer.interval(), 120000)
            self.assertTrue(monitor.timer.isActive())
            monitor.stop()

    def test_schedule_settings_validate_and_default(self):
        for invalid in (True, 0, -1, 3601, '45', None):
            self.assertEqual(normalize_settings({'network_check_seconds': invalid})['network_check_seconds'], 60)
        self.assertEqual(normalize_settings({})['network_check_seconds'], 60)
        settings = normalize_settings({'network_monitor_enabled': False, 'network_auto_checks': False, 'network_check_seconds': 300})
        self.assertFalse(settings['network_monitor_enabled'])
        self.assertNotIn('network_auto_checks', settings)
        self.assertEqual(settings['network_check_seconds'], 300)

    def test_drawer_indicator_and_persisted_controls(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / 'settings.json').write_text('{}', encoding='utf-8')
        with patch.object(MainWindow, 'refresh'), patch.object(NetworkMonitor, 'start'), \
                patch('blackout_tracker.audio.player.AudioPlayer.enqueue'), \
                patch.object(NetworkMonitor, 'refresh') as refresh, \
                patch('blackout_tracker.alerts.client.AirAlertsClient.refresh'):
            window = MainWindow(folder, '6.1')
            try:
                window.show()
                window.panel_animation.setCurrentTime(window.panel_animation.duration())
                self.app.processEvents()
                self.assertFalse(window.expanded)
                self.assertFalse(window.network_button.isVisible())
                window.toggle_expanded()
                window.panel_animation.setCurrentTime(window.panel_animation.duration())
                self.app.processEvents()
                self.assertTrue(window.network_button.isVisible())
                self.assertEqual(window.network_button.parentWidget(), window.journal_button.parentWidget())
                self.assertLessEqual(abs(window.network_button.geometry().center().y() - window.journal_button.geometry().center().y()), 1)
                window.network_button.click()
                window.panel_animation.setCurrentTime(window.panel_animation.duration())
                self.app.processEvents()
                self.assertIs(window.drawer_pages.currentWidget(), window.network_panel)
                refresh.assert_called_with(detailed=True)
                self.assertEqual(window.network_panel.height(), window.main_panel.height())
                window.network_monitor.state = 'offline'
                window.network_monitor.changed.emit()
                self.assertIn('Інтернет', window.network_button.text())
                self.assertIn('Не вдалося перевірити', window.network_button.toolTip())
                self.assertLessEqual(window.network_button.geometry().right(), window.main_panel.width())
                window.grab().save(str(folder / 'diagnostics.png'))
                self.assertEqual(window.network_panel.interval.value(), 60)
                window.network_panel.interval.setValue(120)
                self.assertTrue(window.network_monitor.timer.isActive())
                self.assertTrue(window.network_panel.refresh_button.isEnabled())
                window.network_panel.enabled_switch.setChecked(False)
                self.assertFalse(window.network_monitor.enabled)
                self.assertFalse(window.network_panel.refresh_button.isEnabled())
                window.apply_settings(window.settings_panel.values())
                saved = load_settings(folder / 'settings.json', '6.1')
                self.assertFalse(saved['network_monitor_enabled'])
                self.assertNotIn('network_auto_checks', saved)
                self.assertEqual(saved['network_check_seconds'], 120)
                refresh.reset_mock()
                window.open_drawer_page(window.network_panel)
                refresh.assert_not_called()
                window.network_panel.enabled_switch.setChecked(True)
                refresh.assert_called_once_with(detailed=True)
                refresh.reset_mock()
                window.network_panel.refresh_button.click()
                refresh.assert_called_once_with(detailed=True)
                window.network_button.click()
                self.assertFalse(window.settings_open)
            finally:
                window.network_monitor.stop()
                window.air_client.stop()
                window.tick_timer.stop()
                window.poll_timer.stop()
                window.air_timer.stop()
                window.outside_clicks.stop()
                window.tray.hide()
                window.hide()
                window.overlay.hide()
                window.deleteLater()
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == '__main__':
    unittest.main()
