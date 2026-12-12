import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from blackout_tracker.power.notifications import AlertState
from blackout_tracker.power.schedule import KYIV_TIMEZONE, parse_schedule_response
from blackout_tracker.core.settings import normalize_settings


class AlertTests(unittest.TestCase):
    def setUp(self):
        data = json.loads((Path(__file__).resolve().parents[1] / 'tests/fixtures/kyiv-region.json').read_text(encoding='utf-8'))
        self.schedule = parse_schedule_response(data, '6.1')
        self.now = datetime(2026, 11, 25, 10, 25, tzinfo=KYIV_TIMEZONE)
        self.schedule['checked'] = self.now.isoformat()
        self.alert = AlertState()

    def evaluate(self, now=None, always=False):
        return self.alert.evaluate(self.schedule, now or self.now, '6.1', always)

    def test_threshold_once_and_click_dismissal(self):
        self.assertEqual(self.evaluate(self.now - timedelta(seconds=1)), (False, None))
        self.assertEqual(self.evaluate(), (True, 5))
        self.assertEqual(self.evaluate(self.now + timedelta(seconds=1)), (True, None))
        self.alert.dismiss()
        self.assertEqual(self.evaluate(self.now + timedelta(seconds=2)), (False, None))
        self.assertEqual(self.evaluate(self.now + timedelta(minutes=5)), (False, None))

    def test_starting_inside_window(self):
        self.assertEqual(self.evaluate(self.now + timedelta(minutes=4)), (True, 5))

    def test_cancel_and_reschedule(self):
        self.evaluate()
        self.alert.dismiss()
        self.schedule['days'][0]['intervals'][1][0] = 629
        self.assertEqual(self.evaluate(), (True, 5))
        self.schedule['days'][0]['intervals'][1][0] = 660
        self.assertEqual(self.evaluate(), (False, None))

    def test_stale_and_emergency_do_not_alert(self):
        self.schedule['stale'] = True
        self.assertEqual(self.evaluate(), (False, None))
        self.schedule['stale'] = False
        self.schedule['days'][0]['status'] = 'emergency'
        self.assertEqual(self.evaluate(), (False, None))

    def test_possible_outage_and_restoration_do_not_alert(self):
        self.schedule['days'][0]['intervals'][1][2] = 'maybe'
        self.assertEqual(self.evaluate(), (False, None))
        self.schedule['days'][0]['intervals'][1][2] = 'off'
        self.schedule['checked'] = self.now.replace(hour=16, minute=55).isoformat()
        self.assertEqual(self.evaluate(self.now.replace(hour=16, minute=55)), (False, None))

    def test_permanent_overlay_dismiss_and_next_event(self):
        self.assertEqual(self.evaluate(self.now - timedelta(minutes=10), True), (True, None))
        self.alert.dismiss()
        self.assertEqual(self.evaluate(self.now - timedelta(minutes=9), True), (False, None))
        self.assertEqual(self.evaluate(self.now + timedelta(minutes=5), True), (True, None))

    def test_missing_preferences_get_defaults_and_bad_interval_rejected(self):
        defaults = normalize_settings({'group': '2.2'}, '2.2')
        self.assertTrue(defaults['overlay_topmost'])
        self.assertEqual(defaults['refresh_minutes'], 15)
        self.assertTrue(defaults['notify_5_minutes'])
        for interval in (0, 31, True, '5', None):
            self.assertEqual(normalize_settings({'refresh_minutes': interval})['refresh_minutes'], 15)
        self.assertEqual(normalize_settings({'refresh_minutes': 5})['refresh_minutes'], 15)

    def test_two_independent_thresholds_and_no_late_ten_minute_alert(self):
        ten = self.now - timedelta(minutes=5)
        self.assertEqual(self.alert.evaluate(self.schedule, ten, '6.1', notify_minutes=(5,10)), (False,10))
        self.assertIsNone(self.alert.evaluate(self.schedule, ten + timedelta(seconds=1), '6.1', notify_minutes=(5,10))[1])
        self.assertEqual(self.alert.evaluate(self.schedule, self.now, '6.1', notify_minutes=(5,10)), (True,5))
        self.assertIsNone(self.alert.evaluate(self.schedule, self.now, '6.1', notify_minutes=(5,10))[1])
        self.assertIsNone(AlertState().evaluate(self.schedule, self.now, '6.1', notify_minutes=(10,))[1])
        self.assertIsNone(AlertState().evaluate(self.schedule, self.now, '6.1', notify_minutes=())[1])

    def test_legacy_disabled_sound_is_preserved(self):
        self.assertFalse(normalize_settings({'sound_enabled':False})['notify_5_minutes'])
        self.assertTrue(normalize_settings({})['notify_10_minutes'])


