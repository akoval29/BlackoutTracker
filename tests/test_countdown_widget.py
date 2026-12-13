import os
import unittest
from types import SimpleNamespace
from PySide6.QtCore import QPoint, QPointF, Qt
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from blackout_tracker.ui.widgets.countdown_widget import CountdownWidget
from blackout_tracker.ui.theme import APP_STYLESHEET


class OverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.styleSheet() != APP_STYLESHEET:
            cls.app.setStyleSheet(APP_STYLESHEET)

    def test_air_styles_keep_timer_size_and_separate_alert_state(self):
        from blackout_tracker.core.settings import AIR_WIDGET_STYLES
        widget = CountdownWidget(preview=True)
        self.addCleanup(widget.deleteLater)
        for style in AIR_WIDGET_STYLES:
            for scale in (75, 100, 200):
                widget.present('Таймер', '02:34:15', '#5ee0af', scale=scale, style=style)
                widget.grab()
                size = widget.size()
                timer = widget.timer.geometry()
                ink = widget.timer.ink.name()
                indicator = widget.air_indicator
                self.assertFalse(indicator.isHidden())
                self.assertFalse(timer.intersects(indicator.geometry()), style)
                self.assertFalse(widget.close_button.geometry().intersects(indicator.geometry()), style)
                for state in ('clear', 'partial', 'active', 'stale', 'paused', 'updating', 'unavailable'):
                    indicator.present(state, 'Київ', last_active=state == 'stale')
                    self.assertIn('Київ', indicator.toolTip())
                    self.assertEqual(widget.size(), size)
                    self.assertEqual(widget.timer.geometry(), timer)
                    self.assertEqual(widget.timer.ink.name(), ink)
                    self.assertFalse(widget.grab().isNull())
                    if state == 'stale':
                        self.assertEqual(indicator.status, 'unconfirmed')
                self.assertEqual(indicator.status, 'unknown')
                indicator.present('active')
                online = indicator.grab().toImage()
                indicator.set_offline(True)
                self.assertNotEqual(indicator.grab().toImage(), online)
                self.assertEqual(indicator.status, 'active')
                indicator.set_offline(False)
                self.assertEqual(indicator.grab().toImage(), online)
        widget.present('Таймер', '02:34:15', '#5ee0af', style='gradient')
        self.assertTrue(widget.air_indicator.isHidden())

    def test_alert_animation_only_runs_for_new_events_while_visible(self):
        from PySide6.QtTest import QTest
        widget = CountdownWidget()
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.hide)
        widget.present('Таймер', '01:20:00', '#f87171', style='air_gradient')
        indicator = widget.air_indicator
        indicator.present('active', event='air_raid')
        self.assertEqual(indicator.pulse.loopCount(), 10)
        self.assertEqual(indicator.pulse.state(), indicator.pulse.State.Running)
        indicator.pulse.setCurrentTime(1500)
        indicator.present('active')
        self.assertEqual(indicator.pulse.currentTime(), 1500)
        indicator.present('clear', event='all_clear')
        self.assertEqual(indicator.pulse.loopCount(), 2)
        clicks = []
        widget.activated.connect(lambda: clicks.append(True))
        QTest.mouseClick(indicator, Qt.MouseButton.LeftButton)
        self.assertEqual(clicks, [True])
        widget.hide()
        self.assertEqual(indicator.pulse.state(), indicator.pulse.State.Stopped)

    def test_tooltip_combines_alert_and_schedule_even_when_icon_hidden(self):
        widget = CountdownWidget()
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.hide)
        self.assertTrue(widget.testAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips))
        for style in ('air_gradient', 'gradient'):
            widget.air_indicator.present('clear', 'Повітряної тривоги немає')
            widget.present('Таймер', '02:00:00', '#5ee0af', style=style, schedule_hint='До відключення о 17:00')
            self.assertEqual(widget.toolTip(), 'Повітряної тривоги немає\nДо відключення о 17:00')
            self.assertEqual(widget.air_indicator.toolTip(), widget.toolTip())
            widget.air_indicator.present('active', 'Повітряна тривога')
            self.assertEqual(widget.toolTip(), 'Повітряна тривога\nДо відключення о 17:00')
            widget.present('Таймер', '03:00:00', '#5ee0af', style=style, schedule_hint='До відключення о 18:00')
            self.assertEqual(widget.air_indicator.toolTip(), 'Повітряна тривога\nДо відключення о 18:00')
            self.assertEqual(widget.close_button.toolTip(), 'Приховати віджет')

    def test_emergency_text_fits_every_style(self):
        from blackout_tracker.core.settings import WIDGET_STYLES
        widget = CountdownWidget()
        try:
            for style in WIDGET_STYLES:
                widget.present('Екстрені відключення · графік орієнтовний', 'Екстрені',
                               '#f6ad55', style=style)
                self.app.processEvents()
                self.assertEqual(widget.timer.text(), 'Екстрені')
                self.assertGreaterEqual(widget.timer.width(), widget.timer.fontMetrics().horizontalAdvance('Екстрені'))
                self.assertIn('Світло не гарантоване', widget.toolTip())
        finally:
            widget.close()
            widget.deleteLater()

    def test_notification_wraps_and_restores_countdown_in_every_style(self):
        from blackout_tracker.core.settings import WIDGET_STYLES
        widget = CountdownWidget()
        text = 'Увага! Повітряна тривога. Негайно пройдіть до найближчого укриття. ' * 3
        try:
            for style in WIDGET_STYLES:
                with self.subTest(style=style):
                    widget.present('До відключення', '01:00:00', '#5ee0af', style=style)
                    normal_size = widget.size()
                    widget.present(text, text, '#5ee0af', style=style)
                    self.app.processEvents()
                    self.assertLessEqual(widget.width(), self.app.primaryScreen().availableGeometry().width() // 2)
                    required = widget.timer.fontMetrics().boundingRect(
                        0, 0, widget.timer.width(), 10000, Qt.TextFlag.TextWordWrap, text).height()
                    self.assertGreaterEqual(widget.timer.height(), required)
                    widget.present('До відключення', '01:00:00', '#5ee0af', style=style)
                    self.assertEqual(widget.size(), normal_size)
                    self.assertEqual(widget.caption.isVisible(), style == 'card')
        finally:
            widget.close()
            widget.deleteLater()

    def test_all_styles_scale_and_keep_custom_position(self):
        from blackout_tracker.core.settings import WIDGET_STYLES
        widget = CountdownWidget()
        try:
            for style in WIDGET_STYLES:
                with self.subTest(style=style):
                    widget.hide()
                    widget.present('До відключення', '01:00:00', '#5ee0af', coordinates=[100, 100], style=style)
                    small = widget.size()
                    widget.present('До відключення', '01:00:00', '#f87171', coordinates=[100, 100], scale=200, style=style)
                    self.assertGreater(widget.width(), small.width())
                    self.assertGreater(widget.height(), small.height())
                    self.assertEqual(widget.pos(), QPoint(100, 100))
                    self.assertEqual(widget.caption.isVisible(), style == 'card')
                    self.assertFalse(widget.grab().isNull())
        finally:
            widget.hide()
            widget.deleteLater()

    def test_scale_resizes_background_and_infinity_uses_timer_font(self):
        widget = CountdownWidget()
        try:
            widget.present('Timer', '01:00:00', '#5ee0af')
            size = widget.size()
            font = widget.timer.font().pixelSize()
            widget.present('Timer', '∞', '#5ee0af')
            self.assertEqual(widget.timer.font().pixelSize(), font)
            self.assertEqual(widget.size(), size)
            widget.present('Timer', '∞', '#5ee0af', scale=200)
            self.assertEqual(widget.timer.font().pixelSize(), font * 2)
            self.assertGreater(widget.width(), size.width())
            self.assertGreater(widget.height(), size.height())
            self.assertEqual(widget.layout().contentsMargins().left(), 52)
        finally:
            widget.hide()
            widget.deleteLater()

    def test_drag_survives_ticks_click_activates_and_cross_dismisses(self):
        widget = CountdownWidget()
        moved, dismissed = [], []
        widget.dragged.connect(lambda x, y: moved.append([x, y]))
        widget.dismissed.connect(lambda: dismissed.append(True))
        activated = []
        widget.activated.connect(lambda: activated.append(True))
        def event(point):
            return SimpleNamespace(button=lambda: Qt.MouseButton.LeftButton,
                                   globalPosition=lambda: QPointF(point), accept=lambda: None)
        try:
            widget.present('Timer', '01:00:00', '#5ee0af', 'top-left')
            origin = widget.pos()
            press = origin + QPoint(10, 10)
            widget.mousePressEvent(event(press))
            widget.mouseMoveEvent(event(press + QPoint(120, 80)))
            widget.present('Timer', '00:59:59', '#5ee0af', 'top-left')
            self.assertEqual(widget.pos(), origin + QPoint(120, 80))
            widget.mouseReleaseEvent(event(press + QPoint(120, 80)))
            self.assertEqual(moved, [[widget.x(), widget.y()]])
            self.assertFalse(dismissed)
            widget.hide()
            widget.present('Timer', '00:59:58', '#5ee0af', 'bottom', moved[0])
            self.assertEqual(widget.pos(), QPoint(*moved[0]))
            widget.mousePressEvent(event(widget.pos()))
            widget.mouseReleaseEvent(event(widget.pos()))
            self.assertEqual(activated, [True])
            self.assertFalse(dismissed)
            self.assertTrue(widget.isVisible())
            widget.animate_hover(True)
            widget.hover_animation.setCurrentTime(180)
            self.assertEqual(widget.close_opacity.opacity(), 1)
            widget.close_button.click()
            self.assertEqual(dismissed, [True])
            self.assertFalse(widget.isVisible())
        finally:
            widget.hide()
            widget.deleteLater()

    def test_topmost_check_every_five_minutes_only_when_enabled_and_visible(self):
        widget = CountdownWidget()
        try:
            self.assertEqual(widget.topmost_timer.interval(), 300000)
            with patch('blackout_tracker.ui.widgets.countdown_widget.restore_topmost') as restore:
                widget.check_topmost()
                restore.assert_not_called()
                widget.present('Timer', '01:00:00', '#5ee0af')
                restore.assert_called_once()
                restore.reset_mock()
                widget.check_topmost()
                restore.assert_called_once()
                widget.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, False)
                widget.show()
                widget.check_topmost()
                restore.assert_called_once()
        finally:
            widget.hide()
            widget.deleteLater()

    def test_offscreen_coordinates_are_clamped(self):
        widget = CountdownWidget()
        try:
            widget.present('Timer', '01:00:00', '#5ee0af', coordinates=[-100000, -100000])
            self.assertTrue(any(screen.availableGeometry().contains(widget.geometry())
                                for screen in self.app.screens()))
        finally:
            widget.hide()
            widget.deleteLater()

    def test_audio_rings_repeat_follow_widget_and_stop(self):
        widget = CountdownWidget()
        try:
            widget.present('Таймер', '01:00:00', '#5ee0af', 'top')
            widget.set_audio_active(True)
            self.assertEqual(widget.ripple.panel_animation.loopCount(), -1)
            widget.ripple.panel_animation.setCurrentTime(2500)
            self.assertTrue(widget.ripple.isVisible())
            with patch.object(widget.ripple, 'start', wraps=widget.ripple.start) as start:
                widget.present('Таймер', '00:59:59', '#5ee0af', 'top')
                self.assertEqual(start.call_count, 0)
            widget.present('Таймер', '00:59:58', '#5ee0af', 'bottom')
            widget.position_animation.setCurrentTime(250)
            self.assertEqual(widget.ripple.geometry(), widget.geometry().adjusted(-40, -40, 40, 40))
            progress = widget.ripple.progress
            message = 'Увага! Повітряна тривога. Пройдіть до найближчого укриття.'
            widget.present(message, message, '#5ee0af', 'bottom', scale=150, style='capsule')
            self.assertEqual(widget.ripple.geometry(), widget.geometry().adjusted(-60, -60, 60, 60))
            self.assertEqual(widget.ripple.radius, widget.ripple.outline.height() / 2)
            self.assertEqual(widget.ripple.progress, progress)
            self.assertFalse(widget.ripple.grab().isNull())
            widget.set_audio_active(False)
            self.assertFalse(widget.ripple.isVisible())
            self.assertEqual(widget.ripple.panel_animation.state(), widget.ripple.panel_animation.State.Stopped)
            widget.hide()
            widget.present('Таймер', '00:59:57', '#5ee0af', 'bottom')
            self.assertFalse(widget.ripple.isVisible())
        finally:
            widget.hide()
            widget.deleteLater()

    def test_waves_only_during_audio_not_on_appearance_or_ticks(self):
        widget = CountdownWidget()
        try:
            with patch.object(widget.ripple, 'start', wraps=widget.ripple.start) as start:
                widget.present('Таймер', '01:00:00', '#5ee0af', 'top')
                self.assertEqual(start.call_count, 0)
                width = widget.width()
                # Simulate native-window coordinate drift and varied digit widths.
                widget.move(widget.x() + 1, widget.y())
                for value in ('00:59:59', '00:59:58', '00:11:11', '00:00:00'):
                    widget.present('Таймер', value, '#f87171', 'top')
                self.assertEqual(start.call_count, 0)
                self.assertEqual(widget.width(), width)
                widget.present('Таймер', '00:59:57', '#5ee0af', 'bottom-left')
                self.assertEqual(start.call_count, 0)
                widget.hide()
                widget.present('Таймер', '00:59:56', '#5ee0af', 'bottom-left')
                self.assertEqual(start.call_count, 0)
        finally:
            widget.hide()
            widget.deleteLater()

    def test_travel_updates_and_rapid_retarget(self):
        widget = CountdownWidget()
        try:
            widget.present('Таймер', '01:00:00', '#5ee0af', 'top-left')
            start = widget.pos()
            widget.present('Таймер', '01:00:00', '#5ee0af', 'bottom-right')
            destination = widget.position_animation.endValue()
            self.assertEqual(widget.pos(), start)
            widget.position_animation.setCurrentTime(250)
            middle = widget.pos()
            self.assertNotEqual(middle, start)
            self.assertNotEqual(middle, destination)
            widget.present('Таймер', '00:59:59', '#5ee0af', 'bottom-right')
            self.assertEqual(widget.pos(), middle)
            self.assertEqual(widget.position_animation.currentTime(), 250)
            widget.present('Таймер', '00:59:59', '#5ee0af', 'top')
            self.assertEqual(widget.position_animation.startValue(), middle)
            widget.position_animation.setCurrentTime(500)
            self.assertEqual(widget.pos(), widget.position_animation.endValue())
        finally:
            widget.hide()
            widget.deleteLater()
