import unittest
from unittest.mock import Mock, patch
from blackout_tracker.platform_windows.topmost import restore_topmost


class TopmostTests(unittest.TestCase):
    def test_reasserts_z_order_even_if_native_flag_is_still_set(self):
        user32 = Mock()
        user32.GetWindowLongW.return_value = 0x00000008
        with patch('blackout_tracker.platform_windows.topmost.sys.platform', 'win32'), \
                patch('blackout_tracker.platform_windows.topmost.ctypes.WinDLL', return_value=user32, create=True):
            restore_topmost(123)
            restore_topmost(123)
        self.assertEqual(user32.SetWindowPos.call_count, 2)
        args = user32.SetWindowPos.call_args.args
        self.assertEqual(args[0], 123)
        self.assertEqual(args[2:6], (0, 0, 0, 0))
        self.assertTrue(args[6] & 0x0010)  # SWP_NOACTIVATE
        self.assertTrue(args[6] & 0x0001)  # SWP_NOSIZE
        self.assertTrue(args[6] & 0x0002)  # SWP_NOMOVE
        self.assertFalse(args[6] & 0x0004)  # Must update Z order.
        self.assertFalse(args[6] & 0x0040)  # Must not show a hidden window.
