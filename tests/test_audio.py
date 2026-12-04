import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import hashlib
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication
from PySide6.QtMultimedia import QMediaPlayer
from blackout_tracker.audio import AudioPlayer, AUDIO_DIRECTORY, load_registry, message_paths, play_warning, play_message

class FakeOutput(QObject):
    pass

class FakePlayer(QObject):
    mediaStatusChanged = Signal(object)
    playbackStateChanged = Signal(object)
    errorOccurred = Signal(object, str)
    def setAudioOutput(self, output): pass
    def setSource(self, source): self.source = source
    def play(self):
        self.playing = True
        self.playbackStateChanged.emit(QMediaPlayer.PlaybackState.PlayingState)
    def stop(self): self.playing = False

class AudioTests(unittest.TestCase):
    def test_notification_text_follows_playing_sequence_and_clears(self):
        player = AudioPlayer(player_factory=FakePlayer, output_factory=FakeOutput)
        try:
            player.enqueue([Path('intro.mp3'), Path('first.mp3')], notification_text='Перша подія', pause_ms=800)
            player.enqueue([Path('second.mp3')], notification_text='Друга подія')
            self.assertEqual(player.notification_text, 'Перша подія')
            player._finish(player._active)
            self.assertEqual(player.notification_text, 'Перша подія')
            player._advance_timer.stop()
            player._next()
            self.assertEqual(player.notification_text, 'Перша подія')
            player._finish(player._active)
            player._advance_timer.stop()
            player._next()
            self.assertEqual(player.notification_text, 'Друга подія')
            player.stop()
            self.assertEqual(player.notification_text, '')
        finally:
            player.stop()
            player.deleteLater()

    def test_messages_and_warning_previews_use_configured_pause(self):
        from blackout_tracker.audio import fragment_pause_ms
        with patch('blackout_tracker.audio.get_player') as get:
            for language in ('ua', 'en', 'de'):
                play_message('alert.air_raid', language)
                get().enqueue.assert_called_with(message_paths('alert.air_raid', language), pause_ms=fragment_pause_ms())
                play_warning(5, language)
                get().enqueue.assert_called_with(message_paths('power.outage_in_5_minutes', language), pause_ms=fragment_pause_ms())

    def test_silent_mode_never_queues_audio(self):
        with patch('blackout_tracker.audio.get_player') as player:
            play_warning(5, 'none')
            play_message('alert.air_raid', 'none')
            player.assert_not_called()

    def test_stop_cancels_current_audio_and_queue(self):
        player = AudioPlayer(player_factory=FakePlayer, output_factory=FakeOutput)
        player.enqueue([Path('first.mp3'), Path('second.mp3')])
        active = player._active
        player.stop()
        self.assertFalse(active.playing)
        self.assertFalse(player.is_active)
        self.assertFalse(player._pending)
        self.assertIsNone(player._active)
        player.deleteLater()
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_all_registry_translations_exist_and_match_hashes(self):
        registry = load_registry()
        self.assertEqual(len(registry['messages']), 35)
        paths = []
        for ident, message in {**registry['messages'], **registry['fragments']}.items():
            self.assertEqual(set(message['translations']), {'ua', 'en', 'de'})
            for lang, translation in message['translations'].items():
                resolved = message_paths(ident, lang, False)
                if 'fragmentIds' in message:
                    self.assertEqual(resolved, [p for fragment in message['fragmentIds'] for p in message_paths(fragment, lang, False)])
                    continue
                path = message_paths(ident, lang, False)[0]
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), translation['sha256'])
                paths.append(path)
        self.assertEqual(len(set(paths)), 117)
        self.assertEqual(set(paths), set(AUDIO_DIRECTORY.resolve().glob('*/*.mp3')))

    def test_intro_and_language_aliases(self):
        for lang, alias in [('ua', 'uk-UA'), ('en', 'en-US'), ('de', 'de-DE')]:
            paths = message_paths('power.outage_in_5_minutes', alias)
            self.assertEqual(paths, [message_paths('common.attention', lang, False)[0],
                                    AUDIO_DIRECTORY.resolve() / lang / 'power_outage_starts_in_5_minutes.mp3'])
        self.assertEqual(len(message_paths('app.updated')), 1)
        self.assertEqual(len(message_paths('alert.air_raid', include_intro=False)), 2)
        self.assertEqual(message_paths('alert.air_raid'), [message_paths(ident, include_intro=False)[0] for ident in ('v2.common.attention', 'v2.alert.air_raid', 'v2.instruction.shelter')])
        with self.assertRaises(ValueError): message_paths('app.updated', 'xx')
        with self.assertRaises(KeyError): message_paths('missing')

    def make_player(self):
        player = AudioPlayer(player_factory=FakePlayer, output_factory=FakeOutput)
        self.addCleanup(player.deleteLater)
        return player

    def test_sequences_never_overlap_or_interleave(self):
        player = self.make_player(); started = []; finished = []
        activity = []
        player.activity_changed.connect(activity.append)
        player.clip_started.connect(started.append); player.clip_finished.connect(finished.append)
        first = message_paths('power.outage_in_5_minutes')
        second = message_paths('power.outage_in_10_minutes')
        player.enqueue(first); player.enqueue(second)
        self.assertEqual(started, [str(first[0])])
        for path in first + second:
            self.assertEqual(started[-1], str(path))
            player._active.mediaStatusChanged.emit(QMediaPlayer.MediaStatus.EndOfMedia)
            self.app.processEvents()
        self.assertEqual(started, [str(p) for p in first + second])
        self.assertEqual(finished, started)
        self.assertIsNone(player._active)
        self.assertEqual(activity, [True, False])
        self.assertFalse(player.is_active)

    def test_error_and_duplicate_terminal_signal_advance_once(self):
        player = self.make_player(); failed = []
        player.clip_failed.connect(lambda path, error: failed.append(path))
        player.enqueue([Path('bad.mp3'), Path('good.mp3')]); old = player._active
        old.errorOccurred.emit(None, 'Decode failed')
        player._status(old, QMediaPlayer.MediaStatus.InvalidMedia)
        self.app.processEvents()
        self.assertEqual(len(failed), 1)
        self.assertEqual(player._path, Path('good.mp3'))
        player._finish(old)
        self.assertIsNotNone(player._active)
        player._finish(player._active); self.app.processEvents()
        self.assertFalse(player.is_active)

    def test_timeout_does_not_block_next_message(self):
        player = self.make_player()
        player.enqueue([Path('stuck.mp3'), Path('next.mp3')])
        player._timed_out(); self.app.processEvents()
        self.assertEqual(player._path, Path('next.mp3'))
        player._finish(player._active); self.app.processEvents()

    def test_existing_warning_entry_point_uses_registry(self):
        with patch('blackout_tracker.audio.play_message') as play:
            for minutes in (5, 10):
                self.assertTrue(play_warning(minutes))
                play.assert_called_with(f'power.outage_in_{minutes}_minutes', 'ua')
        with self.assertRaises(ValueError): play_warning(7)

    def test_cancelling_alert_preserves_other_queued_audio(self):
        player = self.make_player()
        player.enqueue([Path('attention.mp3'), Path('old-alert.mp3')], tag='air-alert')
        player.enqueue([Path('power.mp3')])
        player.cancel_tag('air-alert')
        self.app.processEvents()
        self.assertEqual(player._path, Path('power.mp3'))
        self.assertEqual(len(player._pending), 0)
        player.stop()

    def test_guard_rechecked_before_following_fragment(self):
        player = self.make_player()
        valid = [True]
        done = []
        player.enqueue([Path('intro.mp3'), Path('stale.mp3')], tag='air-alert',
                       guard=lambda: valid[0], on_complete=lambda: done.append(True))
        valid[0] = False
        player._finish(player._active)
        self.app.processEvents()
        self.app.processEvents()
        self.assertIsNone(player._active)
        self.assertFalse(done)
