import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from blackout_tracker.ui.panels.bug_report_panel import BugReportPanel
from blackout_tracker.ui.main_window import MainWindow
from blackout_tracker.services.bug_report import collect_diagnostics
from blackout_tracker.services.bug_report_client import validate_report


class BugReportTests(unittest.TestCase):
    def test_send_without_optional_fields_and_retry(self):
        panel = BugReportPanel()
        try:
            with patch.object(panel.client, 'send') as send:
                panel.send()
                send.assert_not_called()
                panel.description.setPlainText('Тест проблеми')
                panel.send()
                payload = send.call_args.args[0]
                self.assertIsNone(payload['email'])
                self.assertIsNone(payload['diagnostics'])
                self.assertFalse(panel.send_button.isEnabled())
                panel.sent(False, 'Network failure')
                self.assertEqual(panel.description.toPlainText(), 'Тест проблеми')
                panel.send()
                self.assertEqual(send.call_args.args[0], payload)
                panel.sent(True, payload['report_id'])
                self.assertEqual(panel.description.toPlainText(), '')
                self.assertNotEqual(panel.report_id, payload['report_id'])
        finally:
            panel.deleteLater()

    def test_email_validation_and_remove_diagnostics(self):
        panel = BugReportPanel()
        try:
            panel.description.setPlainText('Проблема')
            panel.email.setText('invalid')
            self.assertIsNotNone(validate_report(panel.report()))
            panel.email.clear()
            self.assertIsNone(validate_report(panel.report()))
            panel.collector = lambda: {'test': True}
            panel.collect()
            panel.remove_diagnostics()
            self.assertIsNone(panel.report()['diagnostics'])
        finally:
            panel.deleteLater()

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_runtime_diagnostics_exclude_personal_settings(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'):
            window = MainWindow(Path(directory), '6.1')
            try:
                window.preferences['secret_token'] = 'DO_NOT_EXPORT'
                data = collect_diagnostics(window)
                text = json.dumps(data)
                self.assertNotIn('DO_NOT_EXPORT', text)
                self.assertNotIn(directory, text)
                self.assertNotIn('alert_location_uid', data['settings'])
                self.assertIn('qt_flags', data['main_window'])
                self.assertTrue(data['screens'])
                self.assertIsNone(data['taskbar']['button_creation_confirmed'])
            finally:
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()
