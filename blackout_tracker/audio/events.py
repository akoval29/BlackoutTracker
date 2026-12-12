"""Non-alert audio events: sustained data outages, startup and sound mode."""
import json
import time
from blackout_tracker.core.json_storage import save_json_atomic


class NetworkSounds:
    """Announce confirmed loss/recovery once, ignoring probes and partial failures."""
    def __init__(self):
        self.offline = False

    def evaluate(self, state):
        if state == 'disabled':
            self.offline = False
        elif state in ('offline', 'disconnected') and not self.offline:
            self.offline = True
            return 'network.connection_lost'
        elif state == 'online' and self.offline:
            self.offline = False
            return 'network.connection_restored'
        return None


class AirDataSounds:
    def __init__(self):
        self.uid = None
        self.since = None
        self.reported = False
        self.mode = None

    def evaluate(self, state, uid, automatic=True, now=None):
        now = time.monotonic() if now is None else now
        if uid != self.uid or not automatic or state['status'] == 'unselected':
            self.uid, self.since, self.reported, self.mode = uid, None, False, None
        if not automatic or state['status'] == 'unselected':
            return None
        status = state['status']
        if status in ('active', 'clear', 'partial'):
            resumed = self.reported
            self.since, self.reported, self.mode = None, False, 'healthy'
            return 'data.alerts_resumed' if resumed else None
        if status not in ('stale', 'unavailable'):
            return None
        self.mode = 'unhealthy'
        if self.since is None:
            self.since = now
        if not self.reported and now - self.since >= 90:
            self.reported = True
            return 'data.alerts_outdated' if status == 'stale' else 'data.alerts_unavailable'
        return None


def startup_messages(folder, version):
    """First launch records a baseline; only a changed installed version announces an update."""
    marker = folder / 'audio-startup.json'
    try:
        previous = json.loads(marker.read_text(encoding='utf-8')).get('version')
    except (OSError, ValueError, AttributeError):
        previous = None
    save_json_atomic(marker, {'version': version})
    return ['app.updated'] if isinstance(previous, str) and previous != version else []


def mode_message(previous, current):
    old, new = previous['audio_language'], current['audio_language']
    if old == 'none' and new != 'none' and current.get('notify_audio_enabled', False):
        return 'audio.enabled', new
    if old != 'none' and new == 'none' and current.get('notify_audio_disabled', False):
        return 'audio.disabled', old
    return None
