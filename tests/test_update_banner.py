import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from blackout_tracker.ui.main_window import MainWindow
from blackout_tracker.controllers.update_controller import UpdateController


class UpdateBannerTests(unittest.TestCase):
    def test_available_progress_retry_and_current_version(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder, patch.object(MainWindow, 'refresh'), patch('blackout_tracker.alerts.client.AirAlertsClient.refresh'):
            window = MainWindow(Path(folder), '6.1')
            controller = UpdateController(window)
            controller.supported = True
            window.play_notification = lambda *_: None
            try:
                self.assertTrue(window.app_update_card.isHidden())
                release = SimpleNamespace(version='1.6.0', notes='Test')
                controller.checked(release)
                self.assertFalse(window.app_update_card.isHidden())
                self.assertIn('1.6.0', window.app_update_title.text())
                with patch.object(controller, 'start_worker') as start:
                    window.app_update_button.click()
                    start.assert_called_once_with(release)
                controller.progress(42)
                self.assertIn('42%', window.app_update_button.text())
                self.assertFalse(window.app_update_button.isEnabled())
                controller.failed('Offline')
                self.assertTrue(window.app_update_button.isEnabled())
                self.assertFalse(window.app_update_card.isHidden())
                controller.checked(None)
                self.assertTrue(window.app_update_card.isHidden())
            finally:
                controller.timer.stop()
                controller.health_timer.stop()
                window.air_client.stop()
                window.event_toast.stop()
                window.tick_timer.stop()
                window.air_timer.stop()
                window.overlay.hide()
                window.tray.hide()
                window.close()
                window.deleteLater()
                app.processEvents()
