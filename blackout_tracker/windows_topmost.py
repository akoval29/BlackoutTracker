"""Restore a lost Windows topmost flag without activating or moving a window."""
import sys
import ctypes
from ctypes import wintypes


def restore_topmost(handle):
    if sys.platform != 'win32':
        return
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    get_style = user32.GetWindowLongW
    get_style.argtypes = [wintypes.HWND, ctypes.c_int]
    get_style.restype = wintypes.LONG
    if get_style(handle, -20) & 0x00000008:  # GWL_EXSTYLE / WS_EX_TOPMOST
        return
    set_position = user32.SetWindowPos
    set_position.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                            ctypes.c_int, ctypes.c_int, wintypes.UINT]
    set_position.restype = wintypes.BOOL
    # HWND_TOPMOST; no move, resize, activation or owner reordering.
    set_position(handle, wintypes.HWND(-1), 0, 0, 0, 0, 0x0013 | 0x0200)