class ScheduleSoundTests(unittest.TestCase):
    def setUp(self):
        from blackout_tracker.power.notifications import ScheduleSounds
        self.state = ScheduleSounds()
        self.now = datetime(2026, 11, 25, 10, 0, tzinfo=KYIV_TIMEZONE)
        self.schedule = {'region': 'kyiv-region', 'group': '6.1', 'stale': False,
                         'checked': self.now.isoformat(), 'days': [
                             {'date': '2026-11-25', 'status': 'scheduled',
                              'intervals': [[600, 620, 'off']]}]}

    def evaluate(self, seconds):
        return self.state.evaluate(self.schedule, self.now + timedelta(seconds=seconds))

    def test_boundaries_and_restore_warning_once(self):
        self.assertEqual(self.evaluate(-1), [])
        self.assertEqual(self.evaluate(0), ['power.scheduled_outage_start'])
        self.assertEqual(self.evaluate(1), [])
        self.assertEqual(self.evaluate(900), ['power.scheduled_restore_in_5_minutes'])
        self.assertEqual(self.evaluate(901), [])
        self.evaluate(1199)
        self.assertEqual(self.evaluate(1200), ['power.scheduled_outage_end'])
        self.assertEqual(self.evaluate(1201), [])

    def test_startup_sleep_and_schedule_edits_do_not_announce_boundaries(self):
        self.assertEqual(self.evaluate(1), [])
        self.assertEqual(self.evaluate(1201), [])
        self.evaluate(-1)
        self.schedule['days'][0]['intervals'][0][1] = 630
        self.assertEqual(self.evaluate(0), [])

    def test_unavailable_once_until_recovered_and_emergency_suppresses_timing(self):
        self.schedule['stale'] = True
        self.assertEqual(self.evaluate(0), ['power.schedule_unavailable'])
        self.assertEqual(self.evaluate(1), [])
        self.schedule['stale'] = False
        self.assertEqual(self.evaluate(2), [])
        self.schedule['days'][0]['status'] = 'emergency'
        self.assertEqual(self.evaluate(900), [])
        self.schedule['stale'] = True
        self.assertEqual(self.evaluate(901), ['power.schedule_unavailable'])

    def test_expired_schedule_needs_refresh_to_confirm_boundary(self):
        for delta, message in [(0, 'power.scheduled_outage_start'), (1200, 'power.scheduled_outage_end')]:
            self.state = type(self.state)()
            self.schedule.update(provider='firebase-power',
                                 checked=(self.now + timedelta(seconds=delta - 901)).isoformat())
            self.evaluate(delta - 1)
            self.assertEqual(self.evaluate(delta), [])
            self.schedule['checked'] = (self.now + timedelta(seconds=delta + 2)).isoformat()
            self.assertEqual(self.evaluate(delta + 2), [message])
            self.assertEqual(self.evaluate(delta + 3), [])

    def test_tomorrow_publication_does_not_cancel_confirmed_transition(self):
        for delta, message in [(0, 'power.scheduled_outage_start'), (1200, 'power.scheduled_outage_end')]:
            self.state = type(self.state)()
            self.schedule['days'] = self.schedule['days'][:1]
            self.schedule.update(provider='firebase-power',
                                 checked=(self.now + timedelta(seconds=delta - 901)).isoformat())
            self.evaluate(delta - 1)
            self.assertEqual(self.evaluate(delta), [])
            self.schedule['checked'] = (self.now + timedelta(seconds=delta + 2)).isoformat()
            self.schedule['days'].append(dict(date='2026-11-26', status='no-outages', intervals=[]))
            self.assertEqual(self.evaluate(delta + 2), [message])
            self.assertEqual(self.evaluate(delta + 3), [])

    def test_midnight_start_survives_date_rollover(self):
        self.now = self.now.replace(hour=23, minute=59, second=59)
        self.schedule['checked'] = self.now.isoformat()
        self.schedule['days'].append(dict(date='2026-11-26', status='scheduled', intervals=[[0, 60, 'off']]))
        self.evaluate(0)
        self.schedule['days'].pop(0)
        self.assertEqual(self.evaluate(1), ['power.scheduled_outage_start'])

    def test_missing_or_changed_confirmation_does_not_replay(self):
        self.schedule.update(provider='firebase-power', checked=(self.now - timedelta(seconds=901)).isoformat())
        self.evaluate(-1)
        self.assertEqual(self.evaluate(0), [])
        self.assertEqual(self.evaluate(31), ['power.schedule_unavailable'])
        self.schedule['checked'] = self.now.isoformat()
        self.assertEqual(self.evaluate(32), [])

    def test_confirmation_after_grace_without_intermediate_tick(self):
        self.schedule.update(provider='firebase-power', checked=(self.now - timedelta(seconds=901)).isoformat())
        self.evaluate(-1)
        self.evaluate(0)
        self.schedule['checked'] = self.now.isoformat()
        self.assertEqual(self.evaluate(32), [])

    def test_midnight_end_requires_confirmation_after_date_rollover(self):
        for continued in (False, True):
            self.state = type(self.state)()
            self.now = self.now.replace(hour=23, minute=59, second=59)
            self.schedule['checked'] = self.now.isoformat()
            self.schedule['days'] = [
                dict(date='2026-11-25', status='scheduled', intervals=[[1380, 1440, 'off']]),
                dict(date='2026-11-26', status='no-outages', intervals=[])]
            self.evaluate(0)
            self.schedule['days'].pop(0)
            if continued:
                self.schedule['days'][0].update(status='scheduled', intervals=[[0, 60, 'off']])
            self.assertEqual(self.evaluate(1), [] if continued else ['power.scheduled_outage_end'])

    def test_midnight_continuation_is_not_restoration(self):
        self.now = self.now.replace(hour=23, minute=59, second=59)
        self.schedule['checked'] = self.now.isoformat()
        self.schedule['days'][0]['intervals'] = [[1380, 1440, 'off']]
        self.schedule['days'].append({'date': '2026-11-26', 'status': 'scheduled',
                                      'intervals': [[0, 60, 'off']]})
        self.assertEqual(self.evaluate(0), [])
        self.assertEqual(self.evaluate(1), [])

    def test_unknown_next_day_and_possible_outage_do_not_claim_restoration(self):
        self.schedule['days'][0]['intervals'][0][2] = 'maybe'
        self.assertEqual(self.evaluate(-1), [])
        self.assertEqual(self.evaluate(0), [])
        self.assertEqual(self.evaluate(900), [])
        self.now = self.now.replace(hour=23, minute=59)
        self.schedule['checked'] = self.now.isoformat()
        self.schedule['days'][0]['intervals'] = [[1380, 1440, 'off']]
        self.assertEqual(self.evaluate(0), [])
        self.assertEqual(self.evaluate(60), ['power.schedule_unavailable'])


