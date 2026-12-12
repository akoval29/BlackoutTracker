import json
import unittest
from pathlib import Path
from unittest.mock import patch
import blackout_tracker.power.schedule as core
from blackout_tracker.core.settings import normalize_settings


class SourceTests(unittest.TestCase):
    def test_fallback_and_no_provider_in_warning(self):
        raw = json.loads((Path(__file__).resolve().parents[1] / 'tests/fixtures/kyiv-region.json').read_text(encoding='utf-8'))
        with patch('blackout_tracker.power.schedule.is_schedule_fresh', return_value=True), patch('blackout_tracker.power.schedule.datetime') as dt, patch('blackout_tracker.power.schedule.read_json', side_effect=[OSError('primary unavailable'), raw]) as read:
            from datetime import datetime
            dt.now.return_value = datetime(2026,11,25,tzinfo=core.KYIV_TIMEZONE)
            dt.fromtimestamp = datetime.fromtimestamp
            dt.strptime = datetime.strptime
            dt.fromisoformat = datetime.fromisoformat
            result = core.fetch_reserve_schedule('6.1')
            self.assertEqual([call.args[0] for call in read.call_args_list], [core.MONITOR_COMMITS, core.SCHEDULE_URL])
            self.assertEqual(result['warning'], '')

    def test_both_sources_fail_without_leaking_url(self):
        with patch('blackout_tracker.power.schedule.read_json', side_effect=OSError('https://example.invalid')) as read:
            with self.assertRaises(ValueError) as error:
                core.fetch_reserve_schedule('6.1')
            self.assertNotIn('https', str(error.exception))
            self.assertEqual(read.call_count, 2)

    def test_notification_options_validate_booleans(self):
        values = normalize_settings({'notify_5_minutes': False, 'notify_10_minutes': True})
        self.assertFalse(values['notify_5_minutes'])
        self.assertTrue(values['notify_10_minutes'])
        values = normalize_settings({'notify_5_minutes': 'no', 'notify_10_minutes': 1})
        self.assertTrue(values['notify_5_minutes'])
        self.assertTrue(values['notify_10_minutes'])
