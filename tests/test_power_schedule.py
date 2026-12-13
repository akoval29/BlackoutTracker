import copy
import json
import unittest
from datetime import datetime
from pathlib import Path
from blackout_tracker.power.schedule import KYIV_TIMEZONE, parse_schedule_response, get_schedule_state, is_schedule_fresh, widget_color

ROOT = Path(__file__).resolve().parents[1]


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads((ROOT / 'tests/fixtures/kyiv-region.json').read_text(encoding='utf-8'))
        self.schedule = parse_schedule_response(self.raw, '6.1')

    def at(self, day, hour, minute=0):
        return datetime(2026, 11, day, hour, minute, tzinfo=KYIV_TIMEZONE)

    def test_widget_hint_direction_and_day(self):
        from blackout_tracker.power.schedule import countdown_state, widget_schedule_hint
        for now, action, when in [(self.at(26, 6), 'світло вимкнуть', 'сьогодні о 07:00'),
                                  (self.at(26, 8), 'світло увімкнуть', 'сьогодні о 11:30'),
                                  (self.at(25, 23), 'світло увімкнуть', 'завтра о 00:00')]:
            self.schedule.update(checked=now.isoformat(), stale=False)
            hint = widget_schedule_hint(countdown_state(self.schedule, now), now)
            self.assertIn(action, hint)
            self.assertIn(when, hint)
            self.assertNotIn('Графік міг змінитися', hint)

    def test_widget_hint_emergency_and_unknown_time(self):
        from blackout_tracker.power.schedule import countdown_state, widget_schedule_hint
        now = self.at(26, 8)
        day = self.schedule['days'][1]
        day['status'] = 'emergency'
        self.schedule.update(checked=now.isoformat(), stale=True)
        hint = widget_schedule_hint(countdown_state(self.schedule, now), now)
        self.assertIn('Час може змінитися', hint)
        self.assertIn('Дані застаріли', hint)
        self.assertIn('11:30', hint)
        day['plan_available'] = False
        hint = widget_schedule_hint(countdown_state(self.schedule, now), now)
        self.assertIn('Точний час невідомий', hint)
        self.assertNotIn('11:30', hint)
        self.assertIn('Графіка поки немає', widget_schedule_hint(countdown_state(None, now), now))

    def test_half_hour_intervals(self):
        self.assertEqual(self.schedule['days'][1]['intervals'], [[420, 690, 'off'], [1020, 1260, 'off']])

    def test_widget_colors_switch_only_at_outage_boundaries(self):
        for hour, minute in ((5, 0), (6, 30), (6, 59), (11, 30)):
            self.assertEqual(widget_color(self.schedule, self.at(26, hour, minute)), '#5ee0af')
        for hour, minute in ((7, 0), (9, 0), (11, 29)):
            self.assertEqual(widget_color(self.schedule, self.at(26, hour, minute)), '#f87171')

    def test_boundaries(self):
        self.assertIn('відключення', get_schedule_state(self.schedule, self.at(25, 10, 29))[0])
        self.assertEqual(get_schedule_state(self.schedule, self.at(25, 10, 30))[1], self.at(25, 17))
        self.assertEqual(get_schedule_state(self.schedule, self.at(25, 17))[1], self.at(25, 21))
        self.assertEqual(get_schedule_state(self.schedule, self.at(25, 23))[1], self.at(26, 0))

    def test_midnight_continuity(self):
        self.schedule['days'][1]['intervals'].insert(0, [0, 60, 'off'])
        self.assertEqual(get_schedule_state(self.schedule, self.at(25, 23))[1], self.at(26, 1))

    def test_unknown_tomorrow_does_not_promise_restoration(self):
        self.schedule['days'] = self.schedule['days'][:1]
        self.assertIsNone(get_schedule_state(self.schedule, self.at(25, 23))[1])

    def test_emergency(self):
        self.schedule['days'][0]['status'] = 'emergency'
        self.assertIsNone(get_schedule_state(self.schedule, self.at(25, 12))[1])
        for hour in (10, 12, 18):
            self.assertEqual(widget_color(self.schedule, self.at(25, hour)), '#f6ad55')
        self.assertIn('орієнтовний', get_schedule_state(self.schedule, self.at(25, 12))[0])

    def test_emergency_notice_uses_six_seconds_and_plan_color_without_mutating_plan(self):
        from blackout_tracker.power.schedule import emergency_widget_state
        self.schedule['days'][1]['status'] = 'emergency'
        original = copy.deepcopy(self.schedule)
        now = self.at(26, 8)
        for elapsed in (0, 5.99, 30, 35.99):
            self.assertEqual(emergency_widget_state(self.schedule, now, elapsed)[1:], ('Екстрені', '#f87171'))
        for elapsed in (6, 15, 29.99, 36):
            label, text, color = emergency_widget_state(self.schedule, now, elapsed)
            self.assertIn('Орієнтовно', label)
            self.assertEqual(text, '≈ 03:30:00')
            self.assertEqual(color, '#f87171')
        self.assertEqual(self.schedule, original)
        self.assertIsNone(get_schedule_state(self.schedule, now)[1])

    def test_emergency_tentative_plan_without_next_event(self):
        from blackout_tracker.power.schedule import emergency_widget_state
        self.schedule['days'] = [{'date': '2026-11-26', 'status': 'emergency', 'intervals': []}]
        self.assertEqual(emergency_widget_state(self.schedule, self.at(26, 8), 0)[1:], ('Екстрені', '#5ee0af'))
        self.assertEqual(emergency_widget_state(self.schedule, self.at(26, 8), 15)[1], '—')

    def test_emergency_outage_without_known_end_matches_main_window(self):
        from blackout_tracker.power.schedule import countdown_state, emergency_widget_state
        now = self.at(26, 22)
        self.schedule.update(checked=now.isoformat(), stale=False, days=[
            dict(date='2026-11-26', status='emergency', intervals=[[1200, 1440, 'off']], plan_available=True)])
        main = countdown_state(self.schedule, now)
        self.assertEqual(main.countdown, '—')
        self.assertEqual(emergency_widget_state(self.schedule, now, 15)[1:], (main.countdown, main.color))

    def test_stale(self):
        self.assertTrue(is_schedule_fresh(self.schedule, self.at(25, 22, 48)))
        self.assertFalse(is_schedule_fresh(self.schedule, self.at(25, 23, 30)))

    def test_reject_wrong_region_and_invalid_slots(self):
        bad = copy.deepcopy(self.raw)
        bad['regionId'] = 'kyiv'
        with self.assertRaises(ValueError):
            parse_schedule_response(bad, '6.1')
        bad = copy.deepcopy(self.raw)
        next(iter(bad['fact']['data'].values()))['GPV6.1']['1'] = 'invalid'
        with self.assertRaises(ValueError):
            parse_schedule_response(bad, '6.1')


if __name__ == '__main__':
    unittest.main()
