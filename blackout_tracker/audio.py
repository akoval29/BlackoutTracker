"""Registry-based MP3 playback, serialized on the Qt application thread."""
from collections import deque
from functools import lru_cache
import json
import logging
from pathlib import Path
from PySide6.QtCore import QCoreApplication, QObject, QThread, QTimer, QUrl, Signal, Qt
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from blackout_tracker.resources import ASSETS_DIRECTORY

log = logging.getLogger(__name__)
AUDIO_DIRECTORY = ASSETS_DIRECTORY / 'audio'


@lru_cache(maxsize=1)
def fragment_pause_ms():
    return json.loads((AUDIO_DIRECTORY / 'scenarios.json').read_text(encoding='utf-8'))['pauseBetweenFragmentsMs']

@lru_cache(maxsize=1)
def load_registry():
    registry = json.loads((AUDIO_DIRECTORY / 'registry.json').read_text(encoding='utf-8'))
    if registry['schemaVersion'] not in (1, 2):
        raise ValueError('Unsupported audio registry version')
    return registry

def message_paths(message_id, language='ua', include_intro=True, enabled_fragments=None):
    """Resolve the whole sequence before queueing; never play half a request."""
    registry = load_registry()
    language = {'uk': 'ua', **{v: k for k, v in registry['localeMap'].items()}}.get(language, language)
    if language not in registry['languages']:
        raise ValueError(f'Unsupported audio language: {language}')
    entries = {**registry.get('fragments', {}), **registry['messages']}
    message = entries[message_id]
    ids = ([message['introId']] if include_intro and message.get('introId') else []) + [message_id]
    root = AUDIO_DIRECTORY.resolve()
    paths = []

    def resolve(ident, ancestors=()):
        if ident in ancestors:
            raise ValueError('Cyclic audio recipe')
        entry = entries[ident]
        if enabled_fragments is not None and enabled_fragments.get(ident, True) is False:
            return
        if 'fragmentIds' in entry:
            if not entry['fragmentIds']:
                raise ValueError('Empty audio recipe')
            for fragment in entry['fragmentIds']:
                resolve(fragment, (*ancestors, ident))
            return
        path = (root / entry['translations'][language]['path']).resolve()
        if not path.is_relative_to(root) or path.suffix.lower() != '.mp3':
            raise ValueError('Invalid audio path')
        if not path.is_file():
            raise FileNotFoundError(path)
        paths.append(path)
    for ident in ids:
        resolve(ident)
    return paths

@lru_cache(maxsize=1)
def audio_texts():
    registry = load_registry()
    result = {}
    for entry in {**registry.get('fragments', {}), **registry['messages']}.values():
        translations = entry.get('translations', {})
        text = translations.get('ua', {}).get('text', '')
        for translation in translations.values():
            if translation.get('path'):
                result[str((AUDIO_DIRECTORY / translation['path']).resolve())] = text
    return result


class AudioPlayer(QObject):
    clip_started = Signal(str)
    clip_finished = Signal(str)
    clip_failed = Signal(str, str)
    drained = Signal()
    activity_changed = Signal(bool)
    notification_changed = Signal(str)

    def __init__(self, parent=None, player_factory=QMediaPlayer, output_factory=QAudioOutput):
        super().__init__(parent)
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

    def stop(self):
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

    def enqueue(self, paths, *, tag=None, guard=None, pause_ms=0, on_complete=None, on_cancel=None, notification_text=None):
        if QThread.currentThread() != self.thread():
            raise RuntimeError('Audio must be queued on the Qt application thread')
        paths = list(paths)
        if notification_text is None:
            texts = audio_texts()
            notification_text = ' '.join(dict.fromkeys(
                texts[str(Path(path).resolve())] for path in paths if texts.get(str(Path(path).resolve()))))
        self._pending.extend(dict(path=path, tag=tag, guard=guard, pause=pause_ms,
                                  notification_text=notification_text,
                                  cancel=on_cancel if i == len(paths)-1 else None,
                                  complete=on_complete if i == len(paths)-1 else None)
                             for i, path in enumerate(paths))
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

def play_message(message_id, language='ua', include_intro=True, enabled_fragments=None):
    if language == 'none':
        return
    paths = message_paths(message_id, language, include_intro, enabled_fragments)
    if paths:
        get_player().enqueue(paths, pause_ms=fragment_pause_ms())

def play_warning(minutes=5, language='ua', enabled_fragments=None):
    """Existing alert and preview buttons keep this entry point."""
    if minutes not in (5, 10):
        raise ValueError('Unsupported notification interval')
    try:
        if enabled_fragments is None:
            play_message(f'power.outage_in_{minutes}_minutes', language)
        else:
            play_message(f'power.outage_in_{minutes}_minutes', language, enabled_fragments=enabled_fragments)
        return True
    except (OSError, ValueError, KeyError, RuntimeError):
        log.exception('Cannot queue outage audio')
        return False
