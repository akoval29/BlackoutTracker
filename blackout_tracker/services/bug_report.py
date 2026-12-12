"""Local, explicitly collected diagnostics. No network or personal-file scanning."""
import json
import platform
import sys
import uuid
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from PySide6.QtCore import qVersion
from PySide6.QtWidgets import QApplication
from blackout_tracker.core.version import VERSION


def window_state(window):
    result = {'visible': window.isVisible(), 'minimized': window.isMinimized(),
              'qt_flags': int(window.windowFlags()),
              'geometry': window.geometry().getRect()}
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL('user32', use_last_error=True)
        get_style = api.GetWindowLongW
        get_style.argtypes = [wintypes.HWND, ctypes.c_int]
        get_style.restype = wintypes.LONG
        handle = int(window.winId())
        style = get_style(handle, -20)
        result['native_extended_style'] = style
        result['app_window'] = bool(style & 0x40000)
        result['tool_window'] = bool(style & 0x80)
        result['topmost'] = bool(style & 0x8)
    return result


def collect_diagnostics(main):
    preferences = main.preferences
    keys = ('overlay_enabled', 'overlay_display', 'overlay_position', 'overlay_coordinates',
            'overlay_style', 'overlay_scale', 'overlay_topmost', 'refresh_minutes',
            'audio_language', 'notify_5_minutes', 'notify_10_minutes', 'toasts_enabled')
    binary_hash = None
    if getattr(sys, 'frozen', False):
        with Path(sys.executable).open('rb') as binary:
            binary_hash = hashlib.file_digest(binary, 'sha256').hexdigest()
    return {
        'collected_at': datetime.now(timezone.utc).isoformat(),
        'app': {'version': VERSION, 'packaged': bool(getattr(sys, 'frozen', False)),
                'executable_sha256': binary_hash,
                'python': platform.python_version(), 'qt': qVersion()},
        'system': {'os': platform.system(), 'release': platform.release(),
                   'version': platform.version(), 'architecture': platform.machine()},
        'screens': [{'geometry': screen.geometry().getRect(),
                     'available_geometry': screen.availableGeometry().getRect(),
                     'logical_dpi': screen.logicalDotsPerInch(),
                     'device_pixel_ratio': screen.devicePixelRatio(),
                     'primary': screen == QApplication.primaryScreen()}
                    for screen in QApplication.screens()],
        'settings': {key: preferences.get(key) for key in keys},
        'main_window': window_state(main), 'overlay_window': window_state(main.overlay),
        'taskbar': {'requested_enabled': main.taskbar_timer.enabled,
                    'button_creation_confirmed': None},
        'runtime': {'offline': main.offline, 'schedule_loaded': bool(main.schedule),
                    'audio_active': main.audio_active},
        'limitations': ['Taskbar button visibility is not independently confirmed.',
                        'Historical technical error logging is not available in this report.'],
    }


def make_report(email, description, diagnostics, report_id=None):
    return {'schema_version': 1, 'report_id': report_id or str(uuid.uuid4()),
            'created_at': datetime.now(timezone.utc).isoformat(),
            'email': email.strip() or None, 'description': description.strip(),
            'diagnostics': diagnostics}


def report_json(report):
    return json.dumps(report, ensure_ascii=False, indent=2)
