"""Read-only packaged HTTPS smoke test; never changes user data or plays alerts."""
import json
from pathlib import Path
from PySide6.QtCore import QTimer
from blackout_tracker.air_alerts_client import AirAlertsClient, DEFAULT_ENDPOINT


def run_check(app, report_path):
    client = AirAlertsClient(DEFAULT_ENDPOINT)
    client.select('31')
    report = {'ok': False, 'error': 'timeout'}

    def received(payload):
        report.clear()
        report.update(ok=isinstance(payload, dict) and payload.get('schemaVersion') == 3
                      and payload.get('locationUid') == '31'
                      and payload.get('available') is True and payload.get('detailsAvailable') is True
                      and payload.get('stale') is False)
        if isinstance(payload, dict):
            report.update(fetchedAt=payload.get('fetchedAt'), regions=len(payload.get('regions') or []),
                          alerts=len(payload.get('alerts') or []))
        app.quit()

    client.received.connect(received)
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(app.quit)
    deadline.start(45000)
    client.start()
    app.exec()
    deadline.stop()
    client.stop()
    destination = Path(report_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2), encoding='utf-8')
    return 0 if report['ok'] else 1
