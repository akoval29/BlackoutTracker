import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from blackout_tracker.platform_windows.outside_click_monitor import OutsideClickMonitor
from blackout_tracker.ui.main_window import MainWindow


class MouseState:
    def __init__(self, native_point):
        self.native_point = native_point
        self.down = set()

    def GetAsyncKeyState(self, key):
        return 0x8000 if key in self.down else 0

    def GetCursorPos(self, pointer):
        pointer._obj.x = self.native_point.x()
        pointer._obj.y = self.native_point.y()
        return True


class OutsideClickTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_press_emits_qt_coordinates_once_per_edge(self):
        monitor = OutsideClickMonitor()
        mouse = MouseState(QPoint(1500, 900))
        monitor.user32 = mouse
        received = []
        monitor.pressed.connect(received.append)
        with patch('blackout_tracker.platform_windows.outside_click_monitor.QCursor', create=True) as cursor:
            cursor.pos.return_value = QPoint(1000, 600)
            mouse.down = {1}
            monitor.poll()
            monitor.poll()
            self.assertEqual(received, [QPoint(1000, 600)])
            mouse.down.clear()
            monitor.poll()
            # A different monitor may have a negative origin and its own DPI.
            cursor.pos.return_value = QPoint(-900, 400)
            mouse.down = {2}
            monitor.poll()
            self.assertEqual(received[-1], QPoint(-900, 400))
        monitor.deleteLater()

    def test_scaled_inside_clicks_expand_but_outside_still_hides(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(MainWindow, 'refresh'), patch('blackout_tracker.ui.main_window.QSystemTrayIcon.isSystemTrayAvailable', return_value=True):
            window = MainWindow(Path(folder), '6.1')
            window.tick_timer.stop()
            try:
                window.show()
                window.outside_clicks.stop()
                window.panel_animation.setCurrentTime(260)
                mouse = MouseState(QPoint(3000, 2000))
                monitor = window.outside_clicks
                monitor.user32 = mouse
                monitor.down.clear()
                with patch('blackout_tracker.platform_windows.outside_click_monitor.QCursor', create=True) as cursor:
                    for widget in (window.countdown, window.expand_button):
                        cursor.pos.return_value = widget.mapToGlobal(widget.rect().center())
                        mouse.down = {1}
                        monitor.poll()
                        self.assertFalse(window.hiding_to_tray)
                        QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
                        window.panel_animation.setCurrentTime(260)
                        self.assertTrue(window.expanded)
                        self.assertTrue(window.isVisible())
                        mouse.down.clear()
                        monitor.poll()
                        window.toggle_expanded()
                        window.panel_animation.setCurrentTime(260)
                    cursor.pos.return_value = QPoint(-10000, -10000)
                    mouse.down = {1}
                    monitor.poll()
                    self.assertTrue(window.hiding_to_tray)
                    window.panel_animation.setCurrentTime(260)
                    self.assertFalse(window.isVisible())
            finally:
                window.outside_clicks.stop()
                window.poll_timer.stop()
                window.overlay.hide()
                window.tray.hide()
                window.hide()
                window.deleteLater()
