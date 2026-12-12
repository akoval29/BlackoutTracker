"""Async scoped proxy client with gzip and freshness-aware ETag revalidation."""
import json
import time
import zlib
from PySide6.QtCore import QObject, Signal, QTimer, QUrl, QUrlQuery, Qt
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from blackout_tracker.alerts.locations import LOCATIONS
from blackout_tracker.alerts.state import timestamp
from blackout_tracker.core.refresh_policy import ALERT_REFRESH_SECONDS, ALERT_MANUAL_COOLDOWN_SECONDS

DEFAULT_ENDPOINT = 'https://europe-west1-niderlands-3bd21.cloudfunctions.net/BTGetAirAlerts'


class AirAlertsClient(QObject):
    started = Signal(bool)
    received = Signal(object)

    def __init__(self, endpoint='', parent=None):
        super().__init__(parent)
        self.endpoint = endpoint
        self.network = QNetworkAccessManager(self)
        self.reply = None
        self.retry_at = 0
        self.next_request_at = 0
        self.next_manual_request_at = 0
        self.uid = None
        self.request_uid = None
        self.cached = None
        self.attempt_completed = False
        self.etag = None
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(ALERT_REFRESH_SECONDS * 1000)
        self.timer.timeout.connect(self.refresh)

    def start(self):
        if self.endpoint:
            self.timer.start()
            self.refresh()

    def select(self, uid):
        uid = uid if isinstance(uid, str) and uid in LOCATIONS else None
        if uid == self.uid:
            return
        self.uid = uid
        self.attempt_completed = False
        self.cached = self.etag = None
        self.received.emit(None)
        if self.reply is not None:
            self.reply.abort()
        if self.timer.isActive():
            self.refresh()

    def refresh(self):
        self._refresh(manual=False)

    def refresh_manually(self):
        self._refresh(manual=True)

    def _refresh(self, manual):
        deadline = self.next_manual_request_at if manual else self.next_request_at
        if self.reply is not None or not self.endpoint or time.monotonic() < max(self.retry_at, deadline):
            return
        url = QUrl(self.endpoint)
        if (url.scheme() != 'https' or not url.host() or url.hasQuery() or url.userInfo()
                or url.host() == 'alerts.in.ua' or url.host().endswith('.alerts.in.ua')):
            self.received.emit(None)
            return
        if not self.uid:
            return
        query = QUrlQuery()
        query.addQueryItem('uid', self.uid)
        url.setQuery(query)
        request = QNetworkRequest(url)
        request.setRawHeader(b'Accept-Encoding', b'gzip')
        if self.etag:
            request.setRawHeader(b'If-None-Match', self.etag.encode('ascii'))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(35000)
        self.request_uid = self.uid
        if manual:
            self.next_manual_request_at = time.monotonic() + ALERT_MANUAL_COOLDOWN_SECONDS
        self.next_request_at = time.monotonic() + ALERT_REFRESH_SECONDS
        if self.timer.isActive():
            self.timer.start()
        self.reply = self.network.get(request)
        self.reply.finished.connect(self.finished)
        self.started.emit(manual)

    def finished(self):
        reply, self.reply = self.reply, None
        payload = None
        try:
            if self.request_uid != self.uid:
                return
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if status in (429, 503):
                delay = bytes(reply.rawHeader('Retry-After')).decode('ascii', errors='ignore')
                self.retry_at = time.monotonic() + max(60 if status == 429 else 15, int(delay) if delay.isdigit() else 60)
            if status == 304 and self.cached and self.etag:
                etag = bytes(reply.rawHeader('ETag')).decode('ascii')
                fetched = bytes(reply.rawHeader('X-Alerts-Fetched-At')).decode('ascii')
                if etag == self.etag and timestamp(self.cached['fetchedAt']) <= timestamp(fetched) <= time.time():
                    payload = dict(self.cached, fetchedAt=fetched, stale=False)
                    self.cached = payload
            if reply.error() == QNetworkReply.NetworkError.NoError and status == 200:
                data = bytes(reply.readAll())
                if len(data) <= 1_000_000:
                    if data.startswith(b'\x1f\x8b'):
                        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
                        data = decoder.decompress(data, 1_000_001)
                        if len(data) > 1_000_000 or not decoder.eof:
                            raise ValueError('Oversized or truncated gzip')
                    payload = json.loads(data)
                    if not isinstance(payload, dict) or payload.get('schemaVersion') != 3 or payload.get('locationUid') != self.uid:
                        raise ValueError('Mismatched response scope')
                    fetched = timestamp(payload['fetchedAt'])
                    if fetched > time.time() or (self.cached and fetched < timestamp(self.cached['fetchedAt'])):
                        payload = None
                    elif payload.get('stale') is False:
                        self.etag = bytes(reply.rawHeader('ETag')).decode('ascii') or None
                        self.cached = payload
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError, zlib.error):
            payload = None
            self.cached = self.etag = None
        finally:
            reply.deleteLater()
            if self.request_uid != self.uid and self.timer.isActive():
                self.refresh()
        self.attempt_completed = True
        self.received.emit(payload)

    def stop(self):
        self.timer.stop()
        if self.reply:
            self.reply.abort()
