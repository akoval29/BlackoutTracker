"""Run with python -m tools.benchmark_ui. Each sample uses a fresh Qt process."""
import time

START = time.perf_counter()
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from unittest.mock import patch


def sample():
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QWidget
    from blackout_tracker.ui.main_window import MainWindow
    from blackout_tracker.ui.theme import APP_STYLESHEET
    from blackout_tracker.services.network_monitor import NetworkMonitor
    from blackout_tracker.alerts.client import AirAlertsClient

    app = QApplication([])
    app.setStyle('Fusion')
    app.setStyleSheet(APP_STYLESHEET)
    with tempfile.TemporaryDirectory() as folder, patch.object(MainWindow, 'refresh'), \
            patch.object(NetworkMonitor, 'start'), patch.object(AirAlertsClient, 'start'), \
            patch.object(QSystemTrayIcon, 'show'):
        path = Path(folder)
        (path / 'settings.json').write_text(json.dumps(dict(
            group='6.1', region='kyiv-region', audio_language='none', overlay_enabled=False)))
        start = time.perf_counter()
        window = MainWindow(path, '6.1')
        created = time.perf_counter()
        window.show()
        app.processEvents()
        shown = time.perf_counter()
        window.tick_timer.stop()
        window.air_timer.stop()
        window.outside_clicks.stop()
        panel = window.settings_panel
        result = dict(first_show_ms=(shown-START)*1000, constructor_ms=(created-start)*1000,
                      settings_widgets=len(panel.findChildren(QWidget)), pages=len(panel.section_cards))
        if sys.platform == 'win32':
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD),
                            ('peak', ctypes.c_size_t), ('working', ctypes.c_size_t),
                            ('other', ctypes.c_size_t * 6)]

            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(counters), counters.cb):
                result['working_set_mib'] = counters.working / 2**20
        for mode in ('visible', 'tray'):
            if mode == 'tray':
                window.hide()
            samples = []
            cpu = time.process_time()
            for _ in range(1000):
                start = time.perf_counter()
                window._periodic_tick()
                window.update_air_alerts()
                app.processEvents()
                samples.append((time.perf_counter()-start)*1000)
            result[mode+'_cpu_ms_per_1000_cycles'] = (time.process_time()-cpu)*1000
            result[mode+'_cycle_ms'] = median(samples)
        window.show()
        app.processEvents()
        start = time.perf_counter()
        window.configure()
        app.processEvents()
        result['first_settings_ms'] = (time.perf_counter()-start)*1000
        window.quit_app()
        window.air_client.stop()
        return result


if __name__ == '__main__':
    if '--sample' in sys.argv:
        print(json.dumps(sample()))
    else:
        runs = [json.loads(subprocess.check_output(
            [sys.executable, '-m', 'tools.benchmark_ui', '--sample'], timeout=30)) for _ in range(3)]
        print(json.dumps({k: round(median(r[k] for r in runs), 3) for k in runs[0]}, indent=2))
