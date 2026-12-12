import unittest
from PySide6.QtWidgets import QApplication
from blackout_tracker.ui.components.toggle_switch import ToggleSwitch


class ToggleAnimationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_animation_reverses_from_current_position_and_hidden_state_snaps(self):
        switch = ToggleSwitch('Тест')
        switch.show()
        self.app.processEvents()
        try:
            switch.setChecked(True)
            switch.animation.setCurrentTime(90)
            self.assertAlmostEqual(switch._position, 0.5)
            switch.setChecked(False)
            self.assertAlmostEqual(switch.animation.startValue(), 0.5)
            switch.animation.setCurrentTime(180)
            self.assertEqual(switch._position, 0)
            switch.hide()
            switch.setChecked(True)
            self.assertEqual(switch._position, 1)
            switch.show()
            self.assertEqual(switch._position, 1)
            switch.blockSignals(True)
            switch.setChecked(False)
            switch.blockSignals(False)
            switch.animation.setCurrentTime(180)
            self.assertEqual(switch._position, 0)
        finally:
            switch.close()
