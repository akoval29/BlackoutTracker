"""Reassert Windows topmost placement without activating or moving a window."""
import sys
import ctypes
from ctypes import wintypes

TOPMOST_CHECK_INTERVAL_MS = 5 * 60_000

def restore_topmost(handle):
    if sys.platform != 'win32':
        return
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    # WS_EX_TOPMOST may still be set while another topmost window covers us.
    # Reassert the Z order as well as the flag, rather than checking the bit only.
    set_position = user32.SetWindowPos
    set_position.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                            ctypes.c_int, ctypes.c_int, wintypes.UINT]
    set_position.restype = wintypes.BOOL
    # HWND_TOPMOST; no move, resize, activation or owner reordering.
    set_position(handle, wintypes.HWND(-1), 0, 0, 0, 0, 0x0013 | 0x0200)
