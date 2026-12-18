import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import hashlib
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication
from PySide6.QtMultimedia import QMediaPlayer
from blackout_tracker.audio.player import AudioPlayer, AUDIO_DIRECTORY, load_registry, message_paths, play_warning, play_message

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
    def test_alert_interrupts_service_and_resumes_it_before_other_notices(self):
        player = self.make_player()
        self.addCleanup(player.stop)
        player.enqueue([Path('network.mp3')], tag='network')
        first = player._active
        player.enqueue([Path('data.mp3')], tag='air-data')
        player.enqueue([Path('alert.mp3')], tag='air-alert')
        self.assertFalse(first.playing)
        self.assertEqual(player._item['tag'], 'air-alert')
        self.assertEqual([i['tag'] for i in player._pending], ['network', 'air-data'])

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
        from blackout_tracker.audio.player import fragment_pause_ms
        with patch('blackout_tracker.audio.player.get_player') as get:
            for language in ('ua', 'en', 'de'):
                play_message('alert.air_raid', language)
                get().enqueue.assert_called_with(message_paths('alert.air_raid', language), pause_ms=fragment_pause_ms(), with_intro=True, language=language)
                play_warning(5, language)
                get().enqueue.assert_called_with(message_paths('power.outage_in_5_minutes', language), pause_ms=fragment_pause_ms(), with_intro=True, language=language)

    def test_silent_mode_never_queues_audio(self):
        with patch('blackout_tracker.audio.player.get_player') as player:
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
        self.assertEqual(len(registry['messages']), 38)
        paths = []
        for ident, message in {**registry['messages'], **registry['fragments']}.items():
            self.assertEqual(set(message['translations']), {'ua', 'en', 'de'})
            for lang, translation in message['translations'].items():
                resolved = message_paths(ident, lang, False)
                fragments = translation.get('fragmentIds', message.get('fragmentIds'))
                if fragments is not None:
                    self.assertEqual(resolved, [p for fragment in fragments for p in message_paths(fragment, lang, False)])
                    continue
                path = message_paths(ident, lang, False)[0]
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), translation['sha256'])
                paths.append(path)
        self.assertEqual(len(set(paths)), 135)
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
        with patch('blackout_tracker.audio.player.play_message') as play:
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


class IntroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_catalog_and_settings(self):
        from blackout_tracker.audio.player import intro_options, intro_paths
        from blackout_tracker.core.settings import normalize_settings
        self.assertEqual(len(intro_options()), 14)
        self.assertEqual(normalize_settings({})['audio_intro'], 'pop')
        for ident in intro_options():
            self.assertEqual(normalize_settings({'audio_intro': ident})['audio_intro'], ident)
            for path in intro_paths(ident):
                self.assertTrue(path.is_file())
        for invalid in ('missing', 'pickup-3', 'notification-40', None, [], 5):
            self.assertEqual(normalize_settings({'audio_intro': invalid})['audio_intro'], 'pop')

    def test_all_messages_and_scenarios_replace_attention_exactly_once(self):
        from blackout_tracker.audio.player import with_notification_intro, intro_paths
        from blackout_tracker.alerts.audio import configuration, scenario_fragments
        for language in ('ua', 'en', 'de'):
            attention = message_paths('common.attention', language, False)[0]
            sequences = [message_paths(ident, language) for ident, entry in load_registry()['messages'].items()
                         if language in entry['translations']]
            sequences += [[p for f in scenario_fragments(s['id'], ['drones'], language)
                           for p in message_paths(f, language, False)] for s in configuration()['scenarios']]
            for paths in sequences:
                body = [p for p in paths if p != attention]
                self.assertEqual(with_notification_intro(paths, 'none', language), body)
                self.assertEqual(with_notification_intro(paths, 'attention', language), [attention] + body)
                self.assertEqual(with_notification_intro(paths, 'harp', language), intro_paths('harp') + body)
        self.assertEqual(with_notification_intro([], 'harp', 'ua'), [])

    def test_intro_is_in_same_cancellable_sequence_and_only_body_completes(self):
        from blackout_tracker.audio.player import intro_paths
        player = AudioPlayer(player_factory=FakePlayer, output_factory=FakeOutput)
        player.intro_id = 'harp'
        complete = []
        try:
            player.enqueue(message_paths('app.updated'), with_intro=True, language='ua', tag='event',
                           on_complete=lambda: complete.append(True))
            self.assertEqual(player._path, intro_paths('harp')[0])
            self.assertEqual(len(player._pending), 1)
            player._finish(player._active)
            self.assertFalse(complete)
            player._advance_timer.stop()
            player._next()
            player._finish(player._active)
            self.assertEqual(complete, [True])
            player.stop()
            player.enqueue(message_paths('app.updated'), with_intro=True, language='none')
            self.assertIsNone(player._active)
        finally:
            player.stop()
            player.deleteLater()

    def test_preview_plays_only_chosen_sound_and_silent_mode_skips_it(self):
        from blackout_tracker.audio.player import play_intro, intro_paths
        with patch('blackout_tracker.audio.player.get_player') as get:
            play_intro('harp')
            self.assertEqual(get().enqueue.call_args.args[0], intro_paths('harp'))
            self.assertNotIn('with_intro', get().enqueue.call_args.kwargs)
            get.reset_mock()
            play_intro('harp', 'none')
            get.assert_not_called()


class NotificationSeriesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.player = AudioPlayer(player_factory=FakePlayer, output_factory=FakeOutput)
        self.addCleanup(self.player.deleteLater)
        self.addCleanup(self.player.stop)
        self.clock = self.enterContext(patch('blackout_tracker.audio.player.time.monotonic', return_value=10.0))
        self.started = []
        self.player.clip_started.connect(lambda path: self.started.append(Path(path).name))

    def advance(self, now):
        self.clock.return_value = now
        self.player._advance_timer.stop()
        self.player._next()

    def finish(self):
        self.player._finish(self.player._active)

    def send(self, name, **options):
        self.player.enqueue([Path(name)], with_intro=True, **options)

    def test_one_intro_and_gap_for_queued_messages(self):
        done = []
        self.send('first.mp3', tag='air')
        self.send('second.mp3', tag='network', on_complete=lambda: done.append(True))
        self.finish()
        self.advance(10.1)
        self.finish()
        self.advance(10.4)
        self.assertIsNone(self.player._active)
        self.assertTrue(self.player._advance_timer.isActive())
        self.advance(10.51)
        self.assertEqual(self.started[1:], ['first.mp3', 'second.mp3'])
        self.finish()
        self.assertEqual(done, [True])

    def test_series_extends_from_last_message_and_excludes_preview(self):
        self.send('first.mp3')
        self.finish()
        self.advance(11)
        self.finish()
        self.advance(11.3)
        self.clock.return_value = 13
        self.send('second.mp3')
        self.assertEqual(self.started[-1], 'second.mp3')
        self.finish()
        self.advance(13.3)
        self.player.preview('sample', lambda: self.send('sample.mp3'))
        self.assertEqual(self.started[-1], self.started[0])
        self.finish()
        self.advance(14)
        self.finish()
        self.advance(15.1)
        self.send('third.mp3')
        self.assertEqual(self.started[-1], self.started[0])
        self.assertEqual(len(self.started), 6)

    def test_cancelled_message_does_not_consume_intro(self):
        self.send('cancel.mp3', tag='air', guard=lambda: False)
        self.send('real.mp3')
        self.advance(10)
        self.assertEqual(len(self.started), 1)
        self.assertNotEqual(self.started[0], 'real.mp3')

    def test_no_intro_keeps_all_fragments_and_stop_resets_series(self):
        self.player.intro_id = 'none'
        self.send('first.mp3')
        self.send('second.mp3')
        self.finish()
        self.advance(10.5)
        self.assertEqual(self.started, ['first.mp3', 'second.mp3'])
        self.finish()
        self.player.stop()
        self.player.intro_id = 'pop'
        self.send('next.mp3')
        self.assertNotEqual(self.started[-1], 'next.mp3')


class IntroPauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_only_intro_has_zero_pause_and_explicit_selection_overrides_player(self):
        from blackout_tracker.audio.player import intro_paths
        for intro in ('harp', 'attention', 'none'):
            player = AudioPlayer(player_factory=FakePlayer, output_factory=FakeOutput)
            player.intro_id = 'message'
            try:
                player.enqueue(message_paths('alert.air_raid'), with_intro=True,
                               intro_id=intro, language='ua', pause_ms=800)
                items = [player._item, *player._pending]
                self.assertEqual([item['pause'] for item in items],
                                 [800, 800] if intro == 'none' else [0, 800, 800])
                if intro != 'none':
                    self.assertEqual(player._path, intro_paths(intro)[0])
                self.assertEqual(player.intro_id, 'message')
            finally:
                player.stop()
                player.deleteLater()
