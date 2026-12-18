"""Registry-based MP3 playback, serialized on the Qt application thread."""
from collections import deque
import logging
import math
import time
from pathlib import Path
from PySide6.QtCore import QCoreApplication, QObject, QThread, QTimer, QUrl, Signal, Qt
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from blackout_tracker.audio.catalog import (AUDIO_DIRECTORY, SOUND_DIRECTORY, intro_options, intro_paths,
    with_notification_intro, fragment_pause_ms, load_registry, message_paths, audio_texts)

log = logging.getLogger(__name__)


def play_intro(ident, language='ua'):
    if language == 'none':
        return
    player = get_player()
    player.cancel_tag('intro-preview')
    player.enqueue(intro_paths(ident, language), tag='intro-preview',
                   notification_text=intro_options()[ident])


class AudioPlayer(QObject):
    clip_started = Signal(str)
    clip_finished = Signal(str)
    clip_failed = Signal(str, str)
    drained = Signal()
    activity_changed = Signal(bool)
    notification_changed = Signal(str)
    preview_changed = Signal(str, str)
    PREVIEW_TAG = 'settings-preview'
    SERIES_SECONDS = 2.0
    MESSAGE_GAP_MS = 400

    def __init__(self, parent=None, player_factory=QMediaPlayer, output_factory=QAudioOutput):
        super().__init__(parent)
        self.intro_id = 'pop'
        self._last_message_end = None
        self._preview_key = None
        self._building_preview = False
        self._factory = player_factory
        self.output = output_factory(self)
        self._pending = deque()
        self._active = None
        self._path = None
        self._item = None
        self._advancing = False
        self.is_active = False
        self.notification_text = ''
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(self._timed_out)
        self._advance_timer = QTimer(self)
        self._advance_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._advance_timer.setSingleShot(True)
        self._advance_timer.timeout.connect(self._next)

    def set_volume_percent(self, percent):
        self.output.setVolume(max(0, min(100, percent)) / 100.0)

    def _clear_preview(self, key):
        if self._preview_key == key:
            self._preview_key = None
            self.preview_changed.emit(key, 'stopped')

    def preview(self, key, start):
        same = self._preview_key == key
        self.cancel_tag(self.PREVIEW_TAG)
        if same:
            return
        self._preview_key = key
        self.preview_changed.emit(key, 'queued')
        self._building_preview = True
        try:
            start()
        except Exception:
            self.cancel_tag(self.PREVIEW_TAG)
            self._clear_preview(key)
            raise
        finally:
            self._building_preview = False
            if not any(item and item['tag'] == self.PREVIEW_TAG
                       for item in [self._item, *self._pending]):
                self._clear_preview(key)

    def stop(self):
        self._last_message_end = None
        for item in [*self._pending, self._item]:
            if item and item.get('cancel'):
                item['cancel']()
        self._pending.clear()
        self._timeout.stop()
        self._advance_timer.stop()
        player = self._active
        self._active = None
        self._item = None
        self._advancing = False
        if player is not None:
            player.stop()
            player.deleteLater()
        self._set_activity(False)

    def enqueue(self, paths, *, tag=None, guard=None, pause_ms=0, on_complete=None, on_cancel=None, notification_text=None, with_intro=False, language='ua', intro_id=None):
        if QThread.currentThread() != self.thread():
            raise RuntimeError('Audio must be queued on the Qt application thread')
        if self._building_preview:
            tag = self.PREVIEW_TAG
            key = self._preview_key
            complete, cancel = on_complete, on_cancel
            def preview_complete():
                self._clear_preview(key)
                if complete:
                    complete()
            def preview_cancel():
                self._clear_preview(key)
                if cancel:
                    cancel()
            on_complete, on_cancel = preview_complete, preview_cancel
        paths = list(paths)
        selected_intro = self.intro_id if intro_id is None else intro_id
        has_intro = bool(paths) and with_intro and selected_intro != 'none'
        if with_intro:
            if language == 'none':
                return
            paths = with_notification_intro(paths, selected_intro, language)
        if notification_text is None:
            texts = audio_texts()
            notification_text = ' '.join(dict.fromkeys(
                texts[str(Path(path).resolve())] for path in paths if texts.get(str(Path(path).resolve()))))
        automatic = with_intro and tag != self.PREVIEW_TAG
        items = [dict(path=path, tag=tag, guard=guard, pause=0 if has_intro and i == 0 else pause_ms,
                                  message_start=automatic and i == 0,
                                  skip_intro=automatic and has_intro and i == 0 and len(paths) > 1,
                                  message_end=automatic and i == len(paths)-1,
                                  notification_text=notification_text,
                                  cancel=on_cancel if i == len(paths)-1 else None,
                                  complete=on_complete if i == len(paths)-1 else None)
                             for i, path in enumerate(paths)]
        if tag == 'air-alert' and items:
            # Suspend a service announcement. Its guard is rechecked on resume.
            if self._active and self._item['tag'] in ('network', 'air-data', 'schedule-data'):
                self._timeout.stop()
                self._pending.appendleft(self._item)
                player, self._active, self._item = self._active, None, None
                player.stop()
                player.deleteLater()
            alerts = [item for item in self._pending if item['tag'] == tag]
            rest = [item for item in self._pending if item['tag'] != tag]
            self._pending = deque([*alerts, *items, *rest])
            if self._active is None:
                self._advance_timer.stop()
                self._advancing = False
        else:
            self._pending.extend(items)
        if self._active is None and not self._advancing:
            self._next()

    def cancel_tag(self, tag):
        for item in [*self._pending, self._item]:
            if item and item['tag'] == tag and item.get('cancel'):
                item['cancel']()
        self._pending = deque(item for item in self._pending if item['tag'] != tag)
        if self._item and self._item['tag'] == tag:
            self._timeout.stop()
            self._advance_timer.stop()
            player, self._active = self._active, None
            self._item = None
            if player is not None:
                player.stop()
                player.deleteLater()
            self._advancing = True
            self._advance_timer.start(0)

    def _next(self):
        self._advancing = False
        if not self._pending:
            self._set_activity(False)
            self.drained.emit()
            return
        # Decide at playback time so cancelled or invalid items never start a series.
        first = self._pending[0]
        if first['tag'] != 'air-alert' and first['message_start'] and self._last_message_end is not None:
            elapsed = time.monotonic() - self._last_message_end
            if elapsed <= self.SERIES_SECONDS:
                remaining = self.MESSAGE_GAP_MS - elapsed * 1000
                if remaining > 0:
                    self._advancing = True
                    self._advance_timer.start(math.ceil(remaining))
                    return
                if first['skip_intro']:
                    self._pending.popleft()
        self._item = self._pending.popleft()
        if self._item['guard'] and not self._item['guard']():
            self.cancel_tag(self._item['tag'])
            return
        self._path = self._item['path']
        # New instance isolates late error/end signals from the following clip.
        player = self._factory(self)
        self._active = player
        player.setAudioOutput(self.output)
        player.playbackStateChanged.connect(lambda state: self._playback_state(player, state))
        player.mediaStatusChanged.connect(lambda status: self._status(player, status))
        player.errorOccurred.connect(lambda _error, text: self._finish(player, text or 'Playback error'))
        self._timeout.start(60000)
        player.setSource(QUrl.fromLocalFile(str(self._path)))
        if self._active is player:
            self.clip_started.emit(str(self._path))
            player.play()

    def _set_activity(self, active):
        if not active:
            self._set_notification('')
        if self.is_active != active:
            self.is_active = active
            self.activity_changed.emit(active)

    def _set_notification(self, text):
        if text != self.notification_text:
            self.notification_text = text
            self.notification_changed.emit(text)

    def _playback_state(self, player, state):
        if player is self._active and state == QMediaPlayer.PlaybackState.PlayingState:
            self._set_notification(self._item['notification_text'])
            self._set_activity(True)
            if self._item['tag'] == self.PREVIEW_TAG and self._preview_key is not None:
                self.preview_changed.emit(self._preview_key, 'playing')

    def _status(self, player, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._finish(player)
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            self._finish(player, 'Invalid audio media')

    def _timed_out(self):
        if self._active is not None:
            self._finish(self._active, 'Audio playback timed out')

    def _finish(self, player, error=None):
        if player is not self._active:
            return
        path = str(self._path)
        self._active = None
        self._advancing = True
        self._timeout.stop()
        player.stop()
        player.deleteLater()
        if error:
            log.warning('Audio playback failed for %s: %s', path, error)
            self.clip_failed.emit(path, error)
        else:
            if self._item['message_end']:
                self._last_message_end = time.monotonic()
            self.clip_finished.emit(path)
            if self._item['complete']:
                self._item['complete']()
            self._item['cancel'] = None
        if error and self._item['tag'] is not None:
            self.cancel_tag(self._item['tag'])
        else:
            self._advance_timer.start(self._item['pause'])

def get_player():
    app = QCoreApplication.instance()
    if app is None or QThread.currentThread() != app.thread():
        raise RuntimeError('Audio playback requires the Qt application thread')
    if not hasattr(app, '_notification_audio'):
        app._notification_audio = AudioPlayer(app)
    return app._notification_audio

def play_message(message_id, language='ua', include_intro=True, enabled_fragments=None, *, intro_id=None):
    if language == 'none':
        return
    paths = message_paths(message_id, language, include_intro, enabled_fragments)
    if paths:
        get_player().enqueue(paths, pause_ms=fragment_pause_ms(), with_intro=include_intro, language=language,
                             **({'intro_id': intro_id} if intro_id is not None else {}))

def play_warning(minutes=5, language='ua', enabled_fragments=None, *, intro_id=None):
    """Existing alert and preview buttons keep this entry point."""
    if minutes not in (5, 10):
        raise ValueError('Unsupported notification interval')
    try:
        if intro_id is not None:
            play_message(f'power.outage_in_{minutes}_minutes', language, enabled_fragments=enabled_fragments, intro_id=intro_id)
        elif enabled_fragments is None:
            play_message(f'power.outage_in_{minutes}_minutes', language)
        else:
            play_message(f'power.outage_in_{minutes}_minutes', language, enabled_fragments=enabled_fragments)
        return True
    except (OSError, ValueError, KeyError, RuntimeError):
        log.exception('Cannot queue outage audio')
        return False
