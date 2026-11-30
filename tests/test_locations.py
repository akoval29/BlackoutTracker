import os
import unittest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from blackout_tracker.locations import LOCATIONS, children, location_path
from blackout_tracker.settings import normalize_settings
from blackout_tracker.ui.settings_panel import SettingsPanel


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

    def test_location_roundtrip_and_power_selection_are_independent(self):
        app = QApplication.instance() or QApplication([])
        preferences = normalize_settings({'alert_location_uid': '255', 'region': 'kyiv'}, '42.1')
        panel = SettingsPanel(preferences)
        try:
            self.assertEqual(panel.selected_location(), '255')
            selector = panel.location_selectors[0]
            selector.setCurrentIndex(selector.findData('31'))
            self.assertEqual(panel.selected_location(), '31')
            self.assertEqual(panel.values()['group'], '42.1')
            self.assertEqual(panel.values()['region'], 'kyiv')
            self.assertFalse(panel.location_selectors[1].isEnabled())
            panel.region_selector.setCurrentIndex(panel.region_selector.findData('odesa'))
            self.assertEqual(panel.selected_location(), '31')
            saved = normalize_settings(panel.values(), panel.values()['group'])
            panel.load(saved)
            self.assertEqual(panel.selected_location(), '31')
            self.assertIsNone(normalize_settings({'alert_location_uid': 'invalid'})['alert_location_uid'])
            self.assertIsNone(normalize_settings({})['alert_location_uid'])
        finally:
            panel.deleteLater()
