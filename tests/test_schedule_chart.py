import os
import unittest
from unittest.mock import patch
from blackout_tracker.ui.widgets.schedule_image import totals, duration, schedule_image
from datetime import datetime
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea
from blackout_tracker.ui.widgets.schedule_chart import day_segments, ScheduleChart, ScheduleIntervalBlock


class SegmentTests(unittest.TestCase):
    def test_covers_day_and_preserves_half_hour_boundaries(self):
        day = {'status': 'scheduled', 'intervals': [[420, 690, 'off'], [1020, 1260, 'off']]}
        self.assertEqual(day_segments(day), [
            [0, 420, 'on'], [420, 690, 'off'], [690, 1020, 'on'],
            [1020, 1260, 'off'], [1260, 1440, 'on']])

    def test_day_totals_separate_possible_periods(self):
        day = dict(status='scheduled', intervals=[[360, 630, 'off'], [900, 1080, 'off']])
        self.assertEqual(totals(day_segments(day)), {'on': 990, 'off': 450})
        self.assertEqual(duration(990), '16 год 30 хв')
        day['intervals'].append([1080, 1110, 'maybe'])
        self.assertEqual(totals(day_segments(day)), {'on': 960, 'off': 450, 'maybe': 30})
        self.assertEqual(duration(30), '30 хв')
        self.assertEqual(totals(day_segments(dict(status='no-outages', intervals=[]))), {'on': 1440, 'off': 0})
        self.assertEqual(totals(day_segments(dict(status='scheduled', intervals=[[0, 1440, 'off']]))),
                         {'on': 0, 'off': 1440})
        self.assertEqual(totals([]), {})

    def test_four_periods_and_adjacent_merge(self):
        day = {'status': 'scheduled', 'intervals': [[0, 60, 'off'], [60, 90, 'off'], [600, 660, 'off']]}
        self.assertEqual(day_segments(day), [
            [0, 90, 'off'], [90, 600, 'on'], [600, 660, 'off'], [660, 1440, 'on']])

    def test_unknown_and_emergency_do_not_imply_power(self):
        self.assertEqual(day_segments(None), [])
        self.assertEqual(day_segments({'status': 'emergency'}), [])
        self.assertEqual(day_segments({'status': 'unknown'}), [])
        self.assertEqual(day_segments({'status': 'no-outages', 'intervals': []}), [[0, 1440, 'on']])

    def test_emergency_preserves_the_published_plan(self):
        day = {'status': 'emergency', 'intervals': [[420, 690, 'off'], [1020, 1260, 'maybe']]}
        self.assertEqual(day_segments(day), [
            [0, 420, 'on'], [420, 690, 'off'], [690, 1020, 'on'],
            [1020, 1260, 'maybe'], [1260, 1440, 'on']])
        self.assertEqual(day_segments({'status': 'emergency', 'intervals': []}), [[0, 1440, 'on']])


class ScheduleWaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_share_full_schedule_and_refresh_metadata(self):
        chart = ScheduleChart()
        self.addCleanup(chart.deleteLater)
        now = datetime(2026, 11, 26, 12)
        days = [dict(date='2026-11-26', status='scheduled', intervals=[[360, 630, 'off']]),
                dict(date='2026-11-27', status='no-outages', intervals=[])]
        schedule = dict(region='kyiv-region', group='6.1', updated='2026-11-26T09:15:00Z', days=days)
        chart.set_schedule(schedule, now)
        chart.resize(392, 260)
        chart.show()
        self.app.processEvents()
        self.assertTrue(chart.copy_button.isVisible())
        labels = chart.findChildren(QLabel, 'scheduleTotals')
        self.assertEqual(len(labels), 2)
        self.assertIn('19 год 30 хв', labels[0].text())
        self.assertIn('24 год', labels[1].text())
        with patch('blackout_tracker.ui.widgets.schedule_chart.QApplication') as app:
            chart.copy_button.click()
            clipboard = app.clipboard()
            image = clipboard.setImage.call_args.args[0]
            self.assertEqual(image.width(), 1080)
            self.assertTrue(chart.copy_button.success)
            self.assertTrue(chart.copy_button.feedback.isActive())
            one_day = schedule_image(schedule, [(days[0], day_segments(days[0]))])
            self.assertGreater(image.height(), one_day.height())
            chart.set_schedule(dict(schedule, group='3.2'), now, saved_copy=True)
            self.assertIsNone(chart.copy_button.success)
            chart.copy_button.click()
            self.assertGreater(clipboard.setImage.call_args.args[0].height(), image.height())
            chart.set_schedule(None, now)
            chart.copy_schedule()
            self.assertEqual(clipboard.setImage.call_count, 2)

    def test_emergency_stats_and_missing_plan(self):
        chart = ScheduleChart()
        self.addCleanup(chart.deleteLater)
        now = datetime(2026, 11, 26, 12)
        day = dict(date='2026-11-26', status='emergency', intervals=[], plan_available=False)
        schedule = dict(group='6.1', region='kyiv-region', updated='2026-11-26T09:15:00Z', days=[day])
        chart.set_schedule(schedule, now)
        self.assertTrue(chart.copy_button.isHidden())
        self.assertFalse(chart.findChildren(QLabel, 'scheduleTotals'))
        plan = dict(day, plan_available=True, intervals=[[120, 150, 'maybe']])
        chart.set_schedule(dict(schedule, days=[plan]), now)
        stats = chart.findChild(QLabel, 'scheduleTotals')
        self.assertIn('≈', stats.text())
        self.assertIn('Можливі відключення', stats.toolTip())
        with patch('blackout_tracker.ui.widgets.schedule_chart.QApplication') as app:
            chart.copy_button.click()
            image = app.clipboard().setImage.call_args.args[0]
            normal = dict(plan, status='scheduled')
            self.assertGreater(image.height(), schedule_image(schedule, [(normal, day_segments(normal))]).height())

    def test_loading_only_replaces_missing_schedule(self):
        chart = ScheduleChart()
        self.addCleanup(chart.deleteLater)
        now = datetime(2026, 11, 26, 12)
        chart.set_schedule(None, now, loading=True)
        chart.show()
        self.app.processEvents()
        placeholder = chart.body.itemAt(0).widget().layout().itemAt(1).widget()
        self.assertTrue(placeholder.timer.isActive())
        chart.hide()
        self.assertFalse(placeholder.timer.isActive())
        chart.set_schedule(None, now)
        self.assertFalse(chart.skeleton)
        cached = {'days': [{'date': '2026-11-26', 'status': 'scheduled', 'intervals': []}]}
        chart.set_schedule(cached, now)
        block = chart.today_blocks[0][0]
        chart.set_schedule(cached, now, loading=True)
        self.assertIs(block, chart.today_blocks[0][0])
        self.assertFalse(chart.skeleton)

    def test_publication_time_above_intervals_and_below_emergency_notice(self):
        chart = ScheduleChart()
        self.addCleanup(chart.deleteLater)
        now = datetime(2026, 11, 26, 12)
        for status, index in [('scheduled', 0), ('emergency', 1), ('scheduled', 0)]:
            schedule = {'updated': '2026-11-26T09:15:00Z', 'days': [
                {'date': '2026-11-26', 'status': status, 'intervals': [[420, 690, 'off']]}]}
            chart.set_schedule(schedule, now)
            layout = chart.body.itemAt(0).widget().layout()
            label = chart.update_status_label
            self.assertEqual(layout.indexOf(label), index)
            self.assertEqual(layout.count(), index + 3)
            if index:
                self.assertIn('ЕКСТРЕНІ', layout.itemAt(0).widget().text())
            self.assertEqual(label.text(), 'Графік від 26.11 11:15')
            self.assertFalse(label.isHidden())
            del schedule['updated']
            chart.set_schedule(schedule, now)
            self.assertTrue(label.isHidden())

    def test_emergency_plan_is_visible_and_returns_to_normal(self):
        chart = ScheduleChart()
        try:
            def show(status):
                chart.set_schedule({'days': [{'date': '2026-11-26', 'status': status,
                                             'intervals': [[420, 690, 'off']]}]},
                                   datetime(2026, 11, 26, 12))
            show('emergency')
            self.assertEqual(len(chart.today_blocks), 3)
            block = chart.today_blocks[0][0]
            self.assertEqual(block.background.name(), '#254b3e')
            self.assertIn('не гарантоване', block.accessibleName())
            chart.resize(392, 230)
            chart.show()
            self.app.processEvents()
            for interval, _, _ in chart.today_blocks:
                QTest.mouseMove(interval, interval.rect().center())
                self.assertEqual(interval.toolTip(), interval.accessibleName())
                self.assertNotIn(interval.toolTip(), [label.text() for label in chart.findChildren(QLabel)])
            show('scheduled')
            self.assertEqual(chart.today_blocks[0][0].background.name(), '#254b3e')
        finally:
            chart.close()
            chart.deleteLater()

    def test_seven_intervals_fit_without_scrolling(self):
        chart = ScheduleChart()
        try:
            day = dict(date='2026-12-18', status='scheduled',
                       intervals=[[330, 480, 'off'], [540, 720, 'off'], [960, 1140, 'off']])
            chart.set_schedule({'days': [day]}, datetime(2026, 12, 18, 19))
            # Qt's offscreen fallback font can be wider than Segoe UI.
            block = chart.today_blocks[0][0]
            block.ensurePolished()
            width = max(392, 7 * (block.fontMetrics().horizontalAdvance('00:00') + 5) + 24)
            chart.setFixedWidth(width)
            chart.show()
            self.app.processEvents()
            scroll = chart.findChild(QScrollArea)
            self.assertEqual(scroll.viewport().width(), width)
            self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
            self.assertEqual(len(chart.today_blocks), 7)
            for block, _, _ in chart.today_blocks:
                self.assertLessEqual(block.minimumSizeHint().width(), block.width())
                for line in block.text().splitlines():
                    self.assertGreaterEqual(block.width(), block.fontMetrics().horizontalAdvance(line) + 4)
        finally:
            chart.close()
            chart.deleteLater()

    def test_progress_tracks_intervals_without_rebuilding_each_minute(self):
        chart = ScheduleChart()
        schedule = {'days': [
            {'date': date, 'status': 'scheduled', 'intervals': [[420, 690, 'off'], [1020, 1260, 'off']]}
            for date in ('2026-11-26', '2026-11-27')]}
        try:
            chart.set_schedule(schedule, datetime(2026, 11, 26, 19, 46))
            chart.resize(400, 180)
            chart.show()
            self.app.processEvents()
            chart.animate_wave()
            blocks = [block for block, _, _ in chart.today_blocks]
            self.assertEqual([block.elapsed_fraction for block in blocks[:3]], [1, 1, 1])
            self.assertAlmostEqual(blocks[3].elapsed_fraction, 166 / 240)
            self.assertEqual(blocks[4].elapsed_fraction, 0)
            tomorrow = [block for block in chart.findChildren(ScheduleIntervalBlock) if block not in blocks]
            self.assertTrue(all(block.elapsed_fraction == 0 for block in tomorrow))
            chart.set_schedule(schedule, datetime(2026, 11, 26, 19, 47))
            self.assertIs(chart.today_blocks[3][0], blocks[3])
            labels = [label.text() for label in chart.findChildren(QLabel)]
            self.assertFalse(any(text.startswith('Сьогодні') for text in labels))
            self.assertIn('Завтра · 27.11.26', labels)
            chart.set_schedule(schedule, datetime(2026, 11, 26, 21, 0))
            self.assertEqual(blocks[3].elapsed_fraction, 1)
            self.assertEqual(blocks[4].elapsed_fraction, 0)
            self.assertTrue(chart.wave_timer.isActive())
            chart.hide()
            self.assertFalse(chart.wave_timer.isActive())
        finally:
            chart.close()
            chart.deleteLater()

    def test_wave_is_clipped_to_elapsed_colored_area(self):
        chart = ScheduleChart()
        try:
            chart.set_schedule({'days': [{'date': '2026-11-26', 'status': 'no-outages', 'intervals': []}]},
                               datetime(2026, 11, 26, 12))
            chart.resize(400, 90)
            chart.show()
            self.app.processEvents()
            chart.wave_timer.stop()
            block = chart.today_blocks[0][0]
            block.elapsed_fraction = 0
            baseline = chart.grab().toImage()
            block.elapsed_fraction = 0.5
            block.wave_center = block.x() + block.width() * 0.4
            block.wave_radius = block.width()
            highlighted = chart.grab().toImage()
            origin = block.mapTo(chart, block.rect().topLeft())
            self.assertNotEqual(baseline.pixelColor(origin.x() + 20, origin.y() + 6),
                                highlighted.pixelColor(origin.x() + 20, origin.y() + 6))
            for y in range(baseline.height()):
                for x in range(baseline.width()):
                    if not (origin.x() <= x < origin.x() + block.width() * 0.5
                            and origin.y() <= y < origin.y() + block.height()):
                        self.assertEqual(baseline.pixelColor(x, y), highlighted.pixelColor(x, y))
        finally:
            chart.close()
            chart.deleteLater()
