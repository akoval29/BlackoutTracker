import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from PySide6.QtWidgets import QApplication, QComboBox
from blackout_tracker.ui.setup_dialog import SetupDialog
from blackout_tracker.ui.panels.settings_panel import SettingsPanel
from blackout_tracker.core.settings import normalize_settings


class SharedLocationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_first_run_selection_roundtrips_into_settings(self):
        setup = SetupDialog('6.1')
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
        setup = SetupDialog('6.1')
        try:
            setup.region_selector.setCurrentIndex(setup.region_selector.findData('28'))
            self.assertEqual(setup.selected_location(), '28')
            self.assertIsNone(setup.selected_region())
            self.assertFalse(setup.queue_selector.isEnabled())
            self.assertFalse(setup.operator_selector.isEnabled())
            self.assertFalse(setup.coverage_note.isHidden())
        finally:
            setup.deleteLater()
