"""One regional Firebase stream, with independent freshness checks and HTTPS fallback."""
import json
import random
import time
from datetime import datetime

from blackout_tracker.alerts.locations import location_path
from blackout_tracker.alerts.state import FRESH_SECONDS, timestamp
from blackout_tracker.power.regions import location_for_region
from blackout_tracker.power.schedule import KYIV_TIMEZONE, is_schedule_fresh
from blackout_tracker.services.regional_data import verified, scoped_alerts, scoped_power

from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Qt
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

from blackout_tracker.alerts.client import DEFAULT_ENDPOINT


LIVE_URL = 'https://portfolio-8227c-default-rtdb.europe-west1.firebasedatabase.app/bt/v2/regions/r{}.json'


class RevisionStream(QObject):
    changed = Signal()
    disconnected = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.reply = None
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.open)
        self.delay = 1
        self.buffer = bytearray()
        self.lines = []
        self.tree = {}
        self.root = None

    def open(self):
        if self.reply is not None or not self.root:
            return
        self.retry.stop()
        self.buffer.clear()
        self.lines.clear()
        request = QNetworkRequest(QUrl(LIVE_URL.format(self.root)))
        request.setRawHeader(b'Accept', b'text/event-stream')
        request.setRawHeader(b'Accept-Encoding', b'identity')
        request.setTransferTimeout(60000)
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        self.reply = self.network.get(request)
        self.reply.setReadBufferSize(16384)
        self.reply.readyRead.connect(self.read)
        self.reply.finished.connect(self.finished)

    def stop(self):
        self.retry.stop()
        self.tree.clear()
        self.delay = 1
        reply, self.reply = self.reply, None
        if reply is not None:
            reply.abort()
            reply.deleteLater()

    def finished(self):
        if self.reply is None or self.sender() != self.reply:
            return
        self.reply.deleteLater()
        self.reply = None
        self.retry.start(self.delay * 1000 + random.randrange(500))
        self.delay = min(60, self.delay * 2)
        self.disconnected.emit()

    def read(self):
        reply = self.reply
        if reply is None or self.sender() != reply:
            return
        if reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) != 200:
            reply.readAll()
            return
        try:
            self.feed(bytes(reply.readAll()))
        except (ValueError, RecursionError):
            reply.abort()

    def feed(self, chunk):
        self.buffer.extend(chunk)
        while b'\n' in self.buffer:
            line, _, self.buffer = self.buffer.partition(b'\n')
            line = bytes(line).rstrip(b'\r')
            if len(line) > 1048576 or len(self.lines) > 16:
                raise ValueError('Oversized event')
            if line:
                self.lines.append(line)
                continue
            lines, self.lines = self.lines, []
            kind = next((s[6:].strip() for s in lines if s.startswith(b'event:')), None)
            if kind in (b'cancel', b'auth_revoked'):
                raise ValueError('Stream closed')
            if kind not in (b'put', b'patch'):
                continue
            packet = json.loads(b'\n'.join(s[5:] for s in lines if s.startswith(b'data:')))
            if not isinstance(packet, dict):
                raise ValueError('Invalid event')
            path, data = packet.get('path'), packet.get('data')
            if path == '/':
                if kind == b'put':
                    self.tree.clear()
                if data is None:
                    data = {}
                if not isinstance(data, dict):
                    raise ValueError('Bad regional root')
                self.tree.update({k: v for k, v in data.items() if k in ('a', 'ah', 'p', 'ph')})
            elif path in ('/a', '/ah', '/p', '/ph'):
                self.tree[path[1:]] = data
            else:
                continue
            self.delay = 1
            self.changed.emit()
        if len(self.buffer) > 1048576:
            raise ValueError('Oversized event')


