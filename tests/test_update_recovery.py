import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QCheckBox, QMenu
from blackout_tracker.controllers.update_controller import UpdateController
from blackout_tracker.ui.main_window import MainWindow


class FakeWindow(QObject):
    def __init__(self):
        super().__init__()
        self.preferences = {'check_updates': True}
        self.quitting = False
        self.faults = set()
        self.unavailable_services = lambda: self.faults
        self.settings_panel = SimpleNamespace(update_button=QPushButton(), auto_updates=QCheckBox(),
                                             update_status=QLabel(), update_notes=QLabel())
        self.app_update_button = QPushButton()
        self.settings = QPushButton()
        self.menu = QMenu()
        self.menu.addAction('Quit')
        self.tray = SimpleNamespace(contextMenu=lambda: self.menu)
        self.show_app_update = Mock()
        self.play_notification = Mock()


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = FakeWindow()
        self.controller = UpdateController(self.window)
        self.controller.supported = True
        self.factory = patch('blackout_tracker.controllers.update_controller.UpdateWorker').start()
        self.factory.return_value.release = None
        self.clock = patch('blackout_tracker.controllers.update_controller.time.monotonic', return_value=100).start()

    def tearDown(self):
        self.controller.timer.stop()
        self.controller.health_timer.stop()
        self.controller.handoff_timer.stop()
        self.controller.deleteLater()
        self.window.deleteLater()
        patch.stopall()

    def finish(self):
        self.controller.finished()

    def test_failure_accelerates_and_recovery_restores_six_hours(self):
        c = self.controller
        self.assertEqual(c.timer.interval(), 21600000)
        self.window.faults = {'alerts', 'schedule'}
        c.update_service_health()
        self.assertEqual(c.timer.interval(), 600000)
        self.assertEqual(self.factory.call_count, 1)
        self.factory.assert_called_with(None)  # No automatic download.
        c.checked(None)
        self.finish()
        for _ in range(20):
            c.update_service_health()
            c.auto_check()
        self.assertEqual(self.factory.call_count, 1)
        self.clock.return_value = 700
        c.auto_check()
        self.assertEqual(self.factory.call_count, 2)
        self.finish()
        self.window.faults.clear()
        c.update_service_health()
        self.assertEqual(c.timer.interval(), 21600000)

    def test_startup_manual_and_flapping_cannot_burst_automatic_requests(self):
        c = self.controller
        c.auto_check()
        self.finish()
        self.clock.return_value = 110
        self.window.faults.add('alerts')
        c.update_service_health()
        self.assertEqual(self.factory.call_count, 1)
        self.window.faults.clear()
        c.update_service_health()
        self.window.faults.add('schedule')
        c.update_service_health()
        self.assertEqual(self.factory.call_count, 1)
        c.clicked()  # An explicit request remains available.
        self.assertEqual(self.factory.call_count, 2)
        self.finish()
        self.clock.return_value = 700
        c.auto_check()
        self.assertEqual(self.factory.call_count, 2)
        self.clock.return_value = 710
        c.auto_check()
        self.assertEqual(self.factory.call_count, 3)

    def test_offline_metadata_retry_preserves_known_update(self):
        c = self.controller
        known = SimpleNamespace(version='9.0.0', notes='')
        c.checked(known)
        c.auto_check()
        c.failed('Offline')
        self.assertIs(c.release, known)
        self.assertTrue(c.recovery_mode)
        self.assertEqual(self.factory.call_count, 1)
        self.finish()
        self.clock.return_value = 700
        c.auto_check()
        c.checked(known)
        self.finish()
        self.assertFalse(c.recovery_mode)
        self.assertEqual(c.timer.interval(), 21600000)
        self.assertEqual(self.window.play_notification.call_count, 1)

    def test_disabled_checks_and_active_download_never_start_recovery_requests(self):
        c = self.controller
        self.window.preferences['check_updates'] = False
        self.window.faults.add('alerts')
        c.update_service_health()
        c.auto_check()
        self.factory.assert_not_called()
        self.window.preferences['check_updates'] = True
        c.installing = True
        c.auto_check()
        self.factory.assert_not_called()
        c.installing = False
        c.preference_changed(True)
        self.assertEqual(self.factory.call_count, 1)

    def test_unselected_paused_and_initial_services_are_not_failures(self):
        window = SimpleNamespace(preferences={'alert_location_uid': '14'}, region='kyiv-region', group='6.1',
                                 schedule_checked=False, offline=True, schedule=None,
                                 air_client=SimpleNamespace(endpoint='https://example.test', attempt_completed=False),
                                 air_service_status='unavailable')
        self.assertEqual(MainWindow.unavailable_services(window), set())
        window.schedule_checked = True
        window.air_client.attempt_completed = True
        self.assertEqual(MainWindow.unavailable_services(window), {'schedule', 'alerts'})
        window.preferences.update(auto_schedule_updates=False, auto_alert_updates=False)
        self.assertEqual(MainWindow.unavailable_services(window), set())
        window.preferences.update(auto_schedule_updates=True, auto_alert_updates=True, alert_location_uid=None)
        window.group = ''
        self.assertEqual(MainWindow.unavailable_services(window), set())
        window.group = '6.1'
        window.offline = False
        window.schedule = {'stale': True}
        self.assertEqual(MainWindow.unavailable_services(window), {'schedule'})
