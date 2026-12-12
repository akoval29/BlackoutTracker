import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from blackout_tracker.ui.main_window import MainWindow
from blackout_tracker.ui.panels.settings_panel import SettingsPanel
from blackout_tracker.ui.setup_dialog import SetupDialog
from blackout_tracker.power.schedule import parse_schedule_response, fetch_reserve_schedule
from blackout_tracker.core.settings import normalize_settings, load_settings
from blackout_tracker.power.regions import REGIONS, DEFAULT_REGION, groups_for


class RegionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.raw = json.loads((Path(__file__).parent / 'fixtures/kyiv-region.json').read_text(encoding='utf-8'))

    def test_urls_and_region_identity(self):
        for region in ('kyiv-region', 'kyiv', 'odesa', 'dnipro'):
            raw = copy.deepcopy(self.raw)
            raw['regionId'] = region
            with patch('blackout_tracker.power.schedule.read_json', return_value=raw) as read, patch('blackout_tracker.power.schedule.is_schedule_fresh', return_value=True):
                # Fetch may reject the fixture date; URL and normalization remain verifiable.
                try:
                    fetch_reserve_schedule('6.1', region)
                except ValueError:
                    pass
                self.assertTrue(read.call_args.args[0].endswith('/' + region + '.json'))
            self.assertEqual(parse_schedule_response(raw, '6.1', region)['region'], region)
        with self.assertRaises(ValueError):
            parse_schedule_response(self.raw, '6.1', 'odesa')

    def test_emergency_notice_not_general_advice(self):
        self.assertFalse(parse_schedule_response(self.raw, '6.1')['warning'])
        raw = copy.deepcopy(self.raw)
        raw['attention'] = {'text': 'Впровадженні екстрені відключення світла. Графіки тут не працюють.'}
        result = parse_schedule_response(raw, '6.1')
        self.assertTrue(result['warning'])
        self.assertIn('emergency', [day['status'] for day in result['days']])

    def test_legacy_settings_and_group_catalog(self):
        self.assertEqual(normalize_settings({})['region'], DEFAULT_REGION)
        self.assertEqual(len(groups_for('kyiv')), 60)
        self.assertEqual(normalize_settings({'region': 'kyiv'}, '60.1')['group'], '60.1')
        self.assertEqual(normalize_settings({'region': 'odesa'}, '60.1')['group'], '')
        self.assertEqual(normalize_settings({'region': '../bad'})['region'], DEFAULT_REGION)

    def test_live_change_cache_isolation_and_late_response(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'):
            folder = Path(directory)
            window = MainWindow(folder, '6.1')
            try:
                kyiv = dict(parse_schedule_response(self.raw, '6.1'), provider='firebase-power', operator=window.preferences['operator'])
                window.received(kyiv)
                self.assertTrue((folder / window.power_cache_name()).exists())
                window.settings_panel.ensure_page(0)
                root = window.settings_panel.location_selectors[0]
                root.setCurrentIndex(root.findData('18'))
                window.settings_panel.queue_selector.setCurrentText('6.1')
                self.assertEqual(window.region, 'odesa')
                self.assertIsNone(window.schedule)
                window.received(kyiv)
                self.assertIsNone(window.schedule)
                self.assertIn('Одеська', window.subtitle.text())
                raw = copy.deepcopy(self.raw)
                raw['regionId'] = 'odesa'
                window.received(dict(parse_schedule_response(raw, '6.1', 'odesa'), provider='firebase-power', operator=window.preferences['operator']))
                self.assertTrue((folder / window.power_cache_name()).exists())
                self.assertEqual(load_settings(folder / 'settings.json', '6.1')['region'], 'odesa')
                root.setCurrentIndex(root.findData('31'))
                self.assertEqual(window.settings_panel.queue_selector.count(), 61)
                window.settings_panel.queue_selector.setCurrentText('60.1')
                root.setCurrentIndex(root.findData('14'))
                self.assertEqual(window.group, '')
                self.assertEqual(window.settings_panel.queue_selector.count(), 13)
            finally:
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()

    def test_first_run_region_updates_groups(self):
        setup = SetupDialog('6.1')
        setup.region_selector.setCurrentIndex(setup.region_selector.findData('31'))
        self.assertEqual(setup.queue_selector.count(), 61)
        setup.queue_selector.setCurrentText('60.1')
        setup.region_selector.setCurrentIndex(setup.region_selector.findData('18'))
        self.assertEqual(setup.queue_selector.currentData(), '')
        setup.deleteLater()
