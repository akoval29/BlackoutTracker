import hashlib
import json
import time
from datetime import datetime
from blackout_tracker.power.schedule import KYIV_TIMEZONE
from blackout_tracker.services.regional_data import iso, scoped_alerts, slots
from blackout_tracker.services.network_monitor import NetworkMonitor
import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QObject
from blackout_tracker.services.realtime import LiveUpdates, RevisionStream
from blackout_tracker.alerts.client import DEFAULT_ENDPOINT, AirAlertsClient


class RealtimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        from PySide6.QtCore import QEvent
        for obj in self.objects:
            obj.deleteLater()
            self.app.sendPostedEvents(obj, QEvent.Type.DeferredDelete)

    def setUp(self):
        self.objects = []


        self.w = w = QObject()
        self.objects.append(w)
        w.network_monitor = NetworkMonitor(w)
        w.quitting = w.offline = False
        w.connectivity = Mock()
        w.connectivity.enabled.return_value = True
        w.preferences = {'alert_location_uid': '721', 'operator': 'test'}
        w.region, w.group = 'kyiv-region', '6.1'
        w.schedule_worker = w.schedule = None
        w.air_client = AirAlertsClient(DEFAULT_ENDPOINT, w)
        w.air_client.select('721')
        w.air_client.refresh = Mock()
        w.refresh_automatically = Mock()
        w.received = lambda payload: setattr(w, 'schedule', payload)
        with patch.object(RevisionStream, 'open'):
            self.live = LiveUpdates(w)
        self.stamp = int(time.time() * 1000) - 2000
        self.air = ['14', 'N', []]
        self.power = [w.region, str(datetime.now(KYIV_TIMEZONE).date()), iso(self.stamp),
                      [['test', False, [['6.1', '0123' * 6, None]]]]]

    def pair(self, key, data, offset=0):
        raw = json.dumps(data)
        digest = hashlib.sha256(raw.encode()).hexdigest()[:24]
        return {key: raw, key + 'h': f'{self.stamp + offset}.{digest}'}

    def test_split_events_heartbeat_replay_and_timeout(self):
        live, w = self.live, self.w
        self.assertEqual(live.stream.root, '14')
        tree = {**self.pair('a', self.air), **self.pair('p', self.power)}
        packet = json.dumps(dict(path='/', data=tree)).encode()
        for byte in b'event: put\r\ndata: ' + packet + b'\r\n\r\nevent: keep-alive\ndata: null\n\n':
            live.stream.feed(bytes([byte]))
        self.assertEqual(live.accepted, dict(a=self.stamp, p=self.stamp))
        self.assertTrue(live.power_timeout.isActive())
        self.assertEqual(w.schedule['days'][0]['intervals'][0], [60, 150, 'off'])
        heartbeat = self.pair('a', self.air, 1000)['ah']
        for path, data in [('/ah', heartbeat), ('/', {'ah': tree['ah']})]:
            live.stream.feed(b'event: patch\ndata: ' + json.dumps(dict(path=path, data=data)).encode() + b'\n\n')
        self.assertEqual(live.accepted, dict(a=self.stamp + 1000, p=self.stamp))
        live.fallback()
        w.air_client.refresh.assert_not_called()
        w.refresh_automatically.assert_not_called()
        live.accepted['p'] -= 421000
        live.fallback()
        w.refresh_automatically.assert_called_once()
        with self.assertRaises(ValueError):
            live.stream.feed(b'event: cancel\ndata: null\n\n')

    def test_missing_stream_and_disabled(self):
        self.live.fallback()
        self.w.air_client.refresh.assert_called_once()
        self.w.refresh_automatically.assert_called_once()
        self.w.connectivity.enabled.return_value = False
        self.live.configure()
        self.assertFalse(self.w.air_client.regional)
        self.assertFalse(self.live.enabled)
        self.assertFalse(self.live.watchdog.isActive())

    def test_invalid_clear_clock_and_expiry(self):
        live = self.live
        active = ['14', 'Y', [['14', '14', 'red', iso(self.stamp), [['missile', None]]]]]
        live.stream.tree = self.pair('a', active)
        live.consume()
        live.stream.tree['a'] = json.dumps(self.air)
        live.consume()
        self.assertTrue(live.resync.isActive())
        for offset in (-40000, 4000):
            live.stream.tree = self.pair('a', self.air, offset)
            live.consume()
            self.assertTrue(self.w.air_client.cached['alerts'])
        self.assertTrue(live.clock_wait.isActive())
        live.stream.tree = self.pair('a', self.air, 1000)
        live.consume()
        self.assertEqual(self.w.air_client.cached['alerts'], [])

    def test_scope_and_slots(self):
        with self.assertRaises(ValueError):
            scoped_alerts(['14', 'N', [['unknown', None, None, iso(self.stamp), []]]], self.stamp, '721')
        with self.assertRaises(ValueError):
            scoped_alerts(['15', 'N', []], self.stamp, '721')
        with self.assertRaises(ValueError):
            slots('0' * 23)
        self.assertEqual(slots('0123' * 6)[:4], ['on', 'off', 'first-half-off', 'second-half-off'])

    def test_probes_resume_without_live_data(self):
        monitor = self.w.network_monitor
        monitor.refresh = Mock()
        monitor.state = 'online'
        monitor.last_probe = monitor.live_seen = time.monotonic()
        monitor.periodic()
        monitor.refresh.assert_not_called()
        monitor.live_seen -= 41
        monitor.periodic()
        monitor.refresh.assert_called_once()
