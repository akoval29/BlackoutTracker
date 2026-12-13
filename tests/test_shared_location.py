import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import patch
from blackout_tracker.platform_windows import autostart
from PySide6.QtWidgets import QApplication, QComboBox, QToolButton
from blackout_tracker.ui.components.toggle_switch import ToggleSwitch
from blackout_tracker.ui.setup_dialog import SetupDialog
from blackout_tracker.ui.panels.settings_panel import SettingsPanel
from blackout_tracker.core.settings import normalize_settings


class SharedLocationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_location_and_queue_must_be_chosen_explicitly(self):
        setup = SetupDialog()
        self.addCleanup(setup.deleteLater)
        self.assertFalse(setup.next_button.isEnabled())
        setup.accept()
        self.assertEqual(setup.pages.currentIndex(), 0)
        setup.region_selector.setCurrentIndex(setup.region_selector.findData('31'))
        self.assertFalse(setup.queue_selector.currentData())
        self.assertFalse(setup.next_button.isEnabled())
        setup.queue_selector.setCurrentText('2.1')
        self.assertTrue(setup.next_button.isEnabled())
        setup.region_selector.setCurrentIndex(setup.region_selector.findData('18'))
        self.assertFalse(setup.next_button.isEnabled())
        setup.back_button.click()
        self.assertEqual(setup.result(), setup.DialogCode.Rejected)

    def test_finish_without_edits_keeps_defaults_without_coverage(self):
        setup = SetupDialog()
        self.addCleanup(setup.deleteLater)
        setup.region_selector.setCurrentIndex(setup.region_selector.findData('28'))
        setup.next_button.click()
        setup.next_button.click()
        self.assertEqual(setup.result(), setup.DialogCode.Accepted)
        prefs = setup.values()
        self.assertEqual(prefs['alert_location_uid'], '28')
        self.assertIsNone(prefs['region'])
        self.assertEqual(prefs['group'], '')
        self.assertTrue(prefs['overlay_enabled'] and prefs['overlay_air_indicator'])
        self.assertTrue(prefs['toasts_enabled'])
        self.assertEqual(prefs['audio_language'], 'ua')
        self.assertEqual(prefs['audio_volume'], 100)

    def test_wizard_back_keeps_values_and_finished_preferences_roundtrip(self):
        import tempfile
        from pathlib import Path
        from blackout_tracker.core.json_storage import save_json_atomic
        from blackout_tracker.core.settings import load_settings
        setup = SetupDialog()
        self.addCleanup(setup.deleteLater)
        setup.region_selector.setCurrentIndex(setup.region_selector.findData('31'))
        setup.queue_selector.setCurrentText('2.1')
        setup.next_button.click()
        self.assertEqual(setup.pages.count(), 2)
        page = setup.pages.currentWidget()
        self.assertEqual(len(page.findChildren(ToggleSwitch)), 4)
        next(button for button in page.findChildren(QToolButton)
             if button.text() == setup.toasts.accessibleName()).click()
        self.assertFalse(setup.toasts.isChecked())
        setup.sound.click()
        setup.enabled.click()
        setup.back_button.click()
        self.assertEqual(setup.queue_selector.currentData(), '2.1')
        setup.next_button.click()
        self.assertFalse(setup.enabled.isChecked())
        setup.next_button.click()
        self.assertEqual(setup.result(), setup.DialogCode.Accepted)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            save_json_atomic(path, setup.values())
            prefs = load_settings(path, '2.1')
        for key, value in dict(group='2.1', audio_language='none', toasts_enabled=False,
                               overlay_enabled=False).items():
            self.assertEqual(prefs[key], value, key)

    def test_setup_autostart_only_writes_changed_choice_on_apply(self):
        for initial, desired in ((False, True), (False, False), (True, True), (True, False)):
            with patch.object(autostart, 'winreg', object()), patch.object(autostart, 'is_enabled', return_value=initial), \
                    patch.object(autostart, 'set_enabled') as write:
                setup = SetupDialog()
                self.addCleanup(setup.deleteLater)
                for switch in (setup.toasts, setup.sound, setup.enabled, setup.autostart):
                    self.assertTrue(switch.isChecked())
                if not desired:
                    setup.autostart.click()
                write.assert_not_called()
                setup.apply_autostart()
                if desired != initial:
                    write.assert_called_once_with(desired)
                else:
                    write.assert_not_called()

    def test_first_run_selection_roundtrips_into_settings(self):
        setup = SetupDialog()
        panel = None
        try:
            for selector, uid in zip(setup.location_selectors, ('8', '38', '255')):
                selector.setCurrentIndex(selector.findData(uid))
            setup.queue_selector.setCurrentText('2.1')
            self.assertEqual(setup.selected_location(), '255')
            self.assertEqual(setup.selected_region(), 'lutsk')
            values = {'alert_location_uid': setup.selected_location(), 'region': setup.selected_region(),
                      'operator': setup.operator_selector.currentData(), 'group': setup.queue_selector.currentData()}
            panel = SettingsPanel(normalize_settings(values, values['group']))
            panel.ensure_page(0)
            self.assertEqual(panel.selected_location(), '255')
            self.assertEqual(panel.values()['group'], '2.1')
            self.assertEqual(panel.values()['region'], 'lutsk')
            self.assertIs(panel.region_selector, panel.location_selectors[0])
            self.assertEqual(len(setup.findChildren(QComboBox)), 5)
            for left, right in zip(setup.location_selectors, panel.location_selectors):
                self.assertEqual([left.itemData(i) for i in range(left.count())],
                                 [right.itemData(i) for i in range(right.count())])
            setup.location_selectors[2].setCurrentIndex(0)
            self.assertEqual(setup.selected_location(), '38')
            self.assertEqual(setup.queue_selector.currentData(), '2.1')
            setup.region_selector.setCurrentIndex(setup.region_selector.findData('31'))
            self.assertEqual(setup.selected_location(), '31')
            self.assertEqual(setup.queue_selector.currentData(), '')
            self.assertFalse(setup.location_selectors[1].isEnabled())
        finally:
            setup.deleteLater()
            if panel:
                panel.deleteLater()

    def test_unsupported_power_region_keeps_alert_location(self):
        setup = SetupDialog()
        try:
            setup.region_selector.setCurrentIndex(setup.region_selector.findData('28'))
            self.assertEqual(setup.selected_location(), '28')
            self.assertIsNone(setup.selected_region())
            self.assertFalse(setup.queue_selector.isEnabled())
            self.assertFalse(setup.operator_selector.isEnabled())
            self.assertFalse(setup.coverage_note.isHidden())
        finally:
            setup.deleteLater()
