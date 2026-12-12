import os
import unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from blackout_tracker.alerts.locations import LOCATIONS, children, location_path
from blackout_tracker.core.settings import normalize_settings
from blackout_tracker.ui.panels.settings_panel import SettingsPanel


class LocationTests(unittest.TestCase):
    def test_catalog_has_valid_hierarchy(self):
        self.assertEqual(len(children()), 27)
        for uid, row in LOCATIONS.items():
            path = location_path(uid)
            self.assertLessEqual(len(path), 3)
            if row['type'] == 'hromada':
                self.assertEqual([LOCATIONS[x]['type'] for x in path], ['oblast', 'raion', 'hromada'])
        self.assertEqual({r['uid'] for r in children('8')}, {'38', '39', '40', '41'})
        self.assertEqual(location_path('255'), ['8', '38', '255'])
        self.assertEqual(children('31'), [])
        self.assertEqual(children('29'), [])

    def test_location_roundtrip_drives_power_and_clears_queue(self):
        app = QApplication.instance() or QApplication([])
        preferences = normalize_settings({'alert_location_uid': '255', 'region': 'kyiv'}, '42.1')
        panel = SettingsPanel(preferences)
        panel.ensure_page(0)
        try:
            self.assertEqual(panel.selected_location(), '255')
            self.assertEqual(panel.values()['region'], 'lutsk')
            selector = panel.location_selectors[0]
            selector.setCurrentIndex(selector.findData('31'))
            self.assertEqual(panel.selected_location(), '31')
            self.assertEqual(panel.values()['group'], '')
            self.assertEqual(panel.values()['region'], 'kyiv')
            self.assertFalse(panel.location_selectors[1].isEnabled())
            panel.queue_selector.setCurrentText('42.1')
            saved = normalize_settings(panel.values(), panel.values()['group'])
            panel.load(saved)
            self.assertEqual(panel.values()['group'], '42.1')
            panel.operator_selector.setCurrentIndex(1)
            self.assertEqual(panel.values()['group'], '')
            selector.setCurrentIndex(selector.findData('28'))
            self.assertIsNone(panel.values()['region'])
            self.assertFalse(panel.queue_selector.isEnabled())
        finally:
            panel.deleteLater()