class LiveUpdates(QObject):
    """Heartbeats can renew only a matching, validated regional snapshot."""
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.stream = RevisionStream(self)
        self.stream.changed.connect(self.consume)
        self.stream.disconnected.connect(self.disconnected)
        self.clock_wait = QTimer(self)
        self.clock_wait.setTimerType(Qt.TimerType.PreciseTimer)
        self.clock_wait.setSingleShot(True)
        self.clock_wait.timeout.connect(self.consume)
        self.watchdog = QTimer(self)
        self.watchdog.setSingleShot(True)
        self.watchdog.timeout.connect(self.fallback)
        self.power_timeout = QTimer(self)
        self.power_timeout.setSingleShot(True)
        self.power_timeout.setTimerType(Qt.TimerType.PreciseTimer)
        self.power_timeout.timeout.connect(self.fallback)
        self.resync = QTimer(self)
        self.resync.setSingleShot(True)
        self.resync.timeout.connect(self.check_pair)
        self.last_resync = -60
        self.accepted = {}
        self.selection = None
        self.enabled = set()
        self.last_disconnect = -60
        self.last_power_attempt = -600
        self.configure()

    def configure(self):
        w = self.window
        uid = w.preferences.get('alert_location_uid')
        alerts = w.connectivity.enabled('alerts') and w.air_client.endpoint == DEFAULT_ENDPOINT
        power = w.connectivity.enabled('schedule')
        root = location_path(uid)[0] if alerts and location_path(uid) else location_for_region(w.region)
        selection = (root, uid, w.region, w.preferences.get('operator'), w.group, alerts, power)
        if self.selection == selection:
            return
        self.selection = selection
        self.enabled = set()
        if alerts and root:
            self.enabled.add('a')
        if power and root and root == location_for_region(w.region):
            self.enabled.add('p')
        w.air_client.regional = 'a' in self.enabled
        self.accepted.clear()
        self.last_power_attempt = -600
        self.clock_wait.stop()
        self.watchdog.stop()
        self.power_timeout.stop()
        self.resync.stop()
        if self.stream.root != root or not self.enabled:
            self.stream.stop()
        self.stream.root = root
        if self.enabled:
            self.watchdog.start(5500 + random.randrange(1500))
            self.stream.open()
            self.consume()

    def check_pair(self):
        # A multi-path update can arrive as separate child events.
        for key in self.enabled:
            if key not in self.stream.tree and key + 'h' not in self.stream.tree:
                continue
            try:
                verified(self.stream.tree, key)
            except (KeyError, ValueError, TypeError, RecursionError):
                if time.monotonic() - self.last_resync >= 60:
                    self.last_resync = time.monotonic()
                    self.stream.stop()
                    self.stream.open()
                    self.fallback()
                return

    def disconnected(self):
        monitor = self.window.network_monitor
        now = time.monotonic()
        if now - self.last_disconnect >= 30 and monitor.enabled and not monitor.busy and not monitor.failures:
            self.last_disconnect = now
            monitor.refresh()
        if not self.watchdog.isActive():
            self.watchdog.start(5000 + random.randrange(2500))

    def fallback(self):
        w = self.window
        if w.quitting:
            return
        if 'a' in self.enabled:
            w.air_client.poll()
        if 'p' in self.enabled and not self.power_current() and time.monotonic() - self.last_power_attempt > 60:
            self.last_power_attempt = time.monotonic()
            w.refresh_automatically()

    def power_current(self):
        w = self.window
        return ('p' in self.enabled and 'p' in self.accepted and not w.offline
                and time.time() - self.accepted['p'] / 1000 < 420
                and is_schedule_fresh(w.schedule, datetime.now(KYIV_TIMEZONE)))

    def consume(self):
        w = self.window
        if w.quitting:
            return
        for key in ('a', 'p'):
            if key not in self.enabled:
                continue
            try:
                stamp, data = verified(self.stream.tree, key)
            except (KeyError, ValueError, TypeError, RecursionError):
                if not self.resync.isActive():
                    self.resync.start(1000)
                continue
            try:
                if stamp <= self.accepted.get(key, 0):
                    continue
                age = time.time() - stamp / 1000
                if -5 <= age < 0:
                    delay = int(-age * 1000) + 5
                    if not self.clock_wait.isActive() or self.clock_wait.remainingTime() > delay:
                        self.clock_wait.start(delay)
                    continue
                if age < 0 or age >= (FRESH_SECONDS if key == 'a' else 420):
                    continue
                if key == 'a':
                    payload = scoped_alerts(data, stamp, w.air_client.uid)
                else:
                    payload = scoped_power(data, stamp, w.region, w.preferences.get('operator'), w.group)
                    if not is_schedule_fresh(payload, datetime.now(KYIV_TIMEZONE)):
                        continue
            except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError):
                continue
            if key == 'a':
                if not w.air_client.accept_stream(payload, stamp):
                    continue
            else:
                if w.schedule_worker is not None:
                    continue
                if w.schedule and any(timestamp(payload[f]) < timestamp(w.schedule[f]) for f in ('updated', 'checked')):
                    continue
                w.received(payload)
                self.power_timeout.start(int((420 - age) * 1000) + 1000 + random.randrange(5000))
            self.accepted[key] = stamp
            if age <= 35:
                w.network_monitor.live_seen = time.monotonic()

    def stop(self):
        self.enabled.clear()
        self.power_timeout.stop()
        self.resync.stop()
        self.clock_wait.stop()
        self.watchdog.stop()
        self.stream.stop()
