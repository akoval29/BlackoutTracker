"""Asynchronous connectivity probes, independent of BT service availability."""
import ipaddress
import time
from datetime import datetime

from shiboken6 import isValid
from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Signal
from PySide6.QtNetwork import QHostInfo, QNetworkAccessManager, QNetworkInterface, QNetworkRequest, QNetworkReply

from blackout_tracker.power.schedule import KYIV_TIMEZONE


LOSS_THRESHOLD = 3
RETRY_SECONDS = 5
RECOVERY_SECONDS = 10

STATES = {
    'idle': ('Інтернет', '#9fb5d0', 'З’єднання ще не перевірено'),
    'disabled': ('Інтернет', '#9fb5d0', 'Моніторинг інтернету вимкнено'),
    'checking': ('Перевірка', '#9fb5d0', 'Перевіряємо з’єднання'),
    'online': ('Інтернет', '#86e9cf', 'Інтернет доступний'),
    'limited': ('Обмежено', '#ffbd78', 'Не всі перевірки з’єднання пройшли успішно'),
    'offline': ('Немає інтернету', '#ff9b9b', 'Інтернет недоступний. Google і Cloudflare не відповіли тричі поспіль'),
    'disconnected': ('Немає мережі', '#ff9b9b', 'Немає активного мережевого підключення'),
}


def classify(results, failures):
    """Require consecutive failures of both HTTPS probes. Ignore ICMP."""
    good = sum(results.get(key, {}).get('status') == 'ok' for key in ('cloudflare', 'google'))
    if good == 2 and results.get('dns', {}).get('status') == 'ok':
        return 'online'
    reachable = any(results.get(key, {}).get('status') == 'warn' for key in ('cloudflare', 'google'))
    if good or reachable or failures < LOSS_THRESHOLD:
        return 'limited'
    return 'disconnected' if results.get('adapter', {}).get('status') == 'fail' else 'offline'


