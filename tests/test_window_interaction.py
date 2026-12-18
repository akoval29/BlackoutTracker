import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication
from blackout_tracker.ui.main_window import MainWindow
from blackout_tracker.core.settings import load_settings


class WindowInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_slider_saves_latest_value_once_and_flushes(self):
        from blackout_tracker.core.settings import normalize_settings
        from blackout_tracker.ui.panels.settings_panel import SettingsPanel
        panel = SettingsPanel(normalize_settings({}))
        self.addCleanup(panel.deleteLater)
        panel.ensure_page(1)
        saves = []
        panel.saved.connect(saves.append)
        for value in (110, 115, 120):
            panel.widget_scale.setValue(value)
        self.assertEqual(saves, [])
        self.assertTrue(QSignalSpy(panel.saved).wait(1000))
        self.assertEqual([s['overlay_scale'] for s in saves], [120])
        panel.widget_scale.setValue(125)
        panel.flush_slider_save()
        self.assertEqual([s['overlay_scale'] for s in saves], [120, 125])

    def test_live_volume_persists_and_double_click_resets(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'), patch('blackout_tracker.alerts.client.AirAlertsClient.start'):
            folder = Path(directory)
            (folder / 'settings.json').write_text('{"group": "6.1", "audio_volume": 38}', encoding='utf-8')
            window = MainWindow(folder, '6.1')
            try:
                player = window.audio_player
                self.assertAlmostEqual(player.output.volume(), .38, places=5)
                panel = window.settings_panel
                panel.ensure_page(3)
                slider = panel.audio_volume
                self.assertEqual(slider.value(), 38)
                for value in (0, 75):
                    slider.setValue(value)
                    self.assertAlmostEqual(player.output.volume(), value / 100, places=5)
                    self.assertEqual(panel.audio_volume_value.text(), f'{value}%')
                panel.flush_slider_save()
                self.assertEqual(load_settings(folder / 'settings.json', '6.1')['audio_volume'], 75)
                QTest.mouseDClick(slider, Qt.MouseButton.LeftButton)
                self.assertEqual(slider.value(), 100)
                self.assertEqual(player.output.volume(), 1.0)
                panel.flush_slider_save()
            finally:
                window.audio_player.stop()
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()

    def test_tray_opens_inline_support_on_about_tab(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'), patch('blackout_tracker.alerts.client.AirAlertsClient.start'):
            window = MainWindow(Path(directory), '6.1')
            try:
                action = next(action for action in window.tray.contextMenu().actions()
                              if action.text() == 'На каву розробнику')
                action.trigger()
                self.assertEqual(window.settings_panel.tabs.currentIndex(), 5)
                self.assertTrue(window.settings_open)
                self.assertEqual(window.settings_panel.about_tabs.currentIndex(), 1)
                self.assertFalse(window.settings_panel.donations.isHidden())
            finally:
                window.audio_player.stop()
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()

    def test_volume_migration_and_invalid_values(self):
        from blackout_tracker.core.settings import normalize_settings
        self.assertEqual(normalize_settings({})['audio_volume'], 100)
        for value in (-1, 101, None, True, '70'):
            self.assertEqual(normalize_settings({'audio_volume': value})['audio_volume'], 100)
        self.assertEqual(normalize_settings({'audio_volume': 0})['audio_volume'], 0)

    def test_intro_selection_updates_player_immediately_and_persists(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'), patch('blackout_tracker.alerts.client.AirAlertsClient.start'):
            window = MainWindow(Path(directory), '6.1')
            try:
                window.settings_panel.ensure_page(3)
                selector = window.settings_panel.audio_intro
                for intro in ('harp', 'none', 'attention', 'message'):
                    selector.setCurrentIndex(selector.findData(intro))
                    self.assertEqual(window.audio_player.intro_id, intro)
                    self.assertEqual(load_settings(Path(directory) / 'settings.json', '6.1')['audio_intro'], intro)
            finally:
                window.audio_player.stop()
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()

    def test_header_separates_minimize_and_exit(self):
        with (tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'),
              patch('blackout_tracker.ui.main_window.QSystemTrayIcon.isSystemTrayAvailable', return_value=True),
              patch.object(QApplication, 'quit') as quit_app):
            window = MainWindow(Path(directory), '6.1')
            try:
                window.reveal_compact()
                window.panel_animation.setCurrentTime(window.panel_animation.duration())
                self.assertLess(window.minimize_button.geometry().right(), window.expand_button.x())
                self.assertLess(window.expand_button.geometry().right(), window.exit_button.x())
                self.assertEqual(window.expand_button.y(), window.exit_button.y())
                QTest.mouseClick(window.minimize_button, Qt.MouseButton.LeftButton)
                window.panel_animation.setCurrentTime(window.panel_animation.duration())
                self.assertTrue(window.isHidden())
                self.assertFalse(window.quitting)
                quit_app.assert_not_called()
                window.reveal_compact()
                window.panel_animation.setCurrentTime(window.panel_animation.duration())
                QTest.mouseClick(window.exit_button, Qt.MouseButton.LeftButton)
                self.assertTrue(window.quitting)
                self.assertTrue(window.isHidden())
                self.assertFalse(window.tick_timer.isActive())
                quit_app.assert_called_once()
            finally:
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()

    def test_repeated_launch_reveals_compact_window(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'), patch('blackout_tracker.ui.main_window.QSystemTrayIcon.isSystemTrayAvailable', return_value=True):
            window = MainWindow(Path(directory), '6.1')
            try:
                for state in ('hidden', 'expanded', 'settings', 'hiding'):
                    if state == 'hidden':
                        window.hide()
                    else:
                        window.toggle_expanded()
                        window.panel_animation.setCurrentTime(260)
                        if state == 'settings':
                            window.configure()
                            window.panel_animation.setCurrentTime(260)
                        elif state == 'hiding':
                            window.hide_to_tray()
                            window.panel_animation.setCurrentTime(130)
                    window.reveal_compact()
                    window.outside_clicks.stop()
                    window.panel_animation.setCurrentTime(260)
                    self.assertTrue(window.isVisible(), state)
                    self.assertFalse(window.expanded, state)
                    self.assertTrue(window.compact_air_alert.isVisible(), state)
                    self.assertFalse(window.details.isAncestorOf(window.compact_air_alert))
                    self.assertFalse(window.settings_open, state)
                    self.assertFalse(window.hiding_to_tray, state)
                    self.assertTrue(window.details.isHidden(), state)
                    self.assertEqual(window.drawer_reveal, 0, state)
            finally:
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()

    def test_overlay_click_toggles_main_window(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'), patch('blackout_tracker.ui.main_window.QSystemTrayIcon.isSystemTrayAvailable', return_value=True):
            window = MainWindow(Path(directory), '6.1')
            try:
                window.hide()
                window.overlay.activated.emit()
                window.outside_clicks.stop()
                window.panel_animation.setCurrentTime(260)
                self.assertTrue(window.isVisible())
                self.assertFalse(window.expanded)
                window.outside_pressed(window.overlay.geometry().center())
                self.assertFalse(window.hiding_to_tray)
                window.overlay.activated.emit()
                window.panel_animation.setCurrentTime(260)
                self.assertTrue(window.isVisible())
                self.assertTrue(window.expanded)
                self.assertFalse(window.details.isHidden())
                window.overlay.activated.emit()
                window.panel_animation.setCurrentTime(260)
                self.assertFalse(window.isVisible())
                window.overlay.activated.emit()
                window.outside_clicks.stop()
                self.assertTrue(window.isVisible())
                self.assertFalse(window.expanded)
            finally:
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()

    def test_taskbar_display_modes_and_activation(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'):
            window = MainWindow(Path(directory), '6.1')
            try:
                window.settings_panel.ensure_page(1)
                selector = window.settings_panel.widget_display
                selector.setCurrentIndex(selector.findData('taskbar'))
                self.assertTrue(window.taskbar_timer.enabled)
                self.assertTrue(window.isMinimized())
                self.assertFalse(window.overlay.isVisible())
                self.assertNotIsInstance(window.taskbar_timer, type(window.overlay))
                self.assertEqual(load_settings(Path(directory) / 'settings.json', '6.1')['overlay_display'], 'taskbar')
                window.showNormal()
                self.app.processEvents()
                window.outside_clicks.stop()
                self.assertFalse(window.isMinimized())
                self.assertFalse(window.expanded)
                window.outside_pressed(QPoint(-10000, -10000))
                self.assertFalse(window.isMinimized())
                window.panel_animation.setCurrentTime(260)
                # Taskbar clicks on the active window arrive as SC_MINIMIZE.
                if os.name == 'nt':
                    import ctypes
                    from ctypes import wintypes
                    message = wintypes.MSG()
                    message.message = 0x0112
                    message.wParam = 0xF020
                    self.assertEqual(window.nativeEvent(b'windows_generic_MSG', ctypes.addressof(message)), (True, 0))
                    self.assertTrue(window.expanded)
                    self.assertFalse(window.isMinimized())
                    window.panel_animation.setCurrentTime(260)
                    window.nativeEvent(b'windows_generic_MSG', ctypes.addressof(message))
                else:
                    window.hide_to_tray()
                self.assertFalse(window.isMinimized())
                window.panel_animation.setCurrentTime(130)
                self.assertGreater(window.panel_height, 0)
                window.panel_animation.setCurrentTime(260)
                self.assertTrue(window.isMinimized())
                self.assertTrue(window.isVisible())
                window.showNormal()
                self.app.processEvents()
                window.outside_clicks.stop()
                window.panel_animation.setCurrentTime(260)
                height = window.panel_height
                self.assertTrue(window.settings_panel.widget_toggle.isChecked())
                window.settings_panel.widget_toggle.click()
                self.assertFalse(window.settings_panel.widget_toggle.isChecked())
                self.assertEqual(window.panel_height, height)
                self.assertFalse(window.isMinimized())
                window.show_overlay()
                self.assertTrue(window.settings_panel.widget_toggle.isChecked())
                self.assertEqual(window.panel_height, height)
                selector.setCurrentIndex(selector.findData('both'))
                self.assertTrue(window.overlay.isVisible())
                window.overlay.dismiss()
                self.assertFalse(window.overlay.isVisible())
                window.show_overlay()
                selector.setCurrentIndex(selector.findData('widget'))
                self.assertTrue(window.overlay.isVisible())
                self.assertFalse(window.taskbar_timer.enabled)
                self.assertEqual(window.windowType(), Qt.WindowType.Tool)
            finally:
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()

    def test_custom_position_persists_and_preset_resets_it(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'):
            windows = []
            try:
                first = MainWindow(Path(directory), '6.1')
                windows.append(first)
                first.save_overlay_coordinates(120, 100)
                first.settings_panel.ensure_page(1)
                first.settings_panel.widget_scale.setValue(150)
                opacity = first.settings_panel.widget_opacity
                self.assertEqual(opacity.value(), 100)
                opacity.setSliderDown(True)
                opacity.setSliderPosition(60)
                self.assertAlmostEqual(first.overlay.windowOpacity(), .6, delta=.005)
                self.assertEqual(first.preferences['overlay_opacity'], 100)
                opacity.setSliderDown(False)
                first.settings_panel.widget_style.setCurrentIndex(first.settings_panel.widget_style.findData('capsule'))
                self.assertEqual(first.overlay.widget_style, 'air_capsule')
                first.settings_panel.widget_air_indicator.click()
                self.assertEqual(first.overlay.widget_style, 'capsule')
                self.assertEqual(first.overlay.timer.font().pixelSize(), 22)
                self.assertEqual(first.settings_panel.position.currentIndex(), -1)
                first.apply_settings(first.settings_panel.values())
                first.overlay.hide()
                second = MainWindow(Path(directory), '6.1')
                windows.append(second)
                self.assertEqual(second.preferences['overlay_coordinates'], [120, 100])
                self.assertEqual(second.preferences['overlay_scale'], 150)
                self.assertAlmostEqual(second.overlay.windowOpacity(), .6, delta=.005)
                self.assertAlmostEqual(second.overlay.ripple.windowOpacity(), .6, delta=.005)
                self.assertEqual(second.preferences['overlay_style'], 'capsule')
                self.assertEqual(second.overlay.widget_style, 'capsule')
                self.assertFalse(second.preferences['overlay_air_indicator'])
                second.settings_panel.ensure_page(1)
                self.assertEqual(second.settings_panel.widget_scale.value(), 150)
                self.assertEqual(second.settings_panel.widget_opacity.value(), 60)
                self.assertEqual(second.overlay.pos(), QPoint(120, 100))
                self.assertEqual(second.settings_panel.position.currentIndex(), -1)
                second.settings_panel.position.setCurrentIndex(0)
                second.settings_panel.position.activated.emit(second.settings_panel.position.currentIndex())
                self.assertIsNone(load_settings(Path(directory) / 'settings.json', '6.1')['overlay_coordinates'])
                second.overlay.position_animation.setCurrentTime(500)
                self.assertNotEqual(second.overlay.pos(), QPoint(120, 100))
            finally:
                for window in windows:
                    window.hide()
                    window.overlay.hide()
                    window.tray.hide()
                    window.deleteLater()

    def test_audio_temporarily_reveals_widget_and_restores_preferences(self):
        from blackout_tracker.audio.player import AudioPlayer
        # Other UI tests can leave previews queued on the shared player.
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'), \
                patch('blackout_tracker.ui.main_window.get_player', return_value=AudioPlayer()):
            window = MainWindow(Path(directory), '6.1')
            try:
                window.widget_manually_enabled = False
                window.preferences['overlay_enabled'] = False
                window.preferences['overlay_display'] = 'both'
                window.tick()
                self.assertFalse(window.overlay.isVisible())
                window.audio_player._set_notification('Увага! Повітряна тривога.')
                window.audio_player._set_activity(True)
                self.assertTrue(window.overlay.isVisible())
                self.assertEqual(window.overlay.timer.text(), 'Увага! Повітряна тривога.')
                self.assertNotIn('Повітряна тривога', window.windowTitle())
                taskbar_title = window.windowTitle()
                window.preferences['overlay_display'] = 'taskbar'
                window.tick()
                self.assertFalse(window.overlay.isVisible())
                self.assertEqual(window.windowTitle(), taskbar_title)
                window.preferences['overlay_display'] = 'both'
                window.tick()
                self.assertEqual(window.overlay.ripple.panel_animation.loopCount(), -1)
                self.assertTrue(window.overlay.ripple.isVisible())
                self.assertFalse(window.preferences['overlay_enabled'])
                window.audio_player._set_activity(False)
                self.assertNotEqual(window.overlay.timer.text(), 'Увага! Повітряна тривога.')
                self.assertFalse(window.overlay.ripple.isVisible())
                self.assertFalse(window.overlay.isVisible())
                self.assertFalse(window.preferences['overlay_enabled'])
            finally:
                window.audio_player._set_activity(False)
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()

    def test_panel_clicks_outside_click_and_reappearance(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(MainWindow, 'refresh'), patch('blackout_tracker.ui.main_window.QSystemTrayIcon.isSystemTrayAvailable', return_value=True):
            window = MainWindow(Path(directory), '6.1')
            try:
                window.show()
                window.outside_clicks.stop()
                self.assertLess(window.panel_height, max(window.main_start_height, window.main_end_height))
                window.panel_animation.setCurrentTime(130)
                self.assertGreater(window.panel_height, 0)
                self.assertLess(window.panel_height, max(window.main_start_height, window.main_end_height))
                window.panel_animation.setCurrentTime(260)
                QTest.mouseClick(window.countdown, Qt.MouseButton.LeftButton)
                self.assertTrue(window.expanded)
                window.panel_animation.setCurrentTime(260)
                self.assertTrue(window.expand_button.expanded)
                self.assertEqual(window.expand_button.toolTip(), 'Згорнути графік')
                for widget in (window.chart, window.update_status_label, window.main_panel, window.details.viewport()):
                    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
                    self.assertFalse(window.expanded)
                    window.panel_animation.setCurrentTime(260)
                    QTest.mouseClick(window.compact_air_alert, Qt.MouseButton.LeftButton)
                    self.assertTrue(window.expanded)
                    window.panel_animation.setCurrentTime(260)
                QTest.mouseClick(window.main_panel, Qt.MouseButton.RightButton)
                QTest.mousePress(window.main_panel, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
                QTest.mouseRelease(window.main_panel, Qt.MouseButton.LeftButton, pos=QPoint(100, 10))
                self.assertTrue(window.expanded)
                QTest.mouseClick(window.expand_button, Qt.MouseButton.LeftButton)
                self.assertFalse(window.expanded)
                window.panel_animation.setCurrentTime(260)
                self.assertFalse(window.expand_button.expanded)
                self.assertEqual(window.expand_button.toolTip(), 'Показати графік')
                QTest.mouseClick(window.expand_button, Qt.MouseButton.LeftButton)
                self.assertTrue(window.expanded)
                window.panel_animation.setCurrentTime(260)
                QTest.mouseClick(window.subtitle, Qt.MouseButton.LeftButton)
                self.assertFalse(window.expanded)
                expanded_height = window.details.height()
                self.assertTrue(window.details.isVisible())
                window.panel_animation.setCurrentTime(130)
                self.app.processEvents()
                self.assertTrue(window.details.isVisible())
                self.assertLess(window.details.height(), expanded_height)
                collapsed_target = window.main_end_height
                window.update_content_height()
                self.assertEqual(window.main_end_height, collapsed_target)
                # Reverse midway: content must remain visible without a flash.
                window.toggle_expanded()
                self.assertTrue(window.details.isVisible())
                window.panel_animation.setCurrentTime(260)
                window.toggle_expanded()
                window.panel_animation.setCurrentTime(259)
                self.app.processEvents()
                self.assertTrue(window.details.isVisible())
                self.assertLessEqual(window.details.height(), 1)
                window.panel_animation.setCurrentTime(260)
                self.assertTrue(window.details.isHidden())
                self.assertTrue(window.overlay.isVisible())
                self.assertEqual(window.preferences['overlay_position'], 'bottom')
                QTest.mouseClick(window.widget_button, Qt.MouseButton.LeftButton)
                self.assertFalse(window.expanded)
                self.assertFalse(window.overlay.isVisible())
                self.assertFalse(load_settings(Path(directory) / 'settings.json', '6.1')['overlay_enabled'])
                window.widget_button.click()
                self.assertTrue(load_settings(Path(directory) / 'settings.json', '6.1')['overlay_enabled'])
                self.assertFalse(window.expanded)
                self.assertTrue(window.overlay.isVisible())
                window.overlay.hide()
                window.dismiss_overlay()
                window.settings_panel.ensure_page(1)
                window.settings_panel.position.setCurrentIndex(0)
                self.assertTrue(window.overlay.isVisible())
                self.assertEqual(load_settings(Path(directory) / 'settings.json', '6.1')['overlay_position'], window.settings_panel.position.currentData())
                window.overlay.hide()
                window.dismiss_overlay()
                window.settings_panel.position.activated.emit(0)
                self.assertTrue(window.overlay.isVisible())
                window.configure()
                window.panel_animation.setCurrentTime(260)
                window.outside_pressed(window.settings_panel.mapToGlobal(QPoint(20, 20)))
                self.assertTrue(window.isVisible())
                window.outside_pressed(QPoint(-10000, -10000))
                self.assertTrue(window.isVisible())
                window.panel_animation.setCurrentTime(130)
                self.assertGreater(window.panel_height, 0)
                self.assertLess(window.panel_height, max(window.main_start_height, window.main_end_height))
                window.panel_animation.setCurrentTime(260)
                self.assertFalse(window.isVisible())
                self.assertFalse(window.settings_open)
                self.assertFalse(window.expanded)
                window.reveal()
                window.outside_clicks.stop()
                self.assertTrue(window.isVisible())
                self.assertLess(window.panel_height, max(window.main_start_height, window.main_end_height))
                window.panel_animation.setCurrentTime(260)
                self.assertEqual(window.main_panel.height(), window.main_end_height)
                window.toggle_expanded()
                window.panel_animation.setCurrentTime(260)
                window.close()
                self.assertTrue(window.hiding_to_tray)
                window.panel_animation.setCurrentTime(130)
                height = window.panel_height
                window.hide_to_tray()
                self.assertEqual(window.panel_height, height)
                window.reveal()
                self.assertFalse(window.hiding_to_tray)
                window.panel_animation.setCurrentTime(260)
                self.assertTrue(window.isVisible())
                self.assertEqual(window.main_panel.height(), window.main_end_height)
                window.close()
                window.panel_animation.setCurrentTime(260)
                self.assertFalse(window.isVisible())
            finally:
                window.hide()
                window.overlay.hide()
                window.tray.hide()
                window.deleteLater()
