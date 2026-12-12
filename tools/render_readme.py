"""Render README screenshots from real widgets and isolated demonstration data."""
import json
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from PySide6.QtCore import QRect
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from blackout_tracker.alerts.client import AirAlertsClient
from blackout_tracker.alerts.locations import LOCATIONS
from blackout_tracker.power.regions import location_for_region
from blackout_tracker.power.schedule import KYIV_TIMEZONE, parse_schedule_response
from blackout_tracker.ui.main_window import MainWindow
from blackout_tracker.ui.theme import APP_STYLESHEET


def main():
    app = QApplication([])
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
    app.setFont(QFont('Segoe UI', 10))
    app.setStyle('Fusion')
    app.setStyleSheet(APP_STYLESHEET)
    output = Path('docs/images')
    output.mkdir(parents=True, exist_ok=True)
    now = datetime(2026, 11, 25, 10, 0, tzinfo=KYIV_TIMEZONE)
    uid = location_for_region('kyiv-region')
    folder = Path('build/readme') / uuid4().hex
    folder.mkdir(parents=True)
    with patch.object(MainWindow, 'refresh'), \
            patch.object(AirAlertsClient, 'start'), \
            patch('blackout_tracker.services.toast_queue.EventToast.enqueue'), \
            patch('PySide6.QtGui.QScreen.availableGeometry', return_value=QRect(0, 0, 1600, 1000)), \
            patch('blackout_tracker.ui.main_window.QSystemTrayIcon.show'), \
            patch('blackout_tracker.ui.main_window.datetime', wraps=datetime) as clock, \
            patch('blackout_tracker.alerts.state.datetime', wraps=datetime) as alert_clock:
        clock.now.return_value = alert_clock.now.return_value = now
        (folder / 'settings.json').write_text(json.dumps({
            'region': 'kyiv-region', 'group': '6.1', 'alert_location_uid': uid,
            'audio_language': 'none', 'overlay_enabled': False,
        }), encoding='utf-8')
        window = MainWindow(folder, '6.1')
        window.tick_timer.stop()
        window.air_timer.stop()
        window.poll_timer.stop()
        schedule = parse_schedule_response(json.loads(
            Path('tests/fixtures/kyiv-region.json').read_text(encoding='utf-8')), '6.1')
        schedule['checked'] = schedule['updated'] = now.isoformat()
        schedule['operator'] = window.preferences['operator']
        window.received(schedule)
        assert window.schedule is schedule
        window.air_payload = {
            'schemaVersion': 3, 'locationUid': uid, 'available': True,
            'detailsAvailable': True, 'stale': False, 'fetchedAt': now.isoformat(),
            'regions': [{'name': LOCATIONS[uid]['name'], 'status': 'R'}],
            'alerts': [{'location_uid': uid, 'alert_type': 'air_raid',
                        'started_at': now.replace(hour=9, minute=42).isoformat(),
                        'alert_level': 'red'}],
        }
        window.update_air_alerts()
        window.show()

        def capture(name, drawer=False):
            QTest.qWait(500)
            app.processEvents()
            rect = window.main_panel.geometry()
            if drawer:
                rect = rect.united(window.drawer_clip.geometry())
            assert window.grab(QRect(rect)).save(str(output / name))

        capture('compact-alerts.png')
        window.toggle_expanded()
        capture('schedule.png')
        window.configure()
        capture('location.png', drawer=True)
        window.close_settings()
        QTest.qWait(400)
        window.show_journal()
        capture('journal.png', drawer=True)
        window.air_client.stop()
        window.tray.hide()
        window.hide()
        window.overlay.hide()
    print('README screenshots saved to docs/images')


if __name__ == '__main__':
    main()