class NetworkMonitor(QObject):
    changed = Signal()
    completed = Signal()
    connectivity_lost = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.manager = QNetworkAccessManager(self)
        self.results = {}
        self.state = 'checking'
        self.checked = None
        self.busy = False
        self.enabled = True
        self.interval_seconds = 60
        self.failures = 0
        self.outage = False
        self.generation = 0
        self.replies = []
        self.processes = []
        self.lookup = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.periodic)
        self.live_seen = float('-inf')
        self.last_probe = float('-inf')
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(self.finish)

    def start(self):
        if self.enabled:
            self.timer.start(1500)

    def periodic(self):
        now = time.monotonic()
        if (self.state == 'online' and now - self.live_seen < 40
                and now - self.last_probe < min(300, self.interval_seconds * 5) - 1):
            self.timer.start(self.interval_seconds * 1000)
            return
        self.refresh()

    def configure_schedule(self, seconds):
        self.interval_seconds = seconds
        if (self.failures or self.outage) and self.timer.isActive():
            self.changed.emit()
            return
        self.timer.stop()
        if self.enabled and not self.busy and self.checked is None:
            self.state = 'checking'
        if self.enabled and not self.busy:
            self.timer.start(seconds * 1000)
        self.changed.emit()

    def set_enabled(self, enabled):
        if self.enabled == enabled:
            return
        self.enabled = enabled
        self.stop()
        self.failures = 0
        self.outage = False
        self.results = {}
        self.checked = None
        self.state = 'checking' if enabled else 'disabled'
        self.changed.emit()
        if enabled:
            self.refresh(detailed=True)

    def refresh(self, detailed=False):
        if not self.enabled:
            return
        if self.busy:
            if detailed and 'router' not in self.pending and 'router' not in self.results:
                self.pending.add('router')
                self.check_router(self.generation)
            return
        self.timer.stop()
        self.busy = True
        self.generation += 1
        token = self.generation
        self.results = {}
        self.pending = {'dns', 'cloudflare', 'google', 'router'}
        flags = QNetworkInterface.InterfaceFlag
        interfaces = [i.humanReadableName() for i in QNetworkInterface.allInterfaces()
                      if i.flags() & flags.IsUp and i.flags() & flags.IsRunning
                      and not i.flags() & flags.IsLoopBack and i.addressEntries()]
        self.results['adapter'] = dict(status='ok' if interfaces else 'fail',
                                      detail=', '.join(interfaces) or 'Активного підключення не виявлено')
        if not interfaces:
            self.connectivity_lost.emit()
        self.deadline.start(9000)
        self.check_router(token)
        self.lookup = QHostInfo.lookupHost('example.com', lambda info: self.dns_done(token, info))
        self.probe(token, 'cloudflare', 'https://www.cloudflare.com/cdn-cgi/trace')
        self.probe(token, 'google', 'https://www.google.com/generate_204')
        self.changed.emit()

    def record(self, token, key, status, detail):
        if not self.busy or token != self.generation:
            return
        self.results[key] = dict(status=status, detail=detail)
        if key == 'router':
            self.results[key]['checked_at'] = datetime.now(KYIV_TIMEZONE).strftime('%d.%m %H:%M:%S')
            if status != 'ok':
                self.connectivity_lost.emit()
        self.pending.discard(key)
        self.changed.emit()
        if not self.pending:
            self.finish()

    def dns_done(self, token, info):
        # The lookup callback can outlive the window that owns this monitor.
        if not isValid(self):
            return
        ok = info.error() == QHostInfo.HostInfoError.NoError and bool(info.addresses())
        self.record(token, 'dns', 'ok' if ok else 'fail',
                    'example.com — адресу отримано' if ok else 'Не вдалося визначити адресу example.com')

    def probe(self, token, key, url):
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(6000)
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        reply = self.manager.get(request)
        reply.setReadBufferSize(8192)
        self.replies.append(reply)
        started = time.monotonic()

        def done():
            if not isValid(self) or not isValid(reply):
                return
            code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            body = bytes(reply.read(4096))
            ok = reply.error() == QNetworkReply.NetworkError.NoError and (
                code == 204 if key == 'google' else code == 200 and b'\nip=' in body)
            elapsed = round((time.monotonic() - started) * 1000)
            detail = f'HTTP {code} · {elapsed} мс' if code else 'З’єднання не вдалося: ' + reply.errorString()
            if code and not ok:
                detail += ' · неочікувана відповідь'
            self.record(token, key, 'ok' if ok else 'warn' if code else 'fail', detail)
            if reply in self.replies:
                self.replies.remove(reply)
            reply.deleteLater()

        reply.finished.connect(done)

    def command(self, program, arguments, callback):
        process = QProcess(self)
        self.processes.append(process)
        completed = False

        def done(*_):
            nonlocal completed
            if completed or not isValid(process) or not isValid(self):
                return
            completed = True
            output = bytes(process.readAllStandardOutput()).decode('utf-8', errors='replace')
            callback(output)
            if process in self.processes:
                self.processes.remove(process)
            process.deleteLater()

        process.finished.connect(done)
        process.errorOccurred.connect(lambda error: done() if error == QProcess.ProcessError.FailedToStart else None)
        process.start(program, arguments)

    def check_router(self, token):
        def routes(output):
            if not self.busy or token != self.generation:
                return
            candidates = []
            for line in output.splitlines():
                fields = line.split()
                if len(fields) >= 5 and fields[:2] == ['0.0.0.0', '0.0.0.0']:
                    try:
                        gateway = str(ipaddress.IPv4Address(fields[2]))
                        candidates.append((int(fields[4]), gateway))
                    except ValueError:
                        pass
            if not candidates:
                self.record(token, 'router', 'info', 'IPv4-шлюз не визначено; можливе IPv6 або VPN-підключення')
                return
            gateway = min(candidates)[1]

            def ping(output):
                ok = 'ttl=' in output.lower()
                self.record(token, 'router', 'ok' if ok else 'info', gateway + (
                    '' if ok else ' · немає відповіді на ping; ICMP може бути заблоковано'))

            self.command('ping.exe', ['-n', '1', '-w', '1500', gateway], ping)

        self.command('route.exe', ['print', '-4'], routes)

    def cancel_io(self):
        if self.lookup is not None:
            QHostInfo.abortHostLookup(self.lookup)
            self.lookup = None
        for reply in list(self.replies):
            reply.abort()
        for process in list(self.processes):
            process.kill()

    def finish(self):
        if not self.busy:
            return
        self.busy = False
        self.deadline.stop()
        for key in self.pending:
            self.results[key] = dict(status='info' if key == 'router' else 'fail', detail='Час перевірки вичерпано')
        router_timeout = 'router' in self.pending
        self.pending.clear()
        self.cancel_io()
        good = any(self.results.get(key, {}).get('status') in ('ok', 'warn') for key in ('cloudflare', 'google'))
        self.failures = 0 if good else self.failures + 1
        self.state = classify(self.results, self.failures)
        if router_timeout or self.state in ('offline', 'disconnected'):
            self.connectivity_lost.emit()
        self.checked = datetime.now(KYIV_TIMEZONE)
        self.last_probe = time.monotonic()
        if self.enabled:
            if self.state in ('offline', 'disconnected'):
                self.outage = True
            elif self.state == 'online':
                self.outage = False
            delay = self.interval_seconds
            if self.outage:
                delay = min(delay, RECOVERY_SECONDS)
            elif self.failures:
                delay = RETRY_SECONDS
            self.timer.start(delay * 1000)
        self.changed.emit()
        self.completed.emit()

    def stop(self):
        self.busy = False
        self.generation += 1
        self.timer.stop()
        self.deadline.stop()
        self.cancel_io()