class SoundIntegrationTests(unittest.TestCase):
    def test_master_language_and_individual_switch_gate_playback(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from blackout_tracker.ui.main_window import MainWindow
        window = SimpleNamespace(preferences=normalize_settings({'notify_schedule_changed': False}))
        with patch('blackout_tracker.ui.main_window.play_message') as play:
            MainWindow.play_notification(window, 'power.schedule_changed')
            play.assert_not_called()
            window.preferences['notify_schedule_changed'] = True
            MainWindow.play_notification(window, 'power.schedule_changed')
            play.assert_called_once_with('power.schedule_changed', 'ua', enabled_fragments=window.preferences['audio_fragments'])
            play.reset_mock()
            window.preferences['audio_language'] = 'none'
            MainWindow.play_notification(window, 'power.schedule_changed')
            play.assert_not_called()

    def test_update_audio_once_per_version(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from blackout_tracker.controllers.update_controller import UpdateController
        controller = SimpleNamespace(announced_versions=set(), window=Mock(), panel=Mock(), action=Mock(),
                                     update_service_health=Mock())
        release = SimpleNamespace(version='2.0.0', notes='Changes')
        UpdateController.checked(controller, release)
        UpdateController.checked(controller, release)
        controller.window.play_notification.assert_called_once_with('app.update_available')
