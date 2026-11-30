import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from blackout_tracker.ui.bug_report_panel import BugReportPanel
from blackout_tracker.ui.main_window import MainWindow
from blackout_tracker.bug_report import collect_diagnostics


class BugReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_collect_preview_export_and_cancel(self):
        panel = BugReportPanel()
        panel.collector = lambda: {'test': 'діагностика'}
        try:
            panel.description.setPlainText('Не працює кнопка')
            panel.collect()
            panel.toggle_preview()
            panel.email.setText('test@example.com')
            self.assertEqual(json.loads(panel.preview.toPlainText())['email'], 'test@example.com')
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'report.json'
                with patch('blackout_tracker.ui.bug_report_panel.QFileDialog.getSaveFileName', return_value=(str(path), 'JSON')):
                    panel.save()
                report = json.loads(path.read_text(encoding='utf-8'))
                self.assertEqual(report['diagnostics'], {'test': 'діагностика'})
                self.assertEqual(report['description'], 'Не працює кнопка')
                with patch('blackout_tracker.ui.bug_report_panel.QFileDialog.getSaveFileName', return_value=('', '')):
                    panel.save()
                self.assertEqual(panel.description.toPlainText(), 'Не працює кнопка')
        finally:
            panel.deleteLater()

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
