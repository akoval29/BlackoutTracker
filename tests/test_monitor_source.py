import copy
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from blackout_tracker import power_schedule as core


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 4, 5, tzinfo=core.KYIV_TIMEZONE)
        self.published = (self.now - timedelta(hours=2)).isoformat()
        slots = {core.format_time(m): 1 for m in range(0, 1440, 30)}
        slots.update({'04:00': 2, '04:30': 2, '05:00': 2})
        self.raw = {'date_today': '2099-01-01', 'regions': [{
            'cpu': 'kiivska-oblast', 'emergency': False,
            'schedule': {'6.1': {'2026-12-04': slots}}}]}

    def parse(self, raw=None, published=None):
        return core.parse_monitor_response(raw or self.raw, '6.1', 'kyiv-region',
                                           published or self.published, self.now)

    def test_actual_dates_and_merged_intervals(self):
        result = self.parse()
        self.assertEqual(result['days'], [{'date': '2026-12-04', 'status': 'scheduled',
                                          'intervals': [[240, 330, 'off']]}])
        self.assertEqual(result['updated'], self.published)
        self.assertTrue(core.is_schedule_fresh(result, self.now))
        self.assertFalse(core.is_schedule_fresh(result, self.now + timedelta(hours=5)))

    def test_invalid_and_missing_slots_rejected(self):
        for value in (0, 3, True, '2', None):
            raw = copy.deepcopy(self.raw)
            raw['regions'][0]['schedule']['6.1']['2026-12-04']['00:00'] = value
            with self.assertRaises(ValueError):
                self.parse(raw)
        del self.raw['regions'][0]['schedule']['6.1']['2026-12-04']['00:00']
        with self.assertRaises(ValueError):
            self.parse()

    def test_old_snapshot_and_old_day_rejected(self):
        with self.assertRaises(ValueError):
            self.parse(published=(self.now - timedelta(hours=7)).isoformat())
        dates = self.raw['regions'][0]['schedule']['6.1']
        dates['2026-12-03'] = dates.pop('2026-12-04')
        with self.assertRaises(ValueError):
            self.parse()

    def test_all_on_is_not_assumed_published(self):
        slots = self.raw['regions'][0]['schedule']['6.1']['2026-12-04']
        slots.update({key: 1 for key in slots})
        with self.assertRaises(ValueError):
            self.parse()

    def test_emergency_preserved(self):
        self.raw['regions'][0]['emergency'] = True
        self.assertEqual(self.parse()['days'][0]['status'], 'emergency')

    def test_primary_success_never_reads_fallback(self):
        commit = {'sha': 'a' * 40, 'commit': {'committer': {'date': self.published}}}
        with patch.object(core, 'read_json', side_effect=[[commit], self.raw]) as read, patch.object(core, 'datetime', wraps=datetime) as dt:
            dt.now.return_value = self.now
            result = core.fetch_reserve_schedule('6.1')
        self.assertEqual(result['provider'], 'ua-monitor')
        self.assertEqual(read.call_count, 2)
        self.assertIn('/' + 'a' * 40 + '/', read.call_args.args[0])

    def test_rejected_primary_uses_fallback(self):
        with patch.object(core, 'fetch_monitor', side_effect=ValueError('stale')), patch.object(core, 'read_json') as read, patch.object(core, 'parse_schedule_response', return_value=self.parse()):
            with patch.object(core, 'datetime', wraps=datetime) as dt:
                dt.now.return_value = self.now
                self.assertEqual(core.fetch_reserve_schedule('6.1')['group'], '6.1')
        read.assert_called_once_with(core.SCHEDULE_URL)
