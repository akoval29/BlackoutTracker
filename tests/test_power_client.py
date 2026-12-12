import copy
import unittest
from datetime import datetime
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch
from blackout_tracker.power.client import parse_power, fetch_power
from blackout_tracker.power.schedule import KYIV_TIMEZONE
from blackout_tracker.power.regions import CATALOGUE, region_for_location, groups_for
from blackout_tracker.alerts.locations import children
from blackout_tracker.core.settings import normalize_settings


class PowerTests(unittest.TestCase):
    def setUp(self):
        now = datetime.now(KYIV_TIMEZONE)
        self.data = {'region': 'kyiv-region', 'operator': 'kyivska_oblast_oblenergo',
                     'date': str(now.date()), 'fetchedAt': now.isoformat(), 'syncedAt': now.isoformat(),
                     'stale': False, 'emergency': False,
                     'queue': {'id': '6.1', 'todaySlots': ['on'] * 24, 'tomorrowSlots': None}}

    def parse(self, data=None):
        return parse_power(data or self.data, 'kyiv-region', '6.1', 'kyivska_oblast_oblenergo')

    def test_half_hours_merge_and_null_is_unpublished(self):
        self.data['queue']['todaySlots'][0:3] = ['second-half-off', 'off', 'first-half-off']
        result = self.parse()
        self.assertEqual(result['days'][0]['intervals'], [[30, 150, 'off']])
        self.assertEqual(len(result['days']), 1)

    def test_all_on_emergency_stale_and_invalid_identity(self):
        self.assertEqual(self.parse()['days'][0]['status'], 'no-outages')
        self.data.update(emergency=True, stale=True)
        self.assertEqual(self.parse()['days'][0]['status'], 'emergency')
        self.assertTrue(self.parse()['stale'])
        for patch_data in ({'operator': 'wrong'}, {'date': '2020-01-01'}):
            with self.assertRaises(ValueError):
                self.parse(dict(self.data, **patch_data))
        self.data['queue']['todaySlots'] = ['on'] * 23
        with self.assertRaises(ValueError):
            self.parse()

    def test_missing_emergency_plan_is_distinct_from_a_published_green_day(self):
        from blackout_tracker.ui.widgets.schedule_chart import day_segments
        from blackout_tracker.power.schedule import countdown_state, emergency_widget_state, is_schedule_fresh
        now = datetime.now(KYIV_TIMEZONE)
        self.data['emergency'] = True
        self.assertEqual(day_segments(self.parse()['days'][0]), [[0, 1440, 'on']])
        self.data['queue']['todaySlots'] = None
        self.data['queue']['tomorrowSlots'] = ['off'] * 24
        missing = self.parse()
        self.assertEqual(day_segments(missing['days'][0]), [])
        self.assertIsNone(countdown_state(missing, now).target)
        self.assertEqual(emergency_widget_state(missing, now, 15)[1], 'Екстрені')
        self.data['emergency'] = False
        self.assertFalse(is_schedule_fresh(self.parse(), now))

    def test_scoped_request_has_no_api_key(self):
        with patch('blackout_tracker.power.schedule.read_json', return_value=self.data) as read:
            fetch_power('6.1', 'kyiv-region')
        query = parse_qs(urlparse(read.call_args.args[0]).query)
        self.assertEqual(set(query), {'region', 'operator', 'queue'})

    def test_region_mapping_and_queue_catalogues(self):
        self.assertEqual(len(CATALOGUE), 22)
        self.assertEqual(len({r['alertUid'] for r in CATALOGUE}), 22)
        self.assertEqual({r['uid'] for r in children() if not region_for_location(r['uid'])}, {'28', '16', '23', '29', '30'})
        self.assertEqual(region_for_location('255'), 'lutsk')
        self.assertEqual(region_for_location('31'), 'kyiv')
        self.assertEqual(region_for_location('14'), 'kyiv-region')
        self.assertEqual(len(groups_for('kyiv')), 60)
        self.assertEqual(len(groups_for('dnipro')), 18)
        self.assertIn('12', groups_for('chernivtsi'))

    def test_migration_never_reuses_queue_for_another_region(self):
        saved = normalize_settings({'region': 'kyiv', 'alert_location_uid': '255'}, '42.1')
        self.assertEqual(saved['region'], 'lutsk')
        self.assertEqual(saved['group'], '')
        self.assertEqual(normalize_settings({'region': 'kyiv'}, '42.1')['group'], '42.1')
        self.assertIsNone(normalize_settings({'alert_location_uid': '28'})['region'])
