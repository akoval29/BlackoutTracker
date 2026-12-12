import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from blackout_tracker.audio.player import AudioPlayer
from blackout_tracker.core.settings import normalize_settings
from blackout_tracker.ui.panels.settings_panel import SettingsPanel
from tests.test_notification_audio import FakePlayer, FakeOutput


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.player = AudioPlayer(player_factory=FakePlayer, output_factory=FakeOutput)
        self.patches = [patch(module + '.get_player', return_value=self.player) for module in
                        ('blackout_tracker.audio.player', 'blackout_tracker.alerts.audio',
                         'blackout_tracker.ui.panels.settings_panel')]
        for item in self.patches:
            item.start()
        self.panel = SettingsPanel(normalize_settings({}))
        self.panel.ensure_page(3)

    def tearDown(self):
        self.player.stop()
        self.panel.deleteLater()
        self.player.deleteLater()
        for item in self.patches:
            item.stop()

    def advance(self):
        self.player._advance_timer.stop()
        self.player._next()

    def test_repeat_click_stops_and_other_button_replaces_preview(self):
        first = self.panel.audio_previews[5]
        second = self.panel.scenario_previews['red_started']
        first.click()
        self.assertTrue(first.isChecked())
        self.assertEqual(first.text(), '■ Зупинити')
        old = self.player._active
        second.click()
        self.assertFalse(old.playing)
        self.assertFalse(first.isChecked())
        self.assertEqual(first.text(), 'Прослухати')
        self.advance()
        self.assertEqual(second.text(), '■ Зупинити')
        second.click()
        self.assertFalse(second.isChecked())
        self.assertIsNone(self.player._active)
        self.assertFalse(self.player._pending)

    def test_button_stays_active_across_intro_and_pauses_then_resets(self):
        button = self.panel.scenario_previews['red_started']
        button.click()
        while self.player._active:
            pending = bool(self.player._pending)
            self.player._finish(self.player._active)
            self.assertEqual(button.isChecked(), pending)
            self.advance()
        self.assertEqual(button.text(), 'Прослухати')

    def test_error_and_global_stop_restore_buttons(self):
        button = self.panel.intro_preview
        button.click()
        self.player._finish(self.player._active, 'Test decoding failure')
        self.assertFalse(button.isChecked())
        self.assertEqual(button.text(), 'Прослухати')
        button.click()
        self.advance()
        self.panel.audio_language_buttons['none'].click()
        self.assertFalse(button.isChecked())
        self.assertFalse(self.player._pending)

    def test_waiting_preview_does_not_claim_an_automatic_notification(self):
        self.player.enqueue([Path('automatic.mp3')], tag='automatic')
        active = self.player._active
        button = self.panel.audio_previews[10]
        button.click()
        self.assertEqual(button.text(), 'Очікує…')
        self.assertIs(self.player._active, active)
        button.click()
        self.assertTrue(active.playing)
        self.assertFalse(button.isChecked())
        self.assertFalse(self.player._pending)
