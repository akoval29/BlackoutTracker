import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from blackout_tracker.core.settings import normalize_settings
from blackout_tracker.ui.panels.settings_panel import SettingsPanel


class LazySettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_unopened_pages_round_trip_and_reuse_controls(self):
        prefs = normalize_settings(dict(audio_language='de', overlay_scale=145, toast_topmost=False))
        panel = SettingsPanel(prefs)
        self.addCleanup(panel.deleteLater)
        self.assertFalse(panel.section_cards)
        panel.auto_updates.setChecked(False)
        for key in ('audio_language', 'overlay_scale', 'toast_topmost'):
            self.assertEqual(panel.values()[key], prefs[key])
        panel.tabs.setCurrentIndex(3)
        self.assertEqual(set(panel.section_cards), {3})
        intro = panel.audio_intro
        panel.tabs.setCurrentIndex(1)
        panel.tabs.setCurrentIndex(3)
        self.assertIs(panel.audio_intro, intro)
        self.assertFalse(panel.values()['check_updates'])
        self.assertEqual(panel.selected_audio_language(), 'de')

    def test_deferred_update_controls_keep_background_results(self):
        panel = SettingsPanel(normalize_settings({}))
        self.addCleanup(panel.deleteLater)
        panel.set_last_update('schedule', '2026-12-12T09:00:00+02:00')
        panel.update_status.setText('ready')
        panel.update_notes.setText('notes')
        panel.update_notes.show()
        self.assertFalse(panel.update_notes.isVisible())
        panel.tabs.setCurrentIndex(4)
        panel.show()
        self.addCleanup(panel.close)
        self.assertIn('12.12.2026', panel.schedule_last_update.text())
        self.assertEqual(panel.update_status.text(), 'ready')
        self.assertTrue(panel.update_notes.isVisible())
