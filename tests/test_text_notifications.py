import unittest
from blackout_tracker.services.text_notifications import ThreatChanges, message_toast
from blackout_tracker.core.settings import normalize_toasts, TOAST_TYPES
from blackout_tracker.services.toast_queue import EventToast


class TextNotificationTests(unittest.TestCase):
    def test_alert_fetch_failure_names_the_missing_data(self):
        event = message_toast('data.alerts_unavailable', 'Громада')[0]
        self.assertEqual(event['toast_kind'], 'alert_data_lost')
        self.assertIn('повітряні тривоги', event['title'])
        self.assertIn('не означає відбій', event['description'])
        self.assertNotIn('інтернет', str(event).lower())

    def test_threat_changes_ignore_baseline_deduplicate_and_reset(self):
        monitor = ThreatChanges()
        initial = {'status': 'active', 'level': 'yellow', 'threats': ['drones']}
        self.assertEqual(monitor.evaluate(initial, '255'), [])
        changed = dict(initial, level='red', threats=['drones', 'cruise_missiles'])
        events = monitor.evaluate(changed, '255')
        self.assertEqual([e['toast_kind'] for e in events], ['alert_level', 'alert_threats'])
        self.assertEqual(monitor.evaluate(changed, '255'), [])
        self.assertEqual(monitor.evaluate({'status': 'stale'}, '255'), [])
        self.assertEqual(monitor.evaluate(changed, '255'), [])
        self.assertEqual(monitor.evaluate(initial, '31'), [])
        monitor.evaluate({'status': 'clear'}, '31')
        self.assertEqual(monitor.evaluate(changed, '31'), [])

    def test_resumption_has_its_own_preference(self):
        event = {'title': 'Повернення до планового графіка',
                 'before': {'status': 'emergency'}, 'after': {'status': 'scheduled'}}
        self.assertEqual(EventToast.event_kind(event), 'schedule_resumed')
        config = normalize_toasts({'schedule_resumed': {'enabled': False, 'seconds': 12}})
        self.assertFalse(config['schedule_resumed']['enabled'])
        self.assertTrue(config['emergency']['enabled'])
        self.assertEqual(set(config), set(TOAST_TYPES))

    def test_message_mapping_does_not_turn_other_sounds_into_toasts(self):
        self.assertEqual(message_toast('power.schedule_unavailable'), [])
        event = message_toast('data.alerts_outdated', 'Громада')[0]
        self.assertEqual(event['toast_kind'], 'alert_data_lost')
        self.assertIn('не означає відбій', event['description'])
        self.assertIn('Громада', event['description'])
