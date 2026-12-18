"""Coordinate service diagnostics and announcements on the Qt thread."""
from PySide6.QtCore import QTimer

from blackout_tracker.alerts.locations import LOCATIONS
from blackout_tracker.audio.catalog import fragment_pause_ms, message_paths
from blackout_tracker.core.settings import SOUND_MESSAGES
from blackout_tracker.services.text_notifications import message_toast


class ConnectivityCoordinator:
    TAGS = {'alerts': 'air-data', 'schedule': 'schedule-data'}
    RESUMED = {'alerts': 'data.alerts_resumed', 'schedule': 'power.schedule_data_resumed'}

    def __init__(self, window):
        self.window = window
        self.monitor = window.network_monitor
        self.reported = set()
        self.pending = {}
        self.fresh = set()
        self.awaiting = set()
        self.down = False
        self.schedule_changed = False
        self.wait = QTimer(self.monitor)
        self.wait.setSingleShot(True)
        self.wait.timeout.connect(self.flush)
        # The network indicator queues its announcement before this signal.
        self.monitor.completed.connect(self.network_result)

    def enabled(self, service):
        w = self.window
        if service == 'alerts':
            return bool(w.preferences.get('auto_alert_updates', True)
                        and w.preferences.get('alert_location_uid') and w.air_client.endpoint)
        return bool(w.preferences.get('auto_schedule_updates', True) and w.region and w.group)

    def reset(self, service):
        self.reported.discard(service)
        self.pending.pop(service, None)
        self.fresh.discard(service)
        self.awaiting.discard(service)
        self.window.audio_player.cancel_tag(self.TAGS[service])
        if service == 'alerts':
            self.wait.stop()
        else:
            self.schedule_changed = False
        self.flush()

    def notify_schedule_change(self):
        # A schedule response can be the first evidence of a reconnect.
        self.schedule_changed = True
        self.flush()

    def result(self, service, success, message=None):
        w, monitor = self.window, self.monitor
        if w.quitting:
            return
        if self.enabled(service):
            self.awaiting.discard(service)
            if success:
                self.pending.pop(service, None)
                if service in self.reported:
                    self.pending[service] = [self.RESUMED[service]]
                if self.down:
                    self.fresh.add(service)
            else:
                self.fresh.discard(service)
                if self.pending.get(service) == [self.RESUMED[service]]:
                    self.pending.pop(service)
                if message:
                    notices = self.pending.setdefault(service, [])
                    if message not in notices:
                        notices.append(message)
            if service == 'alerts':
                self.wait.stop()
        # Never accelerate a running five-second confirmation sequence.
        if monitor.enabled and not monitor.busy:
            if (success and (monitor.outage or monitor.failures)) or (
                    not success and not monitor.failures and not monitor.outage):
                monitor.refresh()
        self.flush()

    def network_result(self):
        w = self.window
        if w.quitting:
            return
        if self.monitor.outage:
            self.fresh.clear()
            if not self.down:
                self.wait.stop()
                for tag in self.TAGS.values():
                    w.audio_player.cancel_tag(tag)
            self.down = True
            return
        if self.down and self.monitor.enabled:
            self.down = False
            # A validated response that triggered the probe already refreshed
            # that service. Never announce stale failures from the outage.
            self.awaiting = {s for s in self.TAGS if self.enabled(s)} - self.fresh
            if self.enabled('alerts') and 'alerts' not in self.fresh:
                if 'alerts' in self.reported:
                    self.wait.start(10000)
                w.air_client.refresh_after_recovery()
            if self.enabled('schedule') and 'schedule' not in self.fresh:
                w.refresh_automatically()
            self.fresh.clear()
        elif not self.monitor.enabled:
            self.down = False
            self.fresh.clear()
            self.awaiting.clear()
            self.wait.stop()
        self.flush()

    def flush(self):
        if self.window.quitting or self.down or self.monitor.failures or self.monitor.busy:
            return
        for service in ('alerts', 'schedule'):
            if service in self.awaiting or (service == 'schedule' and self.wait.isActive()):
                continue
            for message in self.pending.pop(service, []):
                if not self.enabled(service):
                    continue
                resumed = message == self.RESUMED[service]
                if resumed:
                    if service not in self.reported:
                        continue
                    self.reported.remove(service)
                elif service in self.reported and message != 'power.schedule_unavailable':
                    continue
                if self.announce(service, message) and not resumed:
                    self.reported.add(service)
        if self.schedule_changed and not self.wait.isActive():
            self.schedule_changed = False
            self.window.play_notification('power.schedule_changed')

    def announce(self, service, message):
        w = self.window
        prefs = w.preferences
        location = (LOCATIONS.get(prefs.get('alert_location_uid'), {}).get('name', '')
                    if service == 'alerts' else f'Черга {w.group}')
        events = message_toast(message, location)
        visible = bool(events and w.event_toast.allowed(events[0]))
        if visible:
            w.event_toast.enqueue(events)
        key = next((key for key, value in SOUND_MESSAGES.items() if value == message), None)
        language = prefs['audio_language']
        if key and prefs.get(key) and language != 'none':
            tag = self.TAGS[service]
            w.audio_player.cancel_tag(tag)
            w.audio_player.enqueue(message_paths(message, language, enabled_fragments=prefs.get('audio_fragments')),
                                   tag=tag, pause_ms=fragment_pause_ms(), with_intro=True, language=language,
                                   guard=lambda: self.enabled(service) and not self.down
                                   and w.preferences.get(key) and w.preferences['audio_language'] == language)
            return True
        return visible
