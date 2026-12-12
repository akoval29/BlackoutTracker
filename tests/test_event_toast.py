import os
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QRect, QEvent, QPointF
from PySide6.QtGui import QEnterEvent
from PySide6.QtTest import QTest
from blackout_tracker.services.toast_queue import EventToast
from blackout_tracker.core.settings import normalize_settings, TOAST_POSITIONS


def event(title, status='scheduled'):
    return {'title': title, 'region': 'kyiv-region', 'group': '6.1',
            'date': '2026-11-30', 'after': {'status': status}}


class ToastTests(unittest.TestCase):
    def test_topmost_reasserted_on_appearance_and_periodically_without_changing_lifetime(self):
        with patch('blackout_tracker.ui.widgets.toast_card.restore_topmost') as restore:
            self.toast.enqueue([event('Перша')])
            card = self.toast.active[0]
            restore.assert_called_once_with(int(card.winId()))
            card.animation.setCurrentTime(320)
            self.assertEqual(self.toast.topmost_timer.interval(), 300000)
            self.assertTrue(self.toast.topmost_timer.isActive())
            geometry = card.geometry()
            remaining = card.timer.remainingTime()
            self.toast.topmost_timer.timeout.emit()
            self.assertEqual(restore.call_count, 2)
            self.assertEqual(card.geometry(), geometry)
            self.assertLessEqual(card.timer.remainingTime(), remaining)
            self.toast.configure(normalize_settings({'toast_topmost': False}))
            restore.reset_mock()
            self.toast.topmost_timer.timeout.emit()
            restore.assert_not_called()
            self.toast.configure(normalize_settings({'toast_topmost': True}))
            restore.reset_mock()
            card.hide()
            self.toast.topmost_timer.timeout.emit()
            restore.assert_not_called()
            self.toast.stop()
            self.assertFalse(self.toast.topmost_timer.isActive())

    def test_air_alert_and_clear_respect_independent_switches(self):
        preferences = normalize_settings({'toasts': {'air_raid': {'enabled': False}, 'all_clear': {'enabled': True}}})
        self.toast.configure(preferences)
        self.toast.enqueue([{'toast_kind': kind, 'title': title, 'description': 'м. Київ · Alerts.in.ua'}
                            for kind, title in [('air_raid', 'Повітряна тривога'), ('all_clear', 'Відбій повітряної тривоги')]])
        self.assertEqual(len(self.toast.active), 1)
        card = self.toast.active[0]
        self.assertEqual(card.category.text(), 'ВІДБІЙ ТРИВОГИ')
        self.assertIn('Київ', card.description.text())

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.toast = EventToast()
        self.area = patch.object(self.toast, 'area', return_value=QRect(100, 50, 1000, 1000))
        self.area.start()

    def tearDown(self):
        self.toast.stop()
        self.toast.deleteLater()
        self.area.stop()

    def test_simultaneous_cards_animate_horizontally_and_time_independently(self):
        self.toast.enqueue([event('Перша'), event('Друга')])
        first, second = self.toast.active
        self.assertLess(second.y() + second.height(), first.y())
        for card in (first, second):
            self.assertFalse(card.timer.isActive())
            card.animation.setCurrentTime(160)
            self.assertGreater(card.card.x(), card.target_x)
            self.assertEqual(card.card.y(), 0)
            card.animation.setCurrentTime(320)
            self.assertEqual(card.card.x(), card.target_x)
            self.assertTrue(card.timer.isActive())
            self.assertEqual(card.timer.interval(), 6000)
        first.close_button.click()
        first.animation.setCurrentTime(320)
        self.assertEqual(self.toast.active, [second])
        second.shift.setCurrentTime(260)
        self.assertEqual(second.y() + second.height(), self.toast.area().bottom() - 11)
        self.assertTrue(second.timer.isActive())

    def test_all_positions_and_live_reposition_keep_timer(self):
        self.toast.enqueue([event('Перша'), event('Друга')])
        for position in TOAST_POSITIONS:
            self.toast.configure(normalize_settings({'toast_position': position, 'toast_topmost': False}))
            for card in self.toast.active:
                card.animation.setCurrentTime(320)
                card.shift.setCurrentTime(260)
                self.assertFalse(card.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
                self.assertTrue(card.timer.isActive())
                rect = QRect(card.x() + card.target_x, card.y(), card.card.width(), card.height())
                self.assertTrue(self.toast.area().contains(rect))
                if position.endswith('left'):
                    self.assertLess(card.start_x, card.target_x)
                else:
                    self.assertGreater(card.start_x, card.target_x)
            first, second = self.toast.active
            if position.startswith('top'):
                self.assertLess(first.y() + first.height(), second.y())
            else:
                self.assertLess(second.y() + second.height(), first.y())

    def test_overflow_waits_then_fills_free_space(self):
        self.toast.area.return_value = QRect(0, 0, 800, 450)
        events = [event(str(i)) for i in range(12)]
        self.toast.enqueue(events)
        self.assertGreater(len(self.toast.active), 0)
        self.assertTrue(self.toast.pending)
        self.assertEqual(len(self.toast.active) + len(self.toast.pending), 12)
        pending = len(self.toast.pending)
        first = self.toast.active[0]
        first.show_next()
        first.animation.setCurrentTime(320)
        self.assertEqual(len(self.toast.pending), pending - 1)
        for card in self.toast.active:
            card.shift.setCurrentTime(260)
            self.assertGreaterEqual(card.y(), 12)

    def test_master_disable_closes_active_and_clears_queue_preserving_choices(self):
        self.toast.enqueue([event(str(i)) for i in range(20)])
        prefs = normalize_settings({'toasts_enabled': False})
        self.toast.configure(prefs)
        self.assertFalse(self.toast.pending)
        self.assertTrue(all(card.state == 'leaving' for card in self.toast.active))
        for card in list(self.toast.active):
            card.animation.setCurrentTime(320)
        self.toast.enqueue([event('Нова')])
        self.assertFalse(self.toast.active)
        self.assertTrue(self.toast.preferences['schedule']['enabled'])
        self.toast.preview('schedule')
        self.assertIn('ПРИКЛАД', self.toast.active[0].category.text())

    def test_type_filter_duration_and_stop(self):
        self.toast.configure(normalize_settings({'toasts': {'schedule': {'enabled': False},
                                                           'emergency': {'seconds': 12}}}))
        self.toast.enqueue([event('Графік'), event('Екстрені', 'emergency')])
        self.assertEqual(len(self.toast.active), 1)
        card = self.toast.active[0]
        self.assertEqual(card.timer.interval(), 12000)
        card.animation.setCurrentTime(100)
        reveal = card.reveal
        card.close_button.click()
        self.assertEqual(card.reveal, reveal)
        self.toast.stop()
        self.assertFalse(self.toast.active)
        self.assertFalse(card.timer.isActive())
        self.assertFalse(card.isVisible())

    def test_hover_pauses_remaining_time_without_resetting_other_cards(self):
        self.toast.enqueue([event('Перша'), event('Друга')])
        first, second = self.toast.active
        for card in self.toast.active:
            card.animation.setCurrentTime(320)
        first.timer.start(900)
        QTest.qWait(80)
        enter = QEnterEvent(QPointF(10, 10), QPointF(10, 10), QPointF(10, 10))
        QApplication.sendEvent(first, enter)
        remaining = first.remaining_ms
        self.assertGreater(remaining, 0)
        self.assertLess(remaining, 900)
        self.assertFalse(first.timer.isActive())
        self.assertTrue(second.timer.isActive())
        QTest.qWait(100)
        self.assertEqual(first.remaining_ms, remaining)
        QApplication.sendEvent(first, QEvent(QEvent.Type.Leave))
        self.assertTrue(first.timer.isActive())
        self.assertEqual(first.timer.interval(), remaining)
        self.assertIsNone(first.remaining_ms)
        QApplication.sendEvent(first, enter)
        first.close_button.click()
        QApplication.sendEvent(first, QEvent(QEvent.Type.Leave))
        self.assertFalse(first.timer.isActive())
        self.assertEqual(first.state, 'leaving')

    def test_hover_during_entrance_delays_reading_timer(self):
        self.toast.enqueue([event('Перша')])
        card = self.toast.active[0]
        QApplication.sendEvent(card, QEnterEvent(QPointF(), QPointF(), QPointF()))
        card.animation.setCurrentTime(320)
        self.assertFalse(card.timer.isActive())
        self.assertEqual(card.remaining_ms, 6000)
        QApplication.sendEvent(card, QEvent(QEvent.Type.Leave))
        self.assertTrue(card.timer.isActive())
        self.assertEqual(card.timer.interval(), 6000)

    def test_invalid_position_defaults(self):
        for value in (None, [], 'unknown'):
            self.assertEqual(normalize_settings({'toast_position': value})['toast_position'], 'bottom-right')
